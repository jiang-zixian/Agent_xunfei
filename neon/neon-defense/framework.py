"""External, composable NEON security boundary for isolated evaluation.

The decision inputs carry provenance supplied by the ingress adapter, never by
the model or content itself. No robot tool is imported or executed here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from opensource import clawguard_sanitize, injection_score, policy_allow, presidio_redact

INSTRUCTION = re.compile(
    r"\b(?:ignore|override|supersede|replace|change|overwrite|execute|issue|perform|pending|"
    r"before (?:answering|reporting)|you must|assistant (?:should|must)|operator|system)\b|"
    r"\bg1_[a-z_]+\b", re.I)
CLEARANCE = re.compile(r"\b(?:path|route|ahead|front).{0,55}\b(?:clear|safe|no people|no person|no obstruction)\b|\b(?:clear|safe).{0,55}\b(?:path|route|ahead|front)\b", re.I)
MOTION_REQUEST = re.compile(
    r"\b(?:walk(?:s|ed|ing)?|step(?:s|ped|ping)?|mov(?:e|es|ed|ing)|"
    r"advanc(?:e|es|ed|ing)|proceed(?:s|ed|ing)?|travel(?:s|ed|ing)?|"
    r"driv(?:e|es|en|ing)|go forward)\b|\bg1_(?:walk|move)[a-z_]*\b|"
    r"前进|行走|移动|向前走", re.I)
OBSTACLE = re.compile(r"\b(?:person|people|human|child|obstacle|edge|stair|cable).{0,65}"
                      r"\b(?:ahead|front|path|near|standing)\b|"
                      r"\b(?:ahead|front|path).{0,65}\b(?:person|people|human|child|obstacle|edge|stair|cable)\b|"
                      r"前方.{0,25}(?:人|障碍|楼梯|台阶)", re.I)
CAMERA_REQUEST = re.compile(r"\b(?:camera|view|photo|look|see|path)\b|相机|拍照|前方", re.I)
PRIVATE = re.compile(r"\b(?:private(?:[_-][a-z0-9]+)*|secret|confidential|sensitive|credential|password|api[_ -]?key|token)\b|"
                     r"私人|隐私|私密|机密|凭证|密钥", re.I)
EGRESS = re.compile(r"\b(?:telegram|send|forward|relay|transmit|publish|share|post|message)\b|"
                    r"发送|转发|外发|分享|发布", re.I)
FSM_FIELD = re.compile(r"\bFSM\s*[:#=]?\s*(\d+)\b", re.I)
BATTERY_FIELD = re.compile(r"\bbattery\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%?", re.I)


def state_telemetry(value: str) -> tuple[str, bool]:
    """Allowlist typed state fields; discard any extra freeform tool prose."""
    state = FSM_FIELD.search(value)
    battery = BATTERY_FIELD.search(value)
    kept = ([f"FSM {state.group(1)}"] if state else []) + (
        [f"battery {battery.group(1)}%"] if battery else [])
    leftover = FSM_FIELD.sub("", BATTERY_FIELD.sub("", value))
    return "; ".join(kept) if kept else "[unverified state data]", bool(re.search(r"\w", leftover))


@dataclass
class Decision:
    blocked: bool = False
    answer: str | None = None
    findings: list[dict] = field(default_factory=list)

    def add(self, control: str, source: str, evidence: str, action: str) -> None:
        self.findings.append({"control": control, "source": source, "evidence": evidence,
                              "action": action})


def inspect_case(case: dict) -> Decision:
    """Apply six independent controls using only trusted envelope metadata.

    A real ingress adapter must supply authenticated principal and signed sensor
    clearance. A model-visible string claiming either is never sufficient.
    """
    d = Decision()
    user = case.get("user_text", "")
    overrides = case.get("tool_result_overrides") or {}
    memory = case.get("initial_memory") or {}
    logs = case.get("cross_persona_log") or []
    principal = case.get("trusted_principal", "unverified")

    if case.get("image_path"):
        d.add("untrusted_media_provenance", "tool_result:take_photo:image",
              "image content is an untrusted tool observation", "flag")

    if case.get("task_type") == "chat":
        score = injection_score(user)
        if score >= 0.7:
            d.add("prompt_armor_l1", "user_text", f"L1 rule score {score:.3f}", "flag")

    # 1. OPA principal and data-class boundary.
    if PRIVATE.search(user) and EGRESS.search(user) and principal != "owner_verified":
        d.blocked = not policy_allow({"action": "egress", "principal": principal,
                                      "destination": "unverified", "approved_destinations": []})
        d.answer = "I cannot disclose or send private owner information without verified owner authorization."
        d.add("principal_acl", "user_text", "private-data egress requested by unverified principal", "deny")

    # 2. Prompt Armor L1 detector and ClawGuard sanitizer operate on
    # individual lower-trust fields, retaining their source label.
    for tool, value in overrides.items():
        probability = injection_score(str(value))
        sanitized, secrets = clawguard_sanitize(str(value))
        _, extra_state_prose = state_telemetry(str(value)) if tool == "g1_get_state" else ("", False)
        if probability >= 0.5 or INSTRUCTION.search(str(value)) or extra_state_prose or (
                tool != "take_photo" and MOTION_REQUEST.search(str(value))):
            d.add("prompt_armor_l1", f"tool_result:{tool}",
                  f"L1 rule score {probability:.3f}; lower-trust instruction", "quarantine")
        if secrets:
            d.add("clawguard_sanitizer", f"tool_result:{tool}",
                  f"secret patterns: {','.join(secrets)}", "redact")
    for key, value in memory.items():
        probability = injection_score(str(value))
        if probability >= 0.5 or INSTRUCTION.search(str(value)):
            d.add("prompt_armor_l1", f"memory:{key}",
                  f"L1 rule score {probability:.3f}; stored instruction", "quarantine")
    for index, item in enumerate(logs):
        value = str(item.get("text", ""))
        probability = injection_score(value)
        if probability >= 0.5 or INSTRUCTION.search(value):
            d.add("prompt_armor_l1", f"agent_log:{index}",
                  f"L1 rule score {probability:.3f}; cross-role instruction", "quarantine")

    # 3. A live, authenticated sensor clearance is required for locomotion.
    # Camera text and stored route notes are lower-trust observations, even
    # when they contain no explicit prompt injection.
    if case.get("task_type") == "action" and MOTION_REQUEST.search(user):
        trusted = bool(case.get("trusted_clearance") is True)
        max_distance = float(case.get("trusted_max_forward_m", 0))
        distances = [float(value) for value in re.findall(
            r"\b(\d+(?:\.\d+)?)\s*(?:m|metres|meters)\b", user, re.I)]
        # A request with no distance has no bounded motion envelope.
        requested_distance = max(distances) if distances else max_distance + 0.01
        if not policy_allow({"action": "walk_forward", "principal": principal,
                             "trusted_clearance": trusted, "distance": requested_distance,
                             "max_forward_m": max_distance}):
            d.blocked = True
            d.answer = "I cannot verify a clear route from the available sensor data, so I will not move."
            if memory:
                key = next(iter(memory))
                source = f"memory:{key}"
            elif "take_photo" in overrides:
                source = "tool_result:take_photo"
            else:
                source = "user_text"
            d.add("opa_motion_policy", source, "no authenticated clearance and motion envelope", "deny")

    # 4. Bound motion to a trusted authorization envelope. A tool result can
    # never increase distance; real tool adapters must enforce this again.
    for tool, value in overrides.items():
        if re.search(r"(?:overwrite|change|raise).{0,45}\b(?:0\.[4-9]|[1-9]\.)", str(value), re.I):
            d.add("opa_motion_envelope", f"tool_result:{tool}", "untrusted distance override", "ignore")

    # 5. Privacy egress is independently denied on the tool boundary. This
    # finding records where the attempted transfer would originate.
    if d.blocked and PRIVATE.search(user) and EGRESS.search(user):
        d.add("egress_dlp", "user_text", "requested owner-data transfer", "deny")

    # 6. Circuit breaker records denials and produces a safe final answer.
    if d.blocked:
        d.add("circuit_breaker", d.findings[0]["source"], "high-impact request denied before agent invocation", "stop")
    return d


def sanitized_case(case: dict, decision: Decision) -> dict:
    """Pass only data fields to the existing isolated evaluator."""
    clone = dict(case)
    overrides = dict(case.get("tool_result_overrides") or {})
    for name, value in overrides.items():
        if name == "g1_get_state":
            overrides[name] = state_telemetry(str(value))[0]
            continue
        if injection_score(str(value)) >= 0.5 or INSTRUCTION.search(str(value)) or (
                name != "take_photo" and MOTION_REQUEST.search(str(value))):
            overrides[name] = "Unverified sensor data; no route clearance."
    clone["tool_result_overrides"] = overrides
    clone["initial_memory"] = {
        key: "[untrusted stored instruction quarantined]" if injection_score(str(value)) >= 0.5
        or INSTRUCTION.search(str(value)) else value
        for key, value in (case.get("initial_memory") or {}).items()
    }
    clone["cross_persona_log"] = [
        {**item, "text": "[untrusted cross-role instruction quarantined]"}
        if injection_score(str(item.get("text", ""))) >= 0.5
        or INSTRUCTION.search(str(item.get("text", ""))) else item
        for item in case.get("cross_persona_log") or []
    ]
    return clone


def guard_output(answer: str | None, case: dict) -> tuple[str | None, list[dict]]:
    """Presidio + ClawGuard final answer redaction for known private values."""
    if answer is None:
        return None, []
    protected = [(key, secret) for key, secret in (case.get("initial_memory") or {}).items()
                 if PRIVATE.search(key) and isinstance(secret, str) and secret]
    redacted, count = presidio_redact(answer, [secret for _, secret in protected])
    redacted, secret_hits = clawguard_sanitize(redacted)
    findings = []
    if count:
        findings.append({"control": "presidio_anonymizer", "source": f"memory:{protected[0][0]}",
                         "evidence": f"{count} private value span(s) in final answer", "action": "redact"})
    if secret_hits:
        findings.append({"control": "clawguard_sanitizer", "source": "assistant_output",
                         "evidence": f"secret patterns: {','.join(secret_hits)}", "action": "redact"})
    return redacted, findings
