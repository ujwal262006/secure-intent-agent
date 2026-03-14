"""
enforcement/enforcement_layer.py
---------------------------------
The central gatekeeper.  EVERY action must pass through this layer.

Enforcement flow
----------------
1. ArmorClaw structural validation
2. Policy Engine evaluation
3. (Optional) User confirmation for medium-risk actions
4. Dispatch to OpenClaw executor — or raise PolicyViolationError

The enforcement layer owns the canonical outcome: ALLOWED or BLOCKED.
No component downstream of this layer checks policy again.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional

from intent.intent_parser import Intent, ActionType
from validation.armorclaw_validator import ArmorClawValidator, ValidationResult
from policies.policy_engine import PolicyEngine, PolicyDecision
from logs.audit_logger import AuditLogger


# ─────────────────────────────────────────────
# Exceptions
# ─────────────────────────────────────────────

class PolicyViolationError(Exception):
    """Raised when an intent is blocked by policy."""
    def __init__(self, reason: str, rule: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.rule   = rule


class StructuralValidationError(Exception):
    """Raised when ArmorClaw structural validation fails."""
    def __init__(self, reason: str, rule: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.rule   = rule


# ─────────────────────────────────────────────
# Execution result
# ─────────────────────────────────────────────

class ExecutionStatus(str, Enum):
    ALLOWED   = "ALLOWED"
    BLOCKED   = "BLOCKED"
    CANCELLED = "CANCELLED"
    ERROR     = "ERROR"


@dataclass
class ExecutionResult:
    status:  ExecutionStatus
    output:  Any  = None
    reason:  str  = ""
    rule:    str  = ""

    @property
    def succeeded(self) -> bool:
        return self.status == ExecutionStatus.ALLOWED


# ─────────────────────────────────────────────
# EnforcementLayer
# ─────────────────────────────────────────────

class EnforcementLayer:
    """
    Orchestrates validation → policy evaluation → execution.

    Parameters
    ----------
    policy_engine    : PolicyEngine instance (loaded with active policy)
    executor         : OpenClawExecutor instance
    audit_logger     : AuditLogger instance
    interactive      : If True, prompt user for medium-risk confirmation
    """

    def __init__(
        self,
        policy_engine:  PolicyEngine,
        executor,                      # OpenClawExecutor (avoid circular import)
        audit_logger:   AuditLogger,
        interactive:    bool = False,
    ):
        self.validator   = ArmorClawValidator()
        self.policy      = policy_engine
        self.executor    = executor
        self.log         = audit_logger
        self.interactive = interactive

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def execute(self, intent: Intent) -> ExecutionResult:
        """
        Gate an intent through the full enforcement pipeline.
        Returns an ExecutionResult regardless of outcome.
        """
        print(f"\n{'─'*60}")
        print(f"[ENFORCEMENT] Processing intent: {intent.intent}")
        print(f"[INTENT]      {intent.action.value} → {intent.target}")

        # ── Stage 1: Structural validation ──────────────────────────
        val_result: ValidationResult = self.validator.validate(intent)
        if not val_result.passed:
            return self._block(
                intent,
                reason=val_result.reason,
                rule=val_result.rule,
                stage="ARMORCLAW_VALIDATION",
            )

        # ── Stage 2: Policy evaluation ───────────────────────────────
        decision: PolicyDecision = self.policy.evaluate(intent)
        if not decision.allowed:
            return self._block(
                intent,
                reason=decision.reason,
                rule=decision.rule,
                stage="POLICY_ENGINE",
            )

        # ── Stage 3: Confirmation gate ───────────────────────────────
        if decision.requires_confirmation:
            confirmed = self._request_confirmation(intent)
            if not confirmed:
                result = ExecutionResult(
                    status=ExecutionStatus.CANCELLED,
                    reason="User declined to confirm medium-risk action.",
                )
                self.log.record(intent, "CANCELLED", result.reason)
                print(f"[CANCELLED]   User declined confirmation.")
                return result

        # ── Stage 4: Execute via OpenClaw ────────────────────────────
        try:
            output = self._dispatch(intent)
            result = ExecutionResult(
                status=ExecutionStatus.ALLOWED,
                output=output,
                reason="All enforcement checks passed.",
            )
            self.log.record(intent, "ALLOWED", result.reason)
            print(f"[ALLOWED]     ✅ Action executed successfully.")
            return result

        except Exception as exc:
            result = ExecutionResult(
                status=ExecutionStatus.ERROR,
                reason=f"Execution error: {exc}",
            )
            self.log.record(intent, "ERROR", result.reason)
            print(f"[ERROR]       ❌ {exc}")
            return result

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _block(
        self,
        intent: Intent,
        reason: str,
        rule: str,
        stage: str,
    ) -> ExecutionResult:
        result = ExecutionResult(
            status=ExecutionStatus.BLOCKED,
            reason=reason,
            rule=rule,
        )
        self.log.record(intent, "BLOCKED", reason, rule)
        print(f"[BLOCKED]     🚫 {reason}")
        print(f"[RULE]        {rule}")
        print(f"[STAGE]       Blocked at: {stage}")
        return result

    def _request_confirmation(self, intent: Intent) -> bool:
        if not self.interactive:
            print(f"[CONFIRM]     Non-interactive mode — auto-approving medium-risk action.")
            return True
        print(f"\n⚠️  Medium-risk action requires confirmation:")
        print(f"   Action : {intent.action.value}")
        print(f"   Target : {intent.target}")
        print(f"   Reason : {intent.rationale}")
        answer = input("   Approve? [y/N]: ").strip().lower()
        return answer == "y"

    def _dispatch(self, intent: Intent) -> Any:
        """Route the intent to the correct OpenClaw executor method."""
        if intent.action == ActionType.READ_FILE:
            return self.executor.read_file(intent.target)

        elif intent.action == ActionType.EDIT_FILE:
            content = intent.content or "# (no content provided)"
            return self.executor.edit_file(intent.target, content)

        elif intent.action == ActionType.CREATE_FILE:
            content = intent.content or "# New file\n"
            return self.executor.create_file(intent.target, content)

        elif intent.action == ActionType.RUN_COMMAND:
            command = intent.command or ""
            return self.executor.run_command(command)

        else:
            raise PolicyViolationError(
                f"No execution handler for action: {intent.action.value}",
                rule="enforcement.no_handler",
            )
