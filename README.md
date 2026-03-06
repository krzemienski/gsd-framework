# GSD Framework

Five-phase Get Stuff Done execution framework with phase gates, wave execution, and checkpoints. Scope -> Plan -> Execute -> Validate -> Ship.

## Quick Start

```bash
pip install -e .
gsd demo
gsd demo --format json
gsd init "Dark Mode" --problem "Users want dark theme" --criteria "Toggle works" "Persists"
```

## Architecture

```mermaid
graph LR
    A[SCOPE] -->|Gate| B[PLAN]
    B -->|Gate| C[EXECUTE]
    C -->|Gate| D[VALIDATE]
    D -->|Gate| E[SHIP]

    C --> F[Wave 1]
    C --> G[Wave 2]
    C --> H[Wave 3]
    F --> G
    G --> H
```

## Usage

```python
from gsd_framework.core import GSDExecutor, GSDPhase

gsd = GSDExecutor("User Auth")
gsd.set_scope("No auth", ["Login works", "Session persists"])
gsd.evaluate_gate(GSDPhase.SCOPE, evidence=("Scope defined",))
gsd.advance_phase()

gsd.add_task("T1", "Build login", wave=1)
gsd.add_task("T2", "Add sessions", wave=2, dependencies=("T1",))

print(gsd.format_dashboard())
```

## Phases

1. **SCOPE** -- Define problem, success criteria, out-of-scope
2. **PLAN** -- Decompose tasks, map dependencies, assign waves
3. **EXECUTE** -- Run tasks wave by wave with parallel execution
4. **VALIDATE** -- Functional validation with evidence capture
5. **SHIP** -- Deploy, document, verify

## Part of Agentic Development Series

Post 59 of "Agentic Development: 21 Lessons from 8,481 AI Coding Sessions" by Nick Krzemienski.
