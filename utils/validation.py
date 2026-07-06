import re
from collections import Counter
from typing import Any, Dict, List, Optional, Set, Tuple


def _get_attr_or_key(item: Any, field: str, default: Any = None) -> Any:
    if hasattr(item, field):
        return getattr(item, field)
    if isinstance(item, dict):
        return item.get(field, default)
    return default


def _normalize_ref(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def _matches_task_ref(task_ref: str, known_tasks: List[Any]) -> Optional[str]:
    normalized_ref = _normalize_ref(task_ref)
    if not normalized_ref:
        return None

    for task in known_tasks:
        task_id = str(_get_attr_or_key(task, "task_id", "") or "")
        task_name = str(_get_attr_or_key(task, "task_name", "") or "")
        normalized_id = _normalize_ref(task_id)
        normalized_name = _normalize_ref(task_name)

        if normalized_id and re.search(rf"\b{re.escape(normalized_id)}\b", normalized_ref):
            return task_id
        if normalized_name and (
            normalized_ref == normalized_name
            or normalized_name in normalized_ref
            or normalized_ref in normalized_name
        ):
            return task_id

    return None


def find_duplicate_values(values: List[Any]) -> Set[str]:
    cleaned = [str(value) for value in values if value]
    counts = Counter(cleaned)
    return {value for value, count in counts.items() if count > 1}


def validate_project_requirements_structure(requirements: Any) -> Set[str]:
    errors = set()
    required_text_fields = (
        "project_name",
        "project_category",
        "project_type",
        "business_objective",
        "deployment_type",
        "architecture_style",
    )
    required_list_fields = (
        "target_users",
        "core_modules",
        "core_features",
        "project_constraints",
    )

    for field in required_text_fields:
        if not _get_attr_or_key(requirements, field):
            errors.add(f"missing {field}")

    for field in required_list_fields:
        if not (_get_attr_or_key(requirements, field, []) or []):
            errors.add(f"missing {field}")

    return errors


def validate_task_skeleton_ids(tasks: List[Any]) -> Tuple[Set[str], Set[str]]:
    task_ids = [
        _get_attr_or_key(task, "task_id")
        for task in tasks
    ]
    missing = {
        f"item {index + 1}"
        for index, task_id in enumerate(task_ids)
        if not task_id
    }
    duplicates = find_duplicate_values(task_ids)
    return missing, duplicates


def validate_project_plan_structure(project_plan: Any) -> Set[str]:
    errors = set()
    project_name = _get_attr_or_key(project_plan, "project_name")
    project_type = _get_attr_or_key(project_plan, "project_type")
    phases = _get_attr_or_key(project_plan, "phases", []) or []

    if not project_name:
        errors.add("missing project_name")
    if not project_type:
        errors.add("missing project_type")
    if not phases:
        errors.add("project plan has no phases")
        return errors

    phase_names = []
    for index, phase in enumerate(phases, start=1):
        phase_name = _get_attr_or_key(phase, "phase_name")
        objectives = _get_attr_or_key(phase, "objectives", []) or []
        if not phase_name:
            errors.add(f"phase {index} missing phase_name")
        else:
            phase_names.append(str(phase_name))
        if not objectives:
            display_name = phase_name or f"phase {index}"
            errors.add(f"{display_name} has no objectives")

    duplicates = find_duplicate_values(phase_names)
    if duplicates:
        errors.add(f"duplicate phase names: {', '.join(sorted(duplicates))}")

    return errors


def validate_enriched_task_ids(
    expected_ids: Set[str],
    returned_tasks: List[Any],
) -> Tuple[Set[str], Set[str]]:
    returned_ids = {
        t.task_id if hasattr(t, "task_id") else t.get("task_id")
        for t in returned_tasks
    }
    missing = expected_ids - returned_ids
    extra = returned_ids - expected_ids
    return missing, extra


def validate_enriched_ticket_ids(
    expected_ids: Set[str],
    returned_tickets: List[Any],
) -> Tuple[Set[str], Set[str]]:
    returned_ids = {
        t.ticket_id if hasattr(t, "ticket_id") else t.get("ticket_id")
        for t in returned_tickets
    }
    missing = expected_ids - returned_ids
    extra = returned_ids - expected_ids
    return missing, extra


def validate_theme_task_ids(
    expected_ids: Set[str],
    themes: List[Any],
) -> Tuple[Set[str], Set[str]]:
    returned_ids = set()
    for theme in themes:
        task_ids = (
            theme.task_ids
            if hasattr(theme, "task_ids")
            else theme.get("task_ids", [])
        )
        returned_ids.update(task_ids)

    missing = expected_ids - returned_ids
    extra = returned_ids - expected_ids
    return missing, extra


def validate_sprint_plan_tasks(
    known_tasks: List[Any],
    sprints: List[Any],
) -> Tuple[Set[str], Set[str], Set[str]]:
    expected_ids = {
        str(_get_attr_or_key(task, "task_id", "") or "")
        for task in known_tasks
        if _get_attr_or_key(task, "task_id")
    }
    included_ids = set()
    all_included_ids = []
    unknown_refs = set()
    duplicated_ids = set()

    for sprint in sprints:
        sprint_name = str(_get_attr_or_key(sprint, "sprint_name", "") or "Unnamed sprint")
        task_refs = _get_attr_or_key(sprint, "tasks", []) or []
        sprint_ids = []

        for task_ref in task_refs:
            matched_id = _matches_task_ref(task_ref, known_tasks)
            if not matched_id:
                unknown_refs.add(f"{sprint_name}: {task_ref}")
                continue
            sprint_ids.append(matched_id)
            all_included_ids.append(matched_id)
            included_ids.add(matched_id)

        duplicated_ids.update(find_duplicate_values(sprint_ids))

    duplicated_ids.update(find_duplicate_values(all_included_ids))
    missing_ids = expected_ids - included_ids
    return missing_ids, unknown_refs, duplicated_ids


def validate_ticket_skeleton(
    tickets: List[Any],
    *,
    selected_epic: str,
    selected_sprint: str,
    result_epic: str,
    result_sprint: str,
    sprint_task_refs: List[str],
    known_tasks: List[Any],
    max_tickets: int,
) -> Tuple[Set[str], Set[str]]:
    errors = set()
    warnings = set()

    if result_epic and selected_epic and result_epic.lower() != selected_epic.lower():
        errors.add(f"epic mismatch: expected '{selected_epic}', got '{result_epic}'")
    if result_sprint and selected_sprint and result_sprint.lower() != selected_sprint.lower():
        errors.add(f"sprint mismatch: expected '{selected_sprint}', got '{result_sprint}'")

    ticket_ids = [
        _get_attr_or_key(ticket, "ticket_id")
        for ticket in tickets
    ]
    missing_ticket_ids = {
        f"ticket item {index + 1}"
        for index, ticket_id in enumerate(ticket_ids)
        if not ticket_id
    }
    duplicate_ticket_ids = find_duplicate_values(ticket_ids)
    if missing_ticket_ids:
        errors.add(f"missing ticket IDs: {', '.join(sorted(missing_ticket_ids))}")
    if duplicate_ticket_ids:
        errors.add(f"duplicate ticket IDs: {', '.join(sorted(duplicate_ticket_ids))}")
    if len(tickets) > max_tickets:
        errors.add(f"too many tickets: expected at most {max_tickets}, got {len(tickets)}")

    sprint_known_tasks = []
    for task_ref in sprint_task_refs:
        matched_id = _matches_task_ref(task_ref, known_tasks)
        if matched_id:
            task = next(
                (
                    item for item in known_tasks
                    if str(_get_attr_or_key(item, "task_id", "") or "") == matched_id
                ),
                None,
            )
            if task:
                sprint_known_tasks.append(task)

    if not sprint_known_tasks:
        warnings.add("could not resolve sprint task references against enriched tasks")
        sprint_known_tasks = known_tasks

    for ticket in tickets:
        related_task = _get_attr_or_key(ticket, "related_task")
        if not related_task:
            errors.add(f"{_get_attr_or_key(ticket, 'ticket_id', 'unknown ticket')}: missing related_task")
            continue
        if not _matches_task_ref(related_task, sprint_known_tasks):
            errors.add(
                f"{_get_attr_or_key(ticket, 'ticket_id', 'unknown ticket')}: "
                f"related_task not in selected sprint: {related_task}"
            )

    return errors, warnings


def format_validation_warning(
    label: str,
    missing: Set[str],
    extra: Set[str],
) -> str:
    parts = []
    if missing:
        parts.append(f"missing {label} IDs: {', '.join(sorted(missing))}")
    if extra:
        parts.append(f"unexpected {label} IDs: {', '.join(sorted(extra))}")
    return "; ".join(parts)


def format_blocking_validation_error(
    label: str,
    missing: Set[str],
    extra: Set[str],
) -> str:
    detail = format_validation_warning(label, missing, extra)
    return (
        f"Validation failed: {detail}.\n\n"
        "The generated output was rejected and nothing was saved for this "
        "batch. The original skeleton items are still pending, so retrying "
        "will use the same source artifacts."
    )


def requirements_present(requirements: Optional[Dict[str, Any]]) -> bool:
    return bool(requirements and requirements.get("project_name"))
