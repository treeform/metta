"""Goal base class and evaluation logic for Slanky policy."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from mettagrid.simulator import Action

if TYPE_CHECKING:
    from .context import SlankyContext


class Goal:
    """Base class for all goals in the goal tree.

    Subclasses implement:
    - is_satisfied(ctx) -> bool: whether this goal is already met
    - preconditions() -> list[Goal]: sub-goals that must be satisfied first
    - execute(ctx) -> Action | None: produce an action, or None to skip/defer
    """

    name: str = "Goal"

    def is_satisfied(self, ctx: SlankyContext) -> bool:
        """Check if this goal is already satisfied."""
        return False

    def preconditions(self) -> list[Goal]:
        """Return sub-goals that must be satisfied before this goal can execute."""
        return []

    def execute(self, ctx: SlankyContext) -> Optional[Action]:
        """Produce an action to work toward this goal, or None to skip."""
        return Action(name="noop")


def evaluate_goals(
    goals: list[Goal], ctx: SlankyContext, audit: bool = False
) -> Action:
    """Evaluate a priority-ordered goal list and return an action.

    Walks the list top-down. The first unsatisfied goal becomes active.
    Recursively checks preconditions to find the deepest unsatisfied leaf.
    That leaf's execute() produces the action.

    If execute() returns None, the goal is skipped and evaluation continues
    with the next goal (allows goals to voluntarily defer).

    Args:
        goals: Priority-ordered list of goals to evaluate
        ctx: Context containing state, map, blackboard, etc.
        audit: If True, print detailed audit trace of goal evaluation
    """
    # Audit mode: print all goals being evaluated
    if audit:
        goal_names = [g.name for g in goals]
        print(
            f"[AUDIT] evaluate_goals: agent={ctx.agent_id} step={ctx.step} goals={goal_names}"
        )

    for idx, goal in enumerate(goals):
        satisfied = goal.is_satisfied(ctx)
        if audit:
            print(f"[AUDIT]   [{idx}] {goal.name}: is_satisfied={satisfied}")

        if satisfied:
            if ctx.trace:
                ctx.trace.skip(goal.name, _satisfaction_detail(goal, ctx))
            continue

        # Found unsatisfied goal — recurse into preconditions
        if audit:
            print(
                f"[AUDIT]   [{idx}] {goal.name}: UNSATISFIED - checking preconditions"
            )
        leaf = _deepest_unsatisfied(goal, ctx, audit=audit)
        action = leaf.execute(ctx)

        # None means "skip me for now" — continue to next goal
        if action is None:
            if audit:
                print(
                    f"[AUDIT]   [{idx}] {goal.name}: leaf={leaf.name} returned None (deferred)"
                )
            if ctx.trace:
                ctx.trace.skip(leaf.name, "deferred")
            continue

        chain = _build_chain(goal, leaf)
        ctx.blackboard["_active_goal"] = chain
        if ctx.trace:
            ctx.trace.active_goal_chain = chain
            ctx.trace.action_name = action.name

        if audit:
            print(
                f"[AUDIT]   [{idx}] {goal.name}: CAUGHT action={action.name} chain={chain}"
            )

        return action

    if audit:
        print(f"[AUDIT]   No goal produced action -> noop")

    return Action(name="noop")


def _deepest_unsatisfied(
    goal: Goal, ctx: SlankyContext, audit: bool = False, depth: int = 0
) -> Goal:
    """Find the deepest unsatisfied precondition in the goal tree."""
    preconditions = goal.preconditions()
    if audit and preconditions:
        indent = "    " * (depth + 1)
        prec_names = [p.name for p in preconditions]
        print(f"[AUDIT]{indent}{goal.name} has preconditions: {prec_names}")

    for pre in preconditions:
        satisfied = pre.is_satisfied(ctx)
        if audit:
            indent = "    " * (depth + 1)
            print(f"[AUDIT]{indent}precondition {pre.name}: is_satisfied={satisfied}")
        if not satisfied:
            if ctx.trace:
                ctx.trace.activate(pre.name)
            return _deepest_unsatisfied(pre, ctx, audit=audit, depth=depth + 1)
    return goal


def _build_chain(root: Goal, leaf: Goal) -> str:
    """Build a display chain like 'MineCarbon>BeNearExtractor'."""
    if root is leaf:
        return root.name
    # Walk preconditions to find the path
    chain = [root.name]
    _find_path(root, leaf, chain)
    return ">".join(chain)


def _find_path(current: Goal, target: Goal, chain: list[str]) -> bool:
    """DFS to find path from current to target goal."""
    for pre in current.preconditions():
        if pre is target:
            chain.append(pre.name)
            return True
        chain.append(pre.name)
        if _find_path(pre, target, chain):
            return True
        chain.pop()
    return False


def _satisfaction_detail(goal: Goal, ctx: SlankyContext) -> str:
    """Generate a short detail string for why a goal is satisfied."""
    return "ok"
