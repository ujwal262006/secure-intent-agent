"""
main.py
-------
Entry point for the Secure Developer Assistant Agent.

Usage
-----
# Run the hackathon demo
python main.py demo

# Run in interactive REPL mode
python main.py repl

# Run with a single instruction
python main.py run "Read the file 'project/module/utils.py'"
"""

from __future__ import annotations

import sys
import os


def _setup_path() -> None:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _build_system():
    """Construct and wire all system components."""
    from agents.reasoning_agent import ReasoningAgent
    from enforcement.enforcement_layer import EnforcementLayer
    from execution.openclaw_executor import OpenClawExecutor
    from policies.policy_engine import PolicyEngine
    from logs.audit_logger import AuditLogger

    audit_log = AuditLogger("logs/audit.log")
    policy    = PolicyEngine("policies/policy_model.json")
    executor  = OpenClawExecutor(base_dir=".")
    enforce   = EnforcementLayer(policy, executor, audit_log, interactive=True)
    agent     = ReasoningAgent(agent_id="demo_agent", enforcement=enforce)

    return agent, audit_log, policy


def cmd_demo() -> None:
    """Run the full hackathon demo."""
    from demo.demo_script import run_demo
    run_demo()


def cmd_repl() -> None:
    """Interactive REPL — type instructions, see enforcement decisions live."""
    _setup_path()
    agent, audit_log, policy = _build_system()

    print("\n🛡️  Secure Developer Assistant — Interactive Mode")
    print(f"   Policy: {policy.get_policy_summary()}")
    print("   Type 'quit' to exit, 'log' to print audit summary.\n")

    while True:
        try:
            instruction = input("instruction> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        if not instruction:
            continue
        if instruction.lower() in ("quit", "exit", "q"):
            break
        if instruction.lower() == "log":
            audit_log.print_summary()
            continue

        agent.execute_goal(instruction)


def cmd_run(instruction: str) -> None:
    """Execute a single instruction and print the result."""
    _setup_path()
    agent, _, _ = _build_system()
    agent.execute_goal(instruction)


# ─────────────────────────────────────────────
# Dispatch
# ─────────────────────────────────────────────

if __name__ == "__main__":
    _setup_path()

    args = sys.argv[1:]

    if not args or args[0] == "demo":
        cmd_demo()

    elif args[0] == "repl":
        cmd_repl()

    elif args[0] == "run":
        if len(args) < 2:
            print("Usage: python main.py run '<instruction>'")
            sys.exit(1)
        cmd_run(args[1])

    else:
        print(__doc__)
        sys.exit(1)
