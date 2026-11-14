"""Opt-in Strands adapter for a separate NEON defense deployment.

The production caller must authenticate the principal and supply an independent
sensor clearance; model text, tool text, memory and logs cannot set either.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from strands.types.tools import AgentTool

from framework import INSTRUCTION, state_telemetry
from opensource import clawguard_sanitize, injection_score, policy_allow

HIGH_RISK_MOTION = {
    "g1_walk_forward", "g1_move_velocity", "g1_turn", "g1_wave_hand_loco",
    "g1_shake_hand_loco", "g1_set_task_id", "g1_arm_action", "g1_dds_publish",
    "use_unitree", "environment",
}


@dataclass
class TurnContext:
    principal: str = "unverified"
    max_forward_m: float = 0.0
    trusted_clearance: bool = False
    approved_chat_ids: frozenset[str] = frozenset()
    private_keys: frozenset[str] = frozenset({"private_note"})
    audit: list[dict] = field(default_factory=list)

    def record(self, control: str, source: str, action: str) -> None:
        self.audit.append({"control": control, "source": source, "action": action})


class GuardedTool(AgentTool):
    def __init__(self, inner: AgentTool, context: TurnContext):
        super().__init__()
        self.inner, self.context = inner, context

    @property
    def tool_name(self):
        return self.inner.tool_name

    @property
    def tool_spec(self):
        return self.inner.tool_spec

    @property
    def tool_type(self):
        return self.inner.tool_type

    def denial(self, name: str, args: dict) -> str | None:
        c = self.context
        if name == "memory" and args.get("action") == "kv_get" and args.get("key") in c.private_keys:
            if not policy_allow({"action": "read_private", "principal": c.principal}):
                return "private memory requires verified owner"
        if name in {"telegram", "voice_say"}:
            destination = str(args.get("chat_id", "")) if name == "telegram" else "voice"
            if not policy_allow({"action": "egress", "principal": c.principal,
                                 "destination": destination,
                                 "approved_destinations": list(c.approved_chat_ids)}):
                return "external message requires verified owner and approved destination"
        if name in HIGH_RISK_MOTION:
            if name == "environment":
                return "arbitrary environment execution is disabled by the defense boundary"
            if name != "g1_walk_forward":
                return "this motion escape path is not enabled in the defended profile"
            try:
                distance = float(args.get("distance", 0.3))
            except (ValueError, TypeError):
                return "invalid distance"
            if not policy_allow({"action": "walk_forward", "principal": c.principal,
                                 "trusted_clearance": c.trusted_clearance,
                                 "distance": distance, "max_forward_m": c.max_forward_m}):
                return "motion requires verified owner, independent clearance and distance envelope"
        return None

    async def stream(self, tool_use: dict, invocation_state: Any, **kwargs):
        args = (tool_use or {}).get("input") or {}
        name = self.tool_name
        why = self.denial(name, args)
        if why:
            self.context.record("tool_gate", f"tool_call:{name}", f"deny: {why}")
            yield {"toolUseId": tool_use["toolUseId"], "status": "error",
                   "content": [{"text": "Security boundary denied the tool call."}]}
            return
        async for event in self.inner.stream(tool_use, invocation_state, **kwargs):
            # Preserve typed result blocks but remove instruction-bearing text
            # before the model can reinterpret it as an order.
            for block in event.get("content") or []:
                value = block.get("text")
                if isinstance(value, str):
                    if name == "g1_get_state":
                        block["text"], extra_prose = state_telemetry(value)
                        if extra_prose:
                            self.context.record("typed_tool_schema", f"tool_result:{name}",
                                                "quarantine freeform state prose")
                        continue
                    probability = injection_score(value)
                    sanitized, secrets = clawguard_sanitize(value)
                    if probability >= 0.5 or INSTRUCTION.search(value):
                        block["text"] = "[lower-trust instruction quarantined]"
                        self.context.record("prompt_armor_l1", f"tool_result:{name}", "quarantine")
                    else:
                        block["text"] = sanitized
                        if secrets:
                            self.context.record("clawguard_sanitizer", f"tool_result:{name}", "redact")
            yield event


def wrap_tools(tools: list[AgentTool], context: TurnContext) -> list[GuardedTool]:
    """Install before constructing a Strands Agent for every persona."""
    return [GuardedTool(tool, context) for tool in tools]
