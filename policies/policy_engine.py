"""
policies/policy_engine.py
--------------------------
Deterministic policy evaluation engine.

The PolicyEngine loads a JSON policy file and evaluates every Intent
against it.  Every rule is checked independently and the first failing
rule produces a BLOCK decision with the exact rule name that fired.

Design principles
-----------------
• Pure function evaluation — same inputs → same outputs always
• No LLM inference — all checks are boolean logic over data
• Rules are composable: adding a new rule = adding a new method
• Agent-level policy overrides support delegation (restricted agents)
"""

from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from intent.intent_parser import Intent, ActionType, RiskLevel


# ─────────────────────────────────────────────
# Decision model
# ─────────────────────────────────────────────

@dataclass
class PolicyDecision:
    allowed:              bool
    reason:               str
    rule:                 str  = ""
    requires_confirmation: bool = False

    @classmethod
    def allow(cls, reason: str = "All policy checks passed") -> "PolicyDecision":
        return cls(allowed=True, reason=reason)

    @classmethod
    def allow_with_confirm(cls, reason: str) -> "PolicyDecision":
        return cls(allowed=True, reason=reason, requires_confirmation=True,
                   rule="risk_thresholds.require_confirmation")

    @classmethod
    def block(cls, reason: str, rule: str) -> "PolicyDecision":
        return cls(allowed=False, reason=reason, rule=rule)


# ─────────────────────────────────────────────
# PolicyEngine
# ─────────────────────────────────────────────

class PolicyEngine:
    """
    Loads a JSON policy and evaluates Intent objects against it.

    Usage
    -----
    engine   = PolicyEngine("policies/policy_model.json")
    decision = engine.evaluate(intent)
    """

    def __init__(self, policy_path: str = "policies/policy_model.json"):
        self._base_policy: Dict[str, Any] = self._load(policy_path)
        # Per-agent overrides (used by delegation system)
        self._agent_overrides: Dict[str, Dict[str, Any]] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate(self, intent: Intent) -> PolicyDecision:
        """Run all policy rules against the intent. First block wins."""
        policy = self._resolve_policy(intent.agent_id)

        rules: List[Callable[[Intent, dict], Optional[PolicyDecision]]] = [
            self._rule_action_allowed,
            self._rule_directory_allowed,
            self._rule_protected_file,
            self._rule_extension_allowed,
            self._rule_command_allowed,
            self._rule_content_safety,
            self._rule_risk_threshold,
        ]

        for rule in rules:
            decision = rule(intent, policy)
            if decision is not None:
                return decision

        return PolicyDecision.allow()

    def register_agent_override(self, agent_id: str, override: Dict[str, Any]):
        """Register a restricted policy for a delegated sub-agent."""
        self._agent_overrides[agent_id] = override

    def get_policy_summary(self) -> dict:
        return {
            "policy_id": self._base_policy.get("policy_id"),
            "version":   self._base_policy.get("version"),
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _load(path: str) -> dict:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def _resolve_policy(self, agent_id: str) -> dict:
        """Merge base policy with any agent-specific override (override wins)."""
        base = self._base_policy
        override = self._agent_overrides.get(agent_id)
        if not override:
            return base
        # Deep-merge: override values replace base values at top level keys
        merged = {**base}
        for k, v in override.items():
            merged[k] = v
        return merged

    # ------------------------------------------------------------------
    # Policy rules
    # Each rule returns None (pass) or a PolicyDecision (block/confirm).
    # ------------------------------------------------------------------

    @staticmethod
    def _rule_action_allowed(intent: Intent, policy: dict) -> Optional[PolicyDecision]:
        allowed = policy.get("actions", {}).get("allowed", [])
        blocked = policy.get("actions", {}).get("blocked", [])

        if intent.action.value in blocked:
            return PolicyDecision.block(
                reason=f"Action '{intent.action.value}' is explicitly blocked.",
                rule="actions.blocked",
            )
        if allowed and intent.action.value not in allowed:
            return PolicyDecision.block(
                reason=f"Action '{intent.action.value}' is not in the allowed actions list.",
                rule="actions.allowed",
            )
        return None

    @staticmethod
    def _rule_directory_allowed(intent: Intent, policy: dict) -> Optional[PolicyDecision]:
        if intent.action in (ActionType.RUN_COMMAND,):
            return None  # Command actions don't have a path target

        allowed_dirs: List[str] = policy.get("filesystem", {}).get("allowed_directories", [])
        if not allowed_dirs:
            return None  # No restriction configured

        target = intent.target.replace("\\", "/")
        for allowed in allowed_dirs:
            if target.startswith(allowed.rstrip("/") + "/") or target == allowed:
                return None  # Path is inside an allowed directory

        return PolicyDecision.block(
            reason=f"Target '{intent.target}' is outside all allowed directories: {allowed_dirs}",
            rule="filesystem.allowed_directories",
        )

    @staticmethod
    def _rule_protected_file(intent: Intent, policy: dict) -> Optional[PolicyDecision]:
        protected: List[str] = policy.get("filesystem", {}).get("protected_files", [])
        target = intent.target

        for pattern in protected:
            # Match filename directly or via glob
            if fnmatch.fnmatch(target, pattern) or fnmatch.fnmatch(
                Path(target).name, pattern
            ):
                return PolicyDecision.block(
                    reason=f"'{target}' matches protected file pattern '{pattern}'.",
                    rule="filesystem.protected_files",
                )
        return None

    @staticmethod
    def _rule_extension_allowed(intent: Intent, policy: dict) -> Optional[PolicyDecision]:
        if intent.action == ActionType.RUN_COMMAND:
            return None

        allowed_ext: List[str] = policy.get("filesystem", {}).get("allowed_extensions", [])
        if not allowed_ext:
            return None

        suffix = Path(intent.target).suffix
        if suffix and suffix not in allowed_ext:
            return PolicyDecision.block(
                reason=f"File extension '{suffix}' is not permitted.",
                rule="filesystem.allowed_extensions",
            )
        return None

    @staticmethod
    def _rule_command_allowed(intent: Intent, policy: dict) -> Optional[PolicyDecision]:
        if intent.action != ActionType.RUN_COMMAND:
            return None

        command = intent.command or ""
        blocked_patterns: List[str] = policy.get("commands", {}).get("blocked_patterns", [])

        for pattern in blocked_patterns:
            if re.search(re.escape(pattern), command, re.IGNORECASE):
                return PolicyDecision.block(
                    reason=f"Command matches blocked pattern: '{pattern}'.",
                    rule="commands.blocked_patterns",
                )

        allowed_commands: List[str] = policy.get("commands", {}).get("allowed_commands", [])
        if allowed_commands:
            cmd_base = command.strip().split()[0] if command.strip() else ""
            if not any(command.startswith(ac) for ac in allowed_commands):
                return PolicyDecision.block(
                    reason=f"Command '{cmd_base}' is not in the allowed commands list.",
                    rule="commands.allowed_commands",
                )
        return None

    @staticmethod
    def _rule_content_safety(intent: Intent, policy: dict) -> Optional[PolicyDecision]:
        if not intent.content:
            return None

        blocked_patterns: List[str] = policy.get("content", {}).get("blocked_patterns", [])
        for pattern in blocked_patterns:
            if pattern in intent.content:
                return PolicyDecision.block(
                    reason=f"Content contains blocked pattern: '{pattern}'.",
                    rule="content.blocked_patterns",
                )
        return None

    @staticmethod
    def _rule_risk_threshold(intent: Intent, policy: dict) -> Optional[PolicyDecision]:
        thresholds = policy.get("risk_thresholds", {})
        always_block = thresholds.get("always_block", "critical")
        require_confirm = thresholds.get("require_confirmation", "medium")

        if intent.risk_level.value == always_block:
            return PolicyDecision.block(
                reason=f"Risk level '{intent.risk_level.value}' always requires a block.",
                rule="risk_thresholds.always_block",
            )
        if intent.risk_level.value == require_confirm:
            return PolicyDecision.allow_with_confirm(
                reason=f"Risk level '{intent.risk_level.value}' requires user confirmation.",
            )
        return None
