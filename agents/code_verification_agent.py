from typing import Any


def _items(payload: dict[str, Any] | None, key: str) -> list[Any]:
    if not payload:
        return []
    value = payload.get(key)
    if isinstance(value, list):
        return value
    return []


def verify_code_commit(
    db: object | None = None,
    *,
    organization_id: str | None = None,
    project_id: str | None = None,
    commit_id: str | None = None,
    requested_by_user_id: str | None = None,
) -> dict[str, Any]:
    commit = None
    findings = []

    changed_files = _items(commit.get("changed_files_json") if commit else None, "files") if commit else []
    if not changed_files:
        findings.append(
            {
                "severity": "high",
                "code": "no_changed_files",
                "message": "Commit has no changed file metadata.",
            }
        )

    ticket = commit.get("ticket") if commit else None
    if not ticket:
        findings.append(
            {
                "severity": "medium",
                "code": "missing_ticket",
                "message": "Commit is not linked to a ticket.",
            }
        )
    else:
        message_text = str(commit.get("commit_message", "")).lower()
        if str(ticket.get("ticket_key", "")).lower() not in message_text:
            findings.append(
                {
                    "severity": "medium",
                    "code": "ticket_key_missing_from_message",
                    "message": f"Commit message does not reference {ticket.get('ticket_key')}.",
                }
            )

    checks = commit.get("checks_json") or {} if commit else {}
    failed_checks = [
        name
        for name, value in checks.items()
        if isinstance(value, str) and value.lower() not in {"passed", "success", "ok"}
    ]
    if failed_checks:
        findings.append(
            {
                "severity": "high",
                "code": "checks_failed",
                "message": "Some checks did not pass.",
                "checks": failed_checks,
            }
        )

    high_count = len([item for item in findings if item.get("severity") == "high"])
    medium_count = len([item for item in findings if item.get("severity") == "medium"])
    if high_count:
        status = "failed"
    elif medium_count:
        status = "needs_review"
    else:
        status = "passed"

    summary = (
        "Commit verification passed."
        if status == "passed"
        else f"Commit verification {status}: {len(findings)} finding(s)."
    )

    return {
        "status": status,
        "summary": summary,
        "findings": findings,
        "checks": checks,
    }
