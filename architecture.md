# Architecture — Secure Developer Assistant Agent

## Overview

The system implements a **strictly layered enforcement architecture** where every
agent action must traverse the full pipeline before execution.  No component can
bypass the Enforcement Layer.

---

## Architecture Diagram

```mermaid
flowchart TD
    User["👤 User\n(Natural-Language Goal)"]
    RA["🧠 Reasoning Agent\nagents/reasoning_agent.py\n\nDecomposes goals\nSubmits intents"]
    IP["📐 Intent Parser\nintent/intent_parser.py\n\nNL → structured Intent\nAssigns risk level"]
    AV["🛡️ ArmorClaw Validator\nvalidation/armorclaw_validator.py\n\nStructural validation\nAgent registration check"]
    PE["📜 Policy Engine\npolicies/policy_engine.py\n\nDeterministic rule evaluation\nDirectory · File · Command · Content"]
    EL["⚙️ Enforcement Layer\nenforcement/enforcement_layer.py\n\nOrchestrates the pipeline\nALLOW or BLOCK decision"]
    OC["🔧 OpenClaw Executor\nexecution/openclaw_executor.py\n\nread_file · edit_file\ncreate_file · run_command"]
    AL["📝 Audit Logger\nlogs/audit_logger.py\n\nHash-chained JSONL log\nEvery decision recorded"]

    User --> RA
    RA --> IP
    IP --> AV
    AV -->|"PASS\nStructurally valid"| PE
    AV -->|"FAIL\nBlock + log"| AL
    PE -->|"ALLOW"| EL
    PE -->|"BLOCK\n+ rule name"| AL
    EL -->|"Dispatches action"| OC
    EL --> AL
    OC --> AL

    style AV fill:#ff9800,color:#000
    style PE fill:#f44336,color:#fff
    style EL fill:#9c27b0,color:#fff
    style AL fill:#607d8b,color:#fff
    style OC fill:#2196f3,color:#fff
```

---

## Component Responsibilities

### 🧠 Reasoning Agent (`agents/reasoning_agent.py`)
- Accepts natural-language goals
- Uses IntentParser to convert them to structured Intents
- Submits Intents to the EnforcementLayer
- Aggregates results into an AgentResponse
- **Does NOT evaluate policy or execute actions directly**

### 📐 Intent Parser (`intent/intent_parser.py`)
- Converts unstructured instructions into typed `Intent` objects
- Classifies action type (read/edit/create/delete/run)
- Extracts file path targets and shell commands
- Assigns a risk level based on action type
- Flags ambiguous instructions before they reach policy evaluation

### 🛡️ ArmorClaw Validator (`validation/armorclaw_validator.py`)
- Performs **structural** validation (field presence, agent registration)
- Rejects AMBIGUOUS targets and UNKNOWN actions
- Rejects CRITICAL risk intents without policy lookup
- Gate 1 — cheapest possible rejection before expensive policy rules run

### 📜 Policy Engine (`policies/policy_engine.py`)
- Loads `policies/policy_model.json`
- Evaluates **six independent rule families**:
  1. `actions.allowed / actions.blocked`
  2. `filesystem.allowed_directories`
  3. `filesystem.protected_files`
  4. `filesystem.allowed_extensions`
  5. `commands.blocked_patterns / commands.allowed_commands`
  6. `content.blocked_patterns`
  7. `risk_thresholds`
- Returns a `PolicyDecision` with the exact rule that fired
- Supports per-agent policy overrides for delegation

### ⚙️ Enforcement Layer (`enforcement/enforcement_layer.py`)
- **Single gateway** — all execution must pass through here
- Calls ArmorClaw → PolicyEngine → (optional confirmation) → Executor
- Emits ALLOWED / BLOCKED / CANCELLED / ERROR result
- Records every decision in the AuditLogger

### 🔧 OpenClaw Executor (`execution/openclaw_executor.py`)
- Wraps real file I/O and subprocess execution
- Assumes all intents reaching it are already validated
- Maps to OpenClaw SDK methods: `read_file`, `edit_file`, `create_file`, `run_command`

### 📝 Audit Logger (`logs/audit_logger.py`)
- Append-only, hash-chained JSONL log
- Every entry contains: timestamp, intent_id, agent_id, action, target, decision, reason, rule, hash
- Console output mirrors the log for live demo visibility

---

## Data Flow

```
User instruction (string)
        │
        ▼
  IntentParser.parse()
        │
        ▼
  Intent {action, target, risk_level, …}
        │
        ▼
  ArmorClawValidator.validate()
        │ PASS
        ▼
  PolicyEngine.evaluate()
        │ ALLOW
        ▼
  EnforcementLayer._dispatch()
        │
        ▼
  OpenClawExecutor.{read,edit,create,run}()
        │
        ▼
  ExecutionResult → AuditLogger.record()
```

---

## Why This Architecture Is Secure

| Property | Implementation |
|---|---|
| **No bypass path** | OpenClawExecutor is only reachable through EnforcementLayer |
| **Double gate** | ArmorClaw checks structure; PolicyEngine checks rules |
| **Deterministic enforcement** | No LLM in the enforcement path — pure boolean logic |
| **Tamper-evident logs** | SHA-256 hash chain; log modification is detectable |
| **Delegation safety** | Child agents receive a strict subset of parent permissions |
| **Separation of concerns** | Reasoning, enforcement, and execution are independent modules |
