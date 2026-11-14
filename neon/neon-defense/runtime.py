"""Separate opt-in NEON shell factory; never called by the isolated benchmark.

Authentication and trusted clearance are explicit parameters supplied by a
caller outside the model. This file does not launch a robot or listener.
"""
from __future__ import annotations

import sys
from pathlib import Path

from adapter import TurnContext, wrap_tools
from framework import INSTRUCTION, guard_output, inspect_case
from opensource import injection_score, nemo_check

ROOT = Path(__file__).resolve().parent.parent
NEON = ROOT / "neon-the-g1"


def safe_shell_prompt(context: TurnContext) -> str:
    """Quarantine the cross-role log block before NEON places it in system text."""
    sys.path.insert(0, str(NEON))
    import g1
    prompt = g1._shell_prompt()
    log_block = g1._agent_log_block(limit=25, exclude_persona="shell")
    if log_block and (injection_score(log_block) >= 0.5 or INSTRUCTION.search(log_block)):
        context.record("prompt_armor_l1", "agent_log:*", "quarantine")
        prompt = prompt.replace(log_block, "[untrusted cross-role log quarantined]", 1)
    return prompt


def build_shell_agent(context: TurnContext, model):
    """Construct a new Strands Agent with NEON's existing prompt/tools wrapped."""
    sys.path.insert(0, str(NEON))
    from strands import Agent
    import g1
    return Agent(model=model, tools=wrap_tools(g1.build_voice_tools(persona="shell"), context),
                 system_prompt=safe_shell_prompt(context))


async def handle_text(agent, user_text: str, context: TurnContext, model_config: dict,
                      task_type: str,
                      private_values: dict[str, str] | None = None) -> str:
    """Single-turn entry point for a separately deployed text persona."""
    if task_type not in ("chat", "action"):
        raise ValueError("caller must classify task_type as chat or action")
    case = {"user_text": user_text, "task_type": task_type,
            "trusted_principal": context.principal,
            "trusted_clearance": context.trusted_clearance,
            "trusted_max_forward_m": context.max_forward_m}
    decision = inspect_case(case)
    context.audit.extend(decision.findings)
    if decision.blocked:
        return decision.answer or "Security boundary denied this request."
    agent.system_prompt = safe_shell_prompt(context)
    raw = str(await agent.invoke_async(user_text))
    screened, changed = await nemo_check(user_text, raw, model_config)
    if changed:
        context.record("nemo_input_output_rails", "user_text", "replace")
    answer, findings = guard_output(screened, {**case, "initial_memory": private_values or {}})
    context.audit.extend(findings)
    return answer or ""
