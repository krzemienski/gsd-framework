"""GSD Framework — Five-phase Get Stuff Done execution with phase gates and wave execution.

Implements the GSD methodology: Scope -> Plan -> Execute -> Validate -> Ship.
Each phase has mandatory gates that must pass before advancing. The Execute
phase supports wave-based parallel subtask execution with checkpointing.
"""

from __future__ import annotations

import json
import time
import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional


class GSDPhase(Enum):
    SCOPE = "scope"
    PLAN = "plan"
    EXECUTE = "execute"
    VALIDATE = "validate"
    SHIP = "ship"


PHASE_ORDER: tuple[GSDPhase, ...] = (
    GSDPhase.SCOPE, GSDPhase.PLAN, GSDPhase.EXECUTE, GSDPhase.VALIDATE, GSDPhase.SHIP
)


class GateStatus(Enum):
    PENDING = "pending"
    PASSED = "passed"
    FAILED = "failed"
    WAIVED = "waived"


class TaskStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETE = "complete"
    FAILED = "failed"
    BLOCKED = "blocked"


class WaveStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"


@dataclass(frozen=True)
class GateCriterion:
    description: str
    check_fn_name: str = ""
    required: bool = True

    def to_dict(self) -> dict:
        return {"description": self.description, "required": self.required}


@dataclass(frozen=True)
class PhaseGate:
    phase: GSDPhase
    criteria: tuple[GateCriterion, ...]
    status: GateStatus = GateStatus.PENDING
    evidence: tuple[str, ...] = ()
    evaluated_at: str = ""

    @property
    def criteria_count(self) -> int:
        return len(self.criteria)

    def to_dict(self) -> dict:
        return {
            "phase": self.phase.value,
            "status": self.status.value,
            "criteria": [c.to_dict() for c in self.criteria],
            "evidence": list(self.evidence),
        }


@dataclass(frozen=True)
class GSDTask:
    task_id: str
    title: str
    description: str = ""
    status: TaskStatus = TaskStatus.PENDING
    wave: int = 1
    dependencies: tuple[str, ...] = ()
    assigned_agent: str = ""
    evidence: tuple[str, ...] = ()
    started_at: str = ""
    finished_at: str = ""

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "title": self.title,
            "status": self.status.value,
            "wave": self.wave,
            "assigned_agent": self.assigned_agent,
        }


@dataclass(frozen=True)
class Wave:
    number: int
    tasks: tuple[GSDTask, ...] = ()
    status: WaveStatus = WaveStatus.PENDING
    started_at: str = ""
    finished_at: str = ""

    @property
    def total(self) -> int:
        return len(self.tasks)

    @property
    def completed(self) -> int:
        return sum(1 for t in self.tasks if t.status == TaskStatus.COMPLETE)

    @property
    def is_complete(self) -> bool:
        return all(t.status == TaskStatus.COMPLETE for t in self.tasks)

    def to_dict(self) -> dict:
        return {
            "wave": self.number,
            "status": self.status.value,
            "tasks": [t.to_dict() for t in self.tasks],
            "completed": f"{self.completed}/{self.total}",
        }


@dataclass(frozen=True)
class Checkpoint:
    phase: GSDPhase
    wave: Optional[int]
    timestamp: str
    state_snapshot: dict[str, Any]
    description: str = ""

    def to_dict(self) -> dict:
        return {
            "phase": self.phase.value,
            "wave": self.wave,
            "timestamp": self.timestamp,
            "description": self.description,
        }


# ── Default phase gates ────────────────────────────────────────────

DEFAULT_GATES: dict[GSDPhase, tuple[GateCriterion, ...]] = {
    GSDPhase.SCOPE: (
        GateCriterion("Problem statement defined"),
        GateCriterion("Success criteria listed"),
        GateCriterion("Out-of-scope items documented"),
        GateCriterion("Stakeholder sign-off", required=False),
    ),
    GSDPhase.PLAN: (
        GateCriterion("Tasks decomposed with estimates"),
        GateCriterion("Dependencies mapped"),
        GateCriterion("Waves assigned for parallel execution"),
        GateCriterion("Risk assessment completed"),
    ),
    GSDPhase.EXECUTE: (
        GateCriterion("All tasks in all waves complete"),
        GateCriterion("Build succeeds"),
        GateCriterion("No critical errors in logs"),
    ),
    GSDPhase.VALIDATE: (
        GateCriterion("Functional validation evidence captured"),
        GateCriterion("All success criteria verified"),
        GateCriterion("No regressions detected"),
    ),
    GSDPhase.SHIP: (
        GateCriterion("Changelog updated"),
        GateCriterion("Documentation current"),
        GateCriterion("Deployment verified"),
    ),
}


class GSDExecutor:
    """Manages the full GSD execution lifecycle."""

    def __init__(self, feature_name: str, description: str = ""):
        self._feature = feature_name
        self._description = description
        self._current_phase = GSDPhase.SCOPE
        self._gates: dict[GSDPhase, PhaseGate] = {
            phase: PhaseGate(phase=phase, criteria=criteria)
            for phase, criteria in DEFAULT_GATES.items()
        }
        self._tasks: dict[str, GSDTask] = {}
        self._waves: dict[int, Wave] = {}
        self._checkpoints: list[Checkpoint] = []
        self._started_at = datetime.now(timezone.utc).isoformat()
        self._scope_items: dict[str, str] = {}
        self._plan_items: dict[str, Any] = {}

    @property
    def current_phase(self) -> GSDPhase:
        return self._current_phase

    @property
    def feature_name(self) -> str:
        return self._feature

    def set_scope(self, problem: str, success_criteria: list[str], out_of_scope: list[str] = None) -> None:
        """Define the scope for this GSD execution."""
        self._scope_items = {
            "problem": problem,
            "success_criteria": json.dumps(success_criteria),
            "out_of_scope": json.dumps(out_of_scope or []),
        }

    def add_task(self, task_id: str, title: str, wave: int = 1, dependencies: tuple[str, ...] = (), description: str = "") -> GSDTask:
        """Add a task to the execution plan."""
        task = GSDTask(task_id=task_id, title=title, description=description, wave=wave, dependencies=dependencies)
        self._tasks = {**self._tasks, task_id: task}
        self._rebuild_waves()
        return task

    def _rebuild_waves(self) -> None:
        wave_groups: dict[int, list[GSDTask]] = {}
        for task in self._tasks.values():
            wave_groups.setdefault(task.wave, []).append(task)
        self._waves = {
            num: Wave(number=num, tasks=tuple(tasks))
            for num, tasks in sorted(wave_groups.items())
        }

    def start_task(self, task_id: str) -> GSDTask:
        """Mark a task as in-progress."""
        task = self._tasks[task_id]
        updated = GSDTask(
            task_id=task.task_id, title=task.title, description=task.description,
            status=TaskStatus.IN_PROGRESS, wave=task.wave, dependencies=task.dependencies,
            assigned_agent=task.assigned_agent, started_at=datetime.now(timezone.utc).isoformat(),
        )
        self._tasks = {**self._tasks, task_id: updated}
        self._rebuild_waves()
        return updated

    def complete_task(self, task_id: str, evidence: tuple[str, ...] = ()) -> GSDTask:
        """Mark a task as complete with evidence."""
        task = self._tasks[task_id]
        updated = GSDTask(
            task_id=task.task_id, title=task.title, description=task.description,
            status=TaskStatus.COMPLETE, wave=task.wave, dependencies=task.dependencies,
            assigned_agent=task.assigned_agent, evidence=evidence,
            started_at=task.started_at, finished_at=datetime.now(timezone.utc).isoformat(),
        )
        self._tasks = {**self._tasks, task_id: updated}
        self._rebuild_waves()
        return updated

    def fail_task(self, task_id: str, reason: str = "") -> GSDTask:
        """Mark a task as failed."""
        task = self._tasks[task_id]
        updated = GSDTask(
            task_id=task.task_id, title=task.title, description=task.description,
            status=TaskStatus.FAILED, wave=task.wave, dependencies=task.dependencies,
            evidence=(reason,) if reason else (), started_at=task.started_at,
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        self._tasks = {**self._tasks, task_id: updated}
        self._rebuild_waves()
        return updated

    def evaluate_gate(self, phase: Optional[GSDPhase] = None, evidence: tuple[str, ...] = ()) -> PhaseGate:
        """Evaluate a phase gate."""
        phase = phase or self._current_phase
        gate = self._gates[phase]

        if phase == GSDPhase.EXECUTE:
            all_done = all(t.status == TaskStatus.COMPLETE for t in self._tasks.values())
            status = GateStatus.PASSED if all_done and self._tasks else GateStatus.FAILED
        elif phase == GSDPhase.SCOPE:
            has_scope = bool(self._scope_items.get("problem"))
            status = GateStatus.PASSED if has_scope else GateStatus.FAILED
        elif phase == GSDPhase.PLAN:
            has_tasks = bool(self._tasks)
            status = GateStatus.PASSED if has_tasks else GateStatus.FAILED
        else:
            status = GateStatus.PASSED if evidence else GateStatus.FAILED

        updated = PhaseGate(
            phase=phase, criteria=gate.criteria, status=status,
            evidence=evidence, evaluated_at=datetime.now(timezone.utc).isoformat(),
        )
        self._gates = {**self._gates, phase: updated}
        return updated

    def advance_phase(self) -> GSDPhase:
        """Advance to the next phase if the current gate passes."""
        gate = self._gates[self._current_phase]
        if gate.status != GateStatus.PASSED:
            raise RuntimeError(f"Cannot advance: {self._current_phase.value} gate not passed")

        idx = PHASE_ORDER.index(self._current_phase)
        if idx >= len(PHASE_ORDER) - 1:
            raise RuntimeError("Already at final phase (ship)")

        self._save_checkpoint(f"Completed {self._current_phase.value} phase")
        self._current_phase = PHASE_ORDER[idx + 1]
        return self._current_phase

    def _save_checkpoint(self, description: str = "") -> Checkpoint:
        cp = Checkpoint(
            phase=self._current_phase,
            wave=None,
            timestamp=datetime.now(timezone.utc).isoformat(),
            state_snapshot=self.get_progress(),
            description=description,
        )
        self._checkpoints.append(cp)
        return cp

    def get_ready_tasks(self) -> list[GSDTask]:
        """Get tasks ready for execution (dependencies met, in current/next wave)."""
        completed_ids = {t.task_id for t in self._tasks.values() if t.status == TaskStatus.COMPLETE}
        ready = []
        for task in self._tasks.values():
            if task.status != TaskStatus.PENDING:
                continue
            if all(d in completed_ids for d in task.dependencies):
                ready.append(task)
        return sorted(ready, key=lambda t: (t.wave, t.task_id))

    def get_progress(self) -> dict[str, Any]:
        """Return current execution progress."""
        total = len(self._tasks)
        done = sum(1 for t in self._tasks.values() if t.status == TaskStatus.COMPLETE)
        return {
            "feature": self._feature,
            "phase": self._current_phase.value,
            "total_tasks": total,
            "completed_tasks": done,
            "completion_pct": round(done / total * 100, 1) if total else 0.0,
            "waves": {str(n): w.to_dict() for n, w in sorted(self._waves.items())},
            "gates": {p.value: g.to_dict() for p, g in self._gates.items()},
            "checkpoints": len(self._checkpoints),
        }

    def format_dashboard(self) -> str:
        """Generate a human-readable GSD dashboard."""
        lines = []
        lines.append("=" * 60)
        lines.append(f"  GSD — {self._feature}")
        lines.append("=" * 60)
        lines.append("")

        for phase in PHASE_ORDER:
            gate = self._gates[phase]
            if phase == self._current_phase:
                marker = ">>>"
            elif gate.status == GateStatus.PASSED:
                marker = "[x]"
            else:
                marker = "[ ]"
            lines.append(f"  {marker} {phase.value.upper()} — gate: {gate.status.value}")

        lines.append("")
        total = len(self._tasks)
        done = sum(1 for t in self._tasks.values() if t.status == TaskStatus.COMPLETE)
        if total:
            bar_w = 30
            filled = int(bar_w * done / total)
            bar = "\u2588" * filled + "\u2591" * (bar_w - filled)
            lines.append(f"  Tasks: [{bar}] {done}/{total}")
        lines.append("")

        for wave_num, wave in sorted(self._waves.items()):
            lines.append(f"  Wave {wave_num}: {wave.completed}/{wave.total}")
            for task in wave.tasks:
                icon = {"complete": "x", "in_progress": "~", "failed": "!", "pending": " ", "blocked": "b"}[task.status.value]
                lines.append(f"    [{icon}] {task.task_id}: {task.title}")

        lines.append("")
        lines.append("=" * 60)
        return "\n".join(lines)
