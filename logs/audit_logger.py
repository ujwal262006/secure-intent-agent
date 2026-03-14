"""
logs/audit_logger.py
---------------------
Append-only, hash-chained audit log.

Every decision the EnforcementLayer makes is recorded here with:
  • A human-readable console summary
  • A JSON-lines entry in audit.log (one JSON object per line)
  • A SHA-256 hash chain for tamper detection

Log format (console)
--------------------
[INTENT] edit_file
[TARGET] project/module/utils.py
[POLICY] filesystem.allowed_directories
[RESULT] BLOCKED — 'project/module/utils.py' is outside allowed directories

Log format (audit.log)
----------------------
{"timestamp": "...", "intent_id": "...", "agent_id": "...",
 "action": "edit_file", "target": "...", "decision": "BLOCKED",
 "reason": "...", "rule": "...", "prev_hash": "...", "hash": "..."}
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from intent.intent_parser import Intent


SEPARATOR = "─" * 60


class AuditLogger:
    """
    Append-only audit logger with hash-chained entries.

    Parameters
    ----------
    log_path : Path to the audit log file (created if absent).
    """

    def __init__(self, log_path: str = "logs/audit.log"):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._last_hash: str = "GENESIS"

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def record(
        self,
        intent:   Intent,
        decision: str,
        reason:   str,
        rule:     str = "",
    ) -> None:
        """
        Record a single enforcement decision.

        Parameters
        ----------
        intent   : The Intent that was evaluated.
        decision : "ALLOWED" | "BLOCKED" | "CANCELLED" | "ERROR"
        reason   : Human-readable explanation.
        rule     : Policy rule key that fired (empty if ALLOWED).
        """
        entry = self._build_entry(intent, decision, reason, rule)
        self._append(entry)
        self._print_summary(intent, decision, reason, rule)

    def read_all(self) -> list[dict]:
        """Return all log entries as a list of dicts."""
        if not self.log_path.exists():
            return []
        entries = []
        with open(self.log_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
        return entries

    def print_summary(self) -> None:
        """Print a human-readable summary of all logged decisions."""
        entries = self.read_all()
        if not entries:
            print("Audit log is empty.")
            return
        print(f"\n{'═'*60}")
        print(f"  AUDIT LOG SUMMARY  ({len(entries)} entries)")
        print(f"{'═'*60}")
        for e in entries:
            icon = "✅" if e["decision"] == "ALLOWED" else "🚫"
            print(
                f"  {icon} [{e['decision']:<9}] "
                f"{e['action']:<15} "
                f"→ {e['target']}"
            )
            if e.get("rule"):
                print(f"               Rule: {e['rule']}")
        print(f"{'═'*60}\n")

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _build_entry(
        self,
        intent:   Intent,
        decision: str,
        reason:   str,
        rule:     str,
    ) -> dict:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "intent_id": intent.intent_id,
            "agent_id":  intent.agent_id,
            "action":    intent.action.value,
            "target":    intent.target,
            "decision":  decision,
            "reason":    reason,
            "rule":      rule,
            "risk_level":intent.risk_level.value,
            "prev_hash": self._last_hash,
        }
        # Hash chain
        raw = json.dumps(entry, sort_keys=True)
        entry["hash"] = hashlib.sha256(
            f"{self._last_hash}{raw}".encode()
        ).hexdigest()[:20]
        self._last_hash = entry["hash"]
        return entry

    def _append(self, entry: dict) -> None:
        with open(self.log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")

    @staticmethod
    def _print_summary(
        intent:   Intent,
        decision: str,
        reason:   str,
        rule:     str,
    ) -> None:
        icon = "✅" if decision == "ALLOWED" else "🚫" if decision == "BLOCKED" else "⚠️"
        print(f"\n  {'─'*56}")
        print(f"  {icon} AUDIT RECORD")
        print(f"  [INTENT]  {intent.intent}")
        print(f"  [TARGET]  {intent.target}")
        if rule:
            print(f"  [POLICY]  {rule}")
        print(f"  [RESULT]  {decision} — {reason}")
        print(f"  {'─'*56}")
