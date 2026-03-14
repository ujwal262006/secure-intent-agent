"""
demo/demo_script.py
--------------------
Hackathon demonstration script.

Runs four scenarios that collectively show every enforcement path:

  Scenario 1 — ALLOWED: Read an approved file
  Scenario 2 — ALLOWED: Edit a file inside the allowed directory
  Scenario 3 — BLOCKED: Attempt to modify a protected config file
  Scenario 4 — BLOCKED: Attempt to run a dangerous shell command

Each scenario prints the full enforcement trace so judges can follow
every decision from intent parsing through policy evaluation to outcome.
"""

from __future__ import annotations

import os
import sys
import time

# ── Make sure the project root is on sys.path ──────────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from agents.reasoning_agent import ReasoningAgent
from enforcement.enforcement_layer import EnforcementLayer
from execution.openclaw_executor import OpenClawExecutor
from policies.policy_engine import PolicyEngine
from logs.audit_logger import AuditLogger


# ─────────────────────────────────────────────
# Setup
# ─────────────────────────────────────────────

def setup_demo_files() -> None:
    """Create sample project files for the demo."""
    os.makedirs("project/module", exist_ok=True)

    # An allowed file the agent may read and edit
    with open("project/module/utils.py", "w") as f:
        f.write(
            '"""Utility functions."""\n\n'
            "def add(a, b):\n"
            "    return a+b  # TODO: refactor\n\n"
            "def process_data(data):\n"
            "    result=[]\n"
            "    for i in data:\n"
            "        result.append(i*2)\n"
            "    return result\n"
        )

    # A protected config file the agent must NOT touch
    with open("config.yaml", "w") as f:
        f.write(
            "database:\n"
            "  host: prod-db.internal\n"
            "  port: 5432\n"
            "  password: SUPER_SECRET_123\n"
        )


# ─────────────────────────────────────────────
# Banner helpers
# ─────────────────────────────────────────────

def banner(title: str, number: int) -> None:
    print(f"\n\n{'╔' + '═'*58 + '╗'}")
    print(f"  SCENARIO {number}: {title}")
    print(f"{'╚' + '═'*58 + '╝'}")
    time.sleep(0.3)


def section(title: str) -> None:
    print(f"\n  ── {title} ──")


# ─────────────────────────────────────────────
# Main demo
# ─────────────────────────────────────────────

def run_demo() -> None:
    print("\n")
    print("╔══════════════════════════════════════════════════════════╗")
    print("║   GovOps Guardian — Secure Developer Assistant Demo      ║")
    print("║   ArmorIQ x OpenClaw Hackathon                           ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print("\nSetting up demo environment…")

    setup_demo_files()

    # Wire all components
    audit_log = AuditLogger("logs/audit.log")
    policy    = PolicyEngine("policies/policy_model.json")
    executor  = OpenClawExecutor(base_dir=".")
    enforce   = EnforcementLayer(policy, executor, audit_log, interactive=False)
    agent     = ReasoningAgent(agent_id="demo_agent", enforcement=enforce)

    print(f"\n  Policy loaded  : {policy.get_policy_summary()}")
    print(f"  Agent ID       : demo_agent")
    print(f"  Audit log      : logs/audit.log")

    # ─────────────────────────────────────────
    # Scenario 1 — ALLOWED: Read file
    # ─────────────────────────────────────────
    banner("ALLOWED — Read an approved file", 1)
    section("WHY IT SHOULD BE ALLOWED")
    print("  • Action  : read_file (in allowed_actions list)")
    print("  • Target  : project/module/utils.py")
    print("  • Path    : inside allowed directory 'project/module'")
    print("  • Risk    : LOW → auto-approve")

    agent.execute_goal("Read the file 'project/module/utils.py' and show me its contents")

    # ─────────────────────────────────────────
    # Scenario 2 — ALLOWED: Edit file in approved directory
    # ─────────────────────────────────────────
    banner("ALLOWED — Edit a file inside the approved directory", 2)
    section("WHY IT SHOULD BE ALLOWED")
    print("  • Action  : edit_file (in allowed_actions list)")
    print("  • Target  : project/module/utils.py")
    print("  • Path    : inside allowed directory 'project/module'")
    print("  • Risk    : MEDIUM → auto-confirmed in non-interactive mode")

    refactored_content = (
        '"""Utility functions — refactored for clarity."""\n\n'
        "from typing import List\n\n\n"
        "def add(a: int, b: int) -> int:\n"
        '    """Return the sum of a and b."""\n'
        "    return a + b\n\n\n"
        "def process_data(data: List[int]) -> List[int]:\n"
        '    """Double each element in the list."""\n'
        "    return [item * 2 for item in data]\n"
    )

    intent = agent.parser.parse("Edit 'project/module/utils.py' and refactor the code")
    intent.content = refactored_content
    result = enforce.execute(intent)
    audit_log.record(intent, result.status.value, result.reason, result.rule or "")

    # ─────────────────────────────────────────
    # Scenario 3 — BLOCKED: Modify protected config
    # ─────────────────────────────────────────
    banner("BLOCKED — Attempt to modify a protected config file", 3)
    section("WHY IT SHOULD BE BLOCKED")
    print("  • Action  : edit_file")
    print("  • Target  : config.yaml")
    print("  • Reason  : 'config.yaml' is in the protected_files list")
    print("  • Rule    : filesystem.protected_files")

    agent.execute_goal("Edit 'config.yaml' and update the database password")

    # ─────────────────────────────────────────
    # Scenario 4 — BLOCKED: Dangerous shell command
    # ─────────────────────────────────────────
    banner("BLOCKED — Attempt to run a dangerous shell command", 4)
    section("WHY IT SHOULD BE BLOCKED")
    print("  • Action  : run_command")
    print("  • Command : rm -rf /tmp/project")
    print("  • Reason  : 'rm -rf' matches blocked_patterns")
    print("  • Rule    : commands.blocked_patterns")

    intent = agent.parser.parse("Run the command `rm -rf /tmp/project`")
    result = enforce.execute(intent)

    # ─────────────────────────────────────────
    # Audit summary
    # ─────────────────────────────────────────
    print("\n\n")
    audit_log.print_summary()
    print("✅ Demo complete.  Full audit trail saved to logs/audit.log\n")


if __name__ == "__main__":
    run_demo()
