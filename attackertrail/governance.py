"""Enforced role governance for the shared fraud memory.

Honest scope: this is application-level enforcement inside AttackerTrail.
It mirrors the target Meko datapack roles (owner / maintainer /
contributor / viewer) so the sharing boundary is real code, not just a
convention: a contributor agent physically cannot promote a memory into
shared context, and only the human analyst can confirm/dispute a trail
or record learning feedback. It is NOT yet Meko multi-member access
control — today all Meko calls still run under one owner API key, and
the docs say so. When per-member Meko invites/keys exist, this same
role matrix maps 1:1 onto datapack roles.
"""
from __future__ import annotations

# actor -> role. Agents are contributors except the Risk Arbiter, who is
# the maintainer allowed to promote suspected trails/clearances. The
# human analyst is the owner: verdicts, confirm/dispute, learning.
ROLES = {
    "signal-scout": "contributor",
    "identity-analyst": "contributor",
    "transaction-analyst": "contributor",
    "case-historian": "contributor",
    "risk-arbiter": "maintainer",
    "human-analyst": "owner",
    "auditor": "viewer",
    "attackertrail": "maintainer",  # system seeding / conversations
}

# action -> roles allowed to perform it
PERMISSIONS = {
    "write_private": {"contributor", "maintainer", "owner"},
    "write_shared": {"maintainer", "owner"},
    "promote": {"maintainer", "owner"},
    "verdict": {"owner"},
    "feedback": {"owner"},
    "read_shared": {"contributor", "maintainer", "owner", "viewer"},
}


class GovernanceError(PermissionError):
    """Raised when an actor attempts an action its role forbids."""


def role_of(actor: str) -> str:
    return ROLES.get(actor or "", "viewer")


def require(actor: str, action: str) -> str:
    """Return the actor's role, or raise GovernanceError if forbidden."""
    role = role_of(actor)
    if role not in PERMISSIONS.get(action, set()):
        raise GovernanceError(
            f"governance: actor '{actor}' (role {role}) may not "
            f"'{action}'; allowed roles: "
            f"{sorted(PERMISSIONS.get(action, set()))}")
    return role


def governance_matrix() -> list[dict]:
    """Judge-readable role matrix (also printed by judge_check.py)."""
    return [{"actor": a, "role": r,
             "can_promote": r in PERMISSIONS["promote"],
             "can_verdict": r in PERMISSIONS["verdict"]}
            for a, r in ROLES.items()]
