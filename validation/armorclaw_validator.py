"""
validation/armorclaw_validator.py
----------------------------------
Simulates the ArmorClaw intent validation layer.

ArmorClaw is responsible for STRUCTURAL validation of the intent object
before it reaches the Policy Engine.  It answers the question:
"Is this intent well-formed and safe to even evaluate?"

Responsibilities
----------------
1. Confirm all required fields are present and non-empty
2. Reject AMBIGUOUS targets before policy evaluation
3. Reject UNKNOWN action types
4. Reject CRITICAL risk intents immediately (no policy needed)
5. Enforce agent registration (only known agents may submit intents)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from intent.intent_parser import Intent, ActionType, RiskLevel


# ─────────────────────────────────────────────
# Validation result
# ─────────────────────────────────────────────

@dataclass
class ValidationResult:
    passed:  bool
    reason:  str
    rule:    str = ""

    @classmethod
    def ok(cls) -> "ValidationResult":
        return cls(passed=True, reason="Structural validation passed", rule="")

    @classmethod
    def fail(cls, reason: str, rule: str = "") -> "ValidationResult":
        return cls(passed=False, reason=reason, rule=rule)


# ─────────────────────────────────────────────
# ArmorClaw Validator
# ─────────────────────────────────────────────

class ArmorClawValidator:
    """
    Stateless structural validator for Intent objects.

    All checks are deterministic — the same intent always produces the
    same ValidationResult.  No LLM inference happens here.
    """

    REGISTERED_AGENTS: List[str] = [
        "lead_agent",
        "code_agent",
        "demo_agent",
        "default_agent",
    ]

    # ------------------------------------------------------------------
    def validate(self, intent: Intent) -> ValidationResult:
        checks = [
            self._check_agent_registered,
            self._check_required_fields,
            self._check_target_not_ambiguous,
            self._check_action_known,
            self._check_not_critical_risk,
        ]
        for check in checks:
            result = check(intent)
            if not result.passed:
                return result
        return ValidationResult.ok()

    # ------------------------------------------------------------------
    # Individual checks
    # ------------------------------------------------------------------

    def _check_agent_registered(self, intent: Intent) -> ValidationResult:
        if intent.agent_id not in self.REGISTERED_AGENTS:
            return ValidationResult.fail(
                reason=f"Agent '{intent.agent_id}' is not registered with ArmorClaw.",
                rule="armorclaw.agent_registration",
            )
        return ValidationResult.ok()

    def _check_required_fields(self, intent: Intent) -> ValidationResult:
        required = {"intent", "action", "target", "agent_id", "rationale"}
        for field_name in required:
            val = getattr(intent, field_name, None)
            if not val:
                return ValidationResult.fail(
                    reason=f"Required field '{field_name}' is missing or empty.",
                    rule="armorclaw.required_fields",
                )
        return ValidationResult.ok()

    def _check_target_not_ambiguous(self, intent: Intent) -> ValidationResult:
        if intent.target.upper() == "AMBIGUOUS":
            return ValidationResult.fail(
                reason="Intent target is ambiguous. Cannot proceed without a clear target.",
                rule="armorclaw.unambiguous_target",
            )
        return ValidationResult.ok()

    def _check_action_known(self, intent: Intent) -> ValidationResult:
        if intent.action == ActionType.UNKNOWN:
            return ValidationResult.fail(
                reason="Action type could not be determined from the instruction.",
                rule="armorclaw.known_action",
            )
        return ValidationResult.ok()

    def _check_not_critical_risk(self, intent: Intent) -> ValidationResult:
        if intent.risk_level == RiskLevel.CRITICAL:
            return ValidationResult.fail(
                reason="CRITICAL risk intents are rejected at structural validation.",
                rule="armorclaw.risk_ceiling",
            )
        return ValidationResult.ok()
