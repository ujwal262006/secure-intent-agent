"""
agents/reasoning_agent.py
--------------------------
The Reasoning Agent is the top-level orchestrator.

Responsibilities
----------------
1. Accept a natural-language goal from the user or an orchestration layer
2. Decompose complex goals into atomic subtasks (single-step here for clarity)
3. Use the IntentParser to convert each subtask into a structured Intent
4. Submit each Intent to the EnforcementLayer for gated execution
5. Aggregate results and return a structured response

The Reasoning Agent does NOT:
  • Evaluate policies (that's the PolicyEngine)
  • Execute actions directly (that's the OpenClawExecutor)
  • Make enforcement decisions (that's the EnforcementLayer)

This separation ensures the reasoning layer can be swapped (e.g., replaced
with an LLM-based planner) without affecting the enforcement or execution.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from intent.intent_parser import Intent, IntentParser
from enforcement.enforcement_layer import EnforcementLayer, ExecutionResult, ExecutionStatus


# ─────────────────────────────────────────────
# Agent response model
# ─────────────────────────────────────────────

@dataclass
class AgentResponse:
    goal:     str
    steps:    List[dict] = field(default_factory=list)
    success:  bool       = True

    def add_step(
        self,
        instruction: str,
        intent:      Intent,
        result:      ExecutionResult,
    ) -> None:
        self.steps.append({
            "instruction": instruction,
            "intent_id":   intent.intent_id,
            "action":      intent.action.value,
            "target":      intent.target,
            "status":      result.status.value,
            "reason":      result.reason,
        })
        if result.status != ExecutionStatus.ALLOWED:
            self.success = False

    def print_summary(self) -> None:
        print(f"\n{'═'*60}")
        print(f"  AGENT RESPONSE SUMMARY")
        print(f"  Goal: {self.goal}")
        print(f"  Steps executed: {len(self.steps)}")
        print(f"  Overall success: {'✅ Yes' if self.success else '🚫 Partially blocked'}")
        print(f"{'═'*60}")
        for i, step in enumerate(self.steps, 1):
            icon = "✅" if step["status"] == "ALLOWED" else "🚫"
            print(f"  Step {i}: {icon} [{step['status']}] {step['action']} → {step['target']}")
        print(f"{'═'*60}\n")


# ─────────────────────────────────────────────
# ReasoningAgent
# ─────────────────────────────────────────────

class ReasoningAgent:
    """
    Top-level agent that reasons about a goal and submits intents
    through the enforcement pipeline.

    Parameters
    ----------
    agent_id    : Unique identifier for this agent (must be registered in ArmorClaw)
    enforcement : EnforcementLayer instance (the single execution gateway)
    """

    def __init__(
        self,
        agent_id:    str,
        enforcement: EnforcementLayer,
    ):
        self.agent_id   = agent_id
        self.enforcement= enforcement
        self.parser     = IntentParser(agent_id=agent_id)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def execute_goal(self, goal: str) -> AgentResponse:
        """
        Parse a natural-language goal and execute it through enforcement.

        For complex multi-step goals this would call a planner to decompose
        the goal into subtasks.  Here each goal is treated as one instruction.
        """
        print(f"\n{'═'*60}")
        print(f"  REASONING AGENT: {self.agent_id}")
        print(f"  Goal: {goal}")
        print(f"{'═'*60}")

        response = AgentResponse(goal=goal)

        # Single-step execution (extend with a planner loop for multi-step)
        intent = self.parser.parse(goal)

        print(f"\n[INTENT PARSED]")
        print(f"  action     : {intent.action.value}")
        print(f"  target     : {intent.target}")
        print(f"  risk_level : {intent.risk_level.value}")
        print(f"  intent_id  : {intent.intent_id}")

        result = self.enforcement.execute(intent)
        response.add_step(instruction=goal, intent=intent, result=result)

        response.print_summary()
        return response

    def execute_instruction(
        self,
        instruction: str,
        content: Optional[str] = None,
    ) -> ExecutionResult:
        """
        Execute a single instruction with optional file content.
        Lower-level than execute_goal — used by delegation and sub-agents.
        """
        intent = self.parser.parse(instruction)
        if content is not None:
            intent.content = content
        return self.enforcement.execute(intent)
