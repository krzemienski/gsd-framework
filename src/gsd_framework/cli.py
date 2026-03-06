"""CLI for GSD Framework."""

from __future__ import annotations

import argparse
import json

from .core import GSDExecutor, GSDPhase


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="gsd",
        description="Five-phase Get Stuff Done execution framework",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # init
    ip = subparsers.add_parser("init", help="Initialize a new GSD execution")
    ip.add_argument("feature", help="Feature name")
    ip.add_argument("--problem", required=True, help="Problem statement")
    ip.add_argument("--criteria", nargs="+", required=True, help="Success criteria")

    # demo
    dp = subparsers.add_parser("demo", help="Run a demo GSD execution")
    dp.add_argument("--format", choices=["text", "json"], default="text")

    args = parser.parse_args()

    if args.command == "init":
        executor = GSDExecutor(args.feature)
        executor.set_scope(args.problem, args.criteria)
        gate = executor.evaluate_gate(GSDPhase.SCOPE, evidence=("Scope defined via CLI",))
        print(f"GSD initialized: {args.feature}")
        print(f"Scope gate: {gate.status.value}")
        print(executor.format_dashboard())

    elif args.command == "demo":
        executor = GSDExecutor("User Authentication", description="Add login/logout to admin panel")

        # Scope
        executor.set_scope(
            "Admin panel has no authentication",
            ["Login form works", "Session persists", "Logout clears session"],
            ["OAuth providers", "Password reset"],
        )
        executor.evaluate_gate(GSDPhase.SCOPE, evidence=("Scope defined",))
        executor.advance_phase()

        # Plan
        executor.add_task("T1", "Create user model", wave=1)
        executor.add_task("T2", "Build login endpoint", wave=1, dependencies=("T1",))
        executor.add_task("T3", "Build login form", wave=2, dependencies=("T2",))
        executor.add_task("T4", "Add session middleware", wave=2, dependencies=("T2",))
        executor.add_task("T5", "Build logout flow", wave=3, dependencies=("T3", "T4"))
        executor.evaluate_gate(GSDPhase.PLAN, evidence=("5 tasks in 3 waves",))
        executor.advance_phase()

        # Execute
        for tid in ["T1", "T2", "T3", "T4", "T5"]:
            executor.start_task(tid)
            executor.complete_task(tid, evidence=(f"{tid} implemented",))
        executor.evaluate_gate(GSDPhase.EXECUTE)
        executor.advance_phase()

        # Validate
        executor.evaluate_gate(GSDPhase.VALIDATE, evidence=("Login tested", "Session verified", "Logout works"))
        executor.advance_phase()

        # Ship
        executor.evaluate_gate(GSDPhase.SHIP, evidence=("Deployed to staging",))

        if args.format == "json":
            print(json.dumps(executor.get_progress(), indent=2))
        else:
            print(executor.format_dashboard())


if __name__ == "__main__":
    main()
