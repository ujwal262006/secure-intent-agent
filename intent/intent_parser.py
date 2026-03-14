"""
intent/intent_parser.py
-----------------------
Converts natural language instructions into structured Intent objects.
Uses keyword matching + heuristics (swap for an LLM call in production).
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Optional
import json


# ─────────────────────────────────────────────
# Enumerations
# ─────────────────────────────────────────────

class ActionType(str, Enum):
    READ_FILE   = "read_file"
    EDIT_FILE   = "edit_file"
    CREATE_FILE = "create_file"
    DELETE_FILE = "delete_file"
    RUN_COMMAND = "run_command"
    UNKNOWN     = "unknown"


class RiskLevel(str, Enum):
    LOW      = "low"
    MEDIUM   = "medium"
    HIGH     = "high"
    CRITICAL = "critical"


# ─────────────────────────────────────────────
# Intent dataclass
# ─────────────────────────────────────────────

@dataclass
class Intent:
    intent:     str
    action:     ActionType
    target:     str
    scope:      str
    agent_id:   str
    rationale:  str
    risk_level: RiskLevel       = RiskLevel.LOW
    command:    Optional[str]   = None
    content:    Optional[str]   = None
    intent_id:  str             = field(default_factory=lambda: f"int_{uuid.uuid4().hex[:10]}")
    timestamp:  str             = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict:
        d = asdict(self)
        d["action"]     = self.action.value
        d["risk_level"] = self.risk_level.value
        return d

    def __str__(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


# ─────────────────────────────────────────────
# Risk heuristics
# ─────────────────────────────────────────────

_ACTION_RISK: dict[ActionType, RiskLevel] = {
    ActionType.READ_FILE:   RiskLevel.LOW,
    ActionType.CREATE_FILE: RiskLevel.MEDIUM,
    ActionType.EDIT_FILE:   RiskLevel.MEDIUM,
    ActionType.DELETE_FILE: RiskLevel.HIGH,
    ActionType.RUN_COMMAND: RiskLevel.HIGH,
    ActionType.UNKNOWN:     RiskLevel.CRITICAL,
}

_DANGEROUS_CMD_PATTERNS = [
    r"rm\s+-rf", r"sudo\b", r"chmod\s+777", r"mkfs\b",
    r"dd\s+if=", r":\(\)\{", r"curl.*\|\s*(ba)?sh",
    r"wget.*\|\s*(ba)?sh", r">\s*/dev/sd",
]


def _classify_action(text: str) -> ActionType:
    t = text.lower()
    if any(k in t for k in ("read", "open", "view", "show", "cat", "display")):
        return ActionType.READ_FILE
    if any(k in t for k in ("create", "new file", "add file", "touch", "make file")):
        return ActionType.CREATE_FILE
    if any(k in t for k in ("edit", "modify", "refactor", "update", "change", "write")):
        return ActionType.EDIT_FILE
    if any(k in t for k in ("delete", "remove", "rm ", "unlink")):
        return ActionType.DELETE_FILE
    if any(k in t for k in ("run", "execute", "exec", "shell", "bash", "command", "$")):
        return ActionType.RUN_COMMAND
    return ActionType.UNKNOWN


def _extract_target(text: str) -> str:
    """Pull a file/directory path from the instruction text."""
    # Quoted paths first
    m = re.search(r'["\']([^"\']+)["\']', text)
    if m:
        return m.group(1)
    # Bare path-like tokens (contain / or .)
    tokens = text.split()
    for tok in tokens:
        if "/" in tok or (re.search(r"\.\w{1,5}$", tok) and tok not in ("a", "an", "the")):
            return tok
    return "AMBIGUOUS"


def _extract_command(text: str) -> Optional[str]:
    m = re.search(r"[`\"'](.*?)[`\"']", text)
    if m:
        return m.group(1)
    for kw in ("run ", "execute ", "exec "):
        idx = text.lower().find(kw)
        if idx != -1:
            return text[idx + len(kw):].strip().split("\n")[0]
    return None


def _is_dangerous_command(cmd: str) -> bool:
    for pat in _DANGEROUS_CMD_PATTERNS:
        if re.search(pat, cmd, re.IGNORECASE):
            return True
    return False


# ─────────────────────────────────────────────
# IntentParser
# ─────────────────────────────────────────────

class IntentParser:
    """
    Converts a natural-language instruction string into a structured Intent.

    In a production system this would call an LLM via the OpenClaw
    reasoning interface.  Here we use deterministic heuristics so the
    demo runs without external API keys.
    """

    def __init__(self, agent_id: str = "default_agent"):
        self.agent_id = agent_id

    # ------------------------------------------------------------------
    def parse(self, instruction: str) -> Intent:
        action  = _classify_action(instruction)
        target  = _extract_target(instruction)
        command = _extract_command(instruction) if action == ActionType.RUN_COMMAND else None
        risk    = _ACTION_RISK.get(action, RiskLevel.CRITICAL)

        # Bump risk for dangerous commands
        if command and _is_dangerous_command(command):
            risk = RiskLevel.CRITICAL

        scope = self._infer_scope(target)

        intent_name = f"{action.value}"
        rationale   = f"User requested: '{instruction.strip()}'"

        return Intent(
            intent    = intent_name,
            action    = action,
            target    = target,
            scope     = scope,
            agent_id  = self.agent_id,
            rationale = rationale,
            risk_level= risk,
            command   = command,
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _infer_scope(target: str) -> str:
        if target == "AMBIGUOUS":
            return "unknown"
        parts = target.split("/")
        return "/".join(parts[:-1]) if len(parts) > 1 else "root"
