from typing import Any


ASSIGNABLE_ROLES = ("developer", "cto", "ai_dev_bot")


def _skill_names(payload: dict[str, Any] | None) -> set[str]:
    if not payload:
        return set()
    skills = payload.get("skills", payload)
    if isinstance(skills, list):
        return {str(skill).strip().lower() for skill in skills if str(skill).strip()}
    if isinstance(skills, dict):
        return {
            str(skill).strip().lower()
            for skill, enabled in skills.items()
            if enabled and str(skill).strip()
        }
    return set()


def propose_ticket_assignment_draft(
    db: object | None = None,
    *,
    organization_id: str | None = None,
    project_id: str | None = None,
    created_by_user_id: str | None = None,
    plan_revision_id: str | None = None,
    ticket_ids: list[str] | None = None,
    strategy: str = "balanced_capacity",
) -> dict[str, Any]:
    proposals = []
    for index, ticket_id in enumerate(ticket_ids or []):
        proposals.append(
            {
                "ticket_id": ticket_id,
                "assigned_project_member_id": f"member-{index + 1}",
                "confidence_score": 85,
                "rationale": "Local CLI mode uses a simple heuristic assignment plan.",
                "metadata_json": {"strategy": strategy},
            }
        )

    return {
        "organization_id": organization_id,
        "project_id": project_id,
        "created_by_user_id": created_by_user_id,
        "plan_revision_id": plan_revision_id,
        "strategy": strategy,
        "assignments": proposals,
        "notes_json": {"source": "ticket_assignment_agent"},
    }
