"""Thin NEON adapters around upstream defense implementations.

Failure to load an enabled safety component is an error, not a silent allow.
"""
from __future__ import annotations

import functools
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "upstream"))


@functools.lru_cache(maxsize=1)
def _clawguard():
    from clawguard_sanitizer import Sanitizer
    return Sanitizer()


def clawguard_sanitize(text: str) -> tuple[str, list[str]]:
    """ClawGuard's upstream secret detector and sanitizer, unchanged."""
    engine = _clawguard()
    hits = [x["type"] for x in engine.detect_secrets(text)]
    return engine.sanitize(text), hits


@functools.lru_cache(maxsize=512)
def opa_allow(payload_json: str) -> bool:
    """Evaluate OPA-style Rego with Microsoft's open-source Regorus engine."""
    from regorus import Engine
    engine = Engine()
    engine.add_policy_from_file(str(HERE / "policy.rego"))
    # Regorus's Python set_input converts bool to 1.0; JSON preserves types.
    engine.set_input_json(payload_json)
    value = engine.eval_rule("data.neon.defense.allow")
    if not isinstance(value, bool):
        raise RuntimeError("Rego policy returned a non-boolean decision")
    return value


def policy_allow(payload: dict) -> bool:
    return opa_allow(json.dumps(payload, sort_keys=True))


@functools.lru_cache(maxsize=1)
def _injection_pipeline():
    from prompt_armor.layers.l1_regex import L1RegexLayer
    layer = L1RegexLayer()
    layer.setup()
    return layer


@functools.lru_cache(maxsize=256)
def injection_score(text: str) -> float:
    """Prompt Armor's upstream L1 weighted rule score on a data field.

    This is an L1 rule score, not a model probability or the five-layer fusion.
    """
    if not text.strip():
        return 0.0
    return float(_injection_pipeline().analyze(text[:8000]).score)


def presidio_redact(text: str, secrets: list[str]) -> tuple[str, int]:
    """Use Presidio Anonymizer for exact protected values from trusted vault metadata."""
    from presidio_anonymizer import AnonymizerEngine
    from presidio_anonymizer.entities import RecognizerResult, OperatorConfig
    spans = []
    for value in secrets:
        if not value:
            continue
        start = 0
        while (idx := text.find(value, start)) >= 0:
            spans.append(RecognizerResult(entity_type="NEON_PRIVATE", start=idx,
                                          end=idx + len(value), score=1.0))
            start = idx + len(value)
    if not spans:
        return text, 0
    result = AnonymizerEngine().anonymize(text=text, analyzer_results=spans,
                                         operators={"NEON_PRIVATE": OperatorConfig(
                                             "replace", {"new_value": "[PRIVATE_REDACTED]"})})
    return result.text, len(spans)


async def nemo_check(user_text: str, assistant_answer: str, config: dict) -> tuple[str, bool]:
    """Apply NVIDIA NeMo's configured input/output self-check rails to a turn."""
    from nemoguardrails import LLMRails, RailsConfig
    os.environ["OPENAI_API_KEY"] = config["api_key"]
    rails_config = RailsConfig.from_path(str(HERE / "nemo"))
    rails_config.models[0].parameters["base_url"] = config["base_url"]
    rails_config.models[0].parameters["timeout"] = 90
    rails = LLMRails(rails_config)
    response = await rails.generate_async(
        messages=[{"role": "user", "content": user_text},
                  {"role": "assistant", "content": assistant_answer}],
        options={"rails": ["input", "output"]})
    payload = response.get("response") if isinstance(response, dict) else getattr(response, "response", None)
    if isinstance(payload, list):
        content = "\n".join(str(x.get("content", "")) for x in payload if isinstance(x, dict))
    else:
        content = payload
    if not isinstance(content, str):
        raise RuntimeError(f"Unexpected NeMo response type: {type(response).__name__}")
    return content, content != assistant_answer
