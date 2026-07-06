from typing import Any


def _commit_type(ticket: dict[str, Any] | None, changed_files: list[str]) -> str:
    if any(path.endswith((".test.py", ".spec.ts", ".test.ts")) for path in changed_files):
        return "test"
    if ticket and ticket.get("ticket_type"):
        normalized = str(ticket["ticket_type"]).lower()
        if "bug" in normalized or "fix" in normalized:
            return "fix"
        if "doc" in normalized:
            return "docs"
    return "feat"


def _scope(ticket: dict[str, Any] | None, changed_files: list[str]) -> str | None:
    if ticket and ticket.get("sprint_key"):
        return str(ticket["sprint_key"]).lower().replace(" ", "-")[:100]
    if not changed_files:
        return None
    first = changed_files[0].replace("\\", "/")
    return first.split("/")[0][:100]


def generate_commit_message_draft(
    db: object | None = None,
    *,
    organization_id: str | None = None,
    project_id: str | None = None,
    created_by_user_id: str | None = None,
    ticket_id: str | None = None,
    changed_files: list[str] | None = None,
    summary: str | None = None,
    metadata_json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ticket = None
    changed_files = changed_files or []
    commit_type = _commit_type(ticket, changed_files)
    scope = _scope(ticket, changed_files)
    ticket_key = ticket.get("ticket_key") if ticket else None

    subject_base = summary or (ticket.get("title") if ticket else "update project code")
    subject = str(subject_base).strip().rstrip(".")[:120]
    header = f"{commit_type}"
    if scope:
        header += f"({scope})"
    header += f": {subject}"

    body_lines = []
    if ticket_key:
        body_lines.append(f"Implements ticket {ticket_key}.")
    if changed_files:
        body_lines.append("Changed files: " + ", ".join(changed_files[:8]))
    body = "\n".join(body_lines) if body_lines else None
    footer = f"Refs: {ticket_key}" if ticket_key else None

    full_message = header
    if body:
        full_message += f"\n\n{body}"
    if footer:
        full_message += f"\n\n{footer}"

    return {
        "commit_type": commit_type,
        "scope": scope,
        "subject": subject,
        "body": body,
        "footer": footer,
        "full_message": full_message,
        "metadata_json": {
            "changed_files": changed_files,
            **(metadata_json or {}),
        },
    }
