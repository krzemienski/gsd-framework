"""Basic usage of the GSD Framework."""

from gsd_framework.core import GSDExecutor, GSDPhase

# Initialize GSD for a feature
executor = GSDExecutor("Dark Mode", description="Add dark mode toggle to the application")

# Phase 1: SCOPE
executor.set_scope(
    problem="Users want dark mode for reduced eye strain",
    success_criteria=[
        "Toggle switches between light and dark theme",
        "Preference persists across sessions",
        "All components render correctly in both themes",
    ],
    out_of_scope=["System-preference detection", "Custom color themes"],
)
executor.evaluate_gate(GSDPhase.SCOPE, evidence=("Scope defined with 3 criteria",))
executor.advance_phase()
print(f"Phase: {executor.current_phase.value}")

# Phase 2: PLAN
executor.add_task("T1", "Create theme context provider", wave=1)
executor.add_task("T2", "Build toggle component", wave=1)
executor.add_task("T3", "Update color tokens for dark palette", wave=1)
executor.add_task("T4", "Apply theme to all page layouts", wave=2, dependencies=("T1", "T3"))
executor.add_task("T5", "Add localStorage persistence", wave=2, dependencies=("T1",))
executor.add_task("T6", "Validate all components in both themes", wave=3, dependencies=("T4",))
executor.evaluate_gate(GSDPhase.PLAN, evidence=("6 tasks in 3 waves",))
executor.advance_phase()

# Phase 3: EXECUTE (wave by wave)
print("\nExecuting tasks...")
while ready := executor.get_ready_tasks():
    for task in ready:
        executor.start_task(task.task_id)
        executor.complete_task(task.task_id, evidence=(f"{task.title} done",))
        print(f"  [x] {task.task_id}: {task.title}")

executor.evaluate_gate(GSDPhase.EXECUTE)
executor.advance_phase()

# Phase 4: VALIDATE
executor.evaluate_gate(GSDPhase.VALIDATE, evidence=(
    "Toggle works in all browsers",
    "Preference persists after reload",
    "All 47 components render correctly",
))
executor.advance_phase()

# Phase 5: SHIP
executor.evaluate_gate(GSDPhase.SHIP, evidence=("Deployed to production",))

# Final dashboard
print(executor.format_dashboard())
