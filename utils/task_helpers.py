import re
from typing import Any, Dict, List, Optional


def plan_phases_to_epics(project_plan: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Convert project plan phases into the canonical epic list."""
    phases = project_plan.get("phases", []) if project_plan else []
    epics = []

    for index, phase in enumerate(phases, start=1):
        phase_name = phase.get("phase_name", f"Phase {index}")
        objectives = phase.get("objectives", [])
        if isinstance(objectives, list):
            objective_lines = [str(item) for item in objectives if item]
        elif objectives:
            objective_lines = [str(objectives)]
        else:
            objective_lines = []

        epic_description = "\n".join(objective_lines)
        business_goal = (
            f"Complete the objectives defined for {phase_name} while keeping "
            "downstream tasks, sprints, and tickets aligned to the project plan."
        )

        epics.append({
            "epic_name": phase_name,
            "epic_description": epic_description,
            "business_goal": business_goal,
            "phase_number": index,
            "source": "project_plan",
        })

    return epics


def ensure_generated_epics_from_plan(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Anchor generated_epics to project_plan.phases when a plan is available."""
    project_plan = state.get("project_plan", {})
    plan_epics = plan_phases_to_epics(project_plan)
    if not plan_epics:
        return state.get("generated_epics", []) or []

    if state.get("generated_epics_source") != "project_plan":
        state["generated_epics"] = plan_epics
        state["generated_epics_source"] = "project_plan"
        state["generated_epics_virtual"] = True

    return state.get("generated_epics", []) or []


def get_epic_task_data(
    generated_tasks: Dict[str, Any],
    epic_name: str,
) -> Dict[str, Any]:
    return generated_tasks.get(epic_name, {}) if generated_tasks else {}


def epic_has_skeleton(epic_data: Dict[str, Any]) -> bool:
    return bool(epic_data.get("skeleton"))


def epic_enrichment_complete(epic_data: Dict[str, Any]) -> bool:
    if epic_data.get("enrichment_complete"):
        return True
    skeleton = epic_data.get("skeleton", [])
    enriched = epic_data.get("tasks", [])
    if not skeleton:
        return False
    enriched_ids = {t.get("task_id") for t in enriched}
    return all(s.get("task_id") in enriched_ids for s in skeleton)


def pending_skeleton_tasks(epic_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    skeleton = epic_data.get("skeleton", [])
    enriched_ids = {t.get("task_id") for t in epic_data.get("tasks", [])}
    return [s for s in skeleton if s.get("task_id") not in enriched_ids]


def merge_enriched_tasks(
    epic_data: Dict[str, Any],
    new_tasks: List[Any],
) -> Dict[str, Any]:
    existing = {t.get("task_id"): t for t in epic_data.get("tasks", [])}
    for task in new_tasks:
        payload = task.model_dump() if hasattr(task, "model_dump") else task
        existing[payload["task_id"]] = payload
    epic_data["tasks"] = list(existing.values())
    if epic_enrichment_complete(epic_data):
        epic_data["enrichment_complete"] = True
    return epic_data


def format_task_skeleton_list(skeleton: List[Dict[str, Any]]) -> str:
    lines = []
    for item in skeleton:
        lines.append(
            f"- {item.get('task_id')}: {item.get('task_name')} "
            f"[{item.get('priority')}]"
        )
    return "\n".join(lines)


def format_enriched_task(task: Dict[str, Any]) -> str:
    text = f"""
----------------------------------------
Task ID:
{task.get('task_id')}

Task:
{task.get('task_name')}

Description:
{task.get('task_description')}

Priority:
{task.get('priority')}

Complexity:
{task.get('estimated_complexity')}

Dependencies:
"""
    for dep in task.get("dependencies", []):
        text += f"\n- {dep}"

    text += "\n\nRecommended Teams:\n"
    for team in task.get("recommended_team", []):
        text += f"\n- {team}"

    text += "\n\nDeliverables:\n"
    for deliverable in task.get("deliverables", []):
        text += f"\n- {deliverable}"

    text += "\n\nSuccess Criteria:\n"
    for criteria in task.get("success_criteria", []):
        text += f"\n- {criteria}"

    return text + "\n"


def resolve_task_theme(
    user_input: str,
    themes: List[Dict[str, Any]],
) -> Optional[str]:
    if not themes:
        return None

    lower = user_input.lower().strip()

    for theme in themes:
        name = theme.get("theme_name", "")
        if name and name.lower() in lower:
            return name

    match = re.search(r"theme\s*(\d+)", lower)
    if match:
        index = int(match.group(1)) - 1
        if 0 <= index < len(themes):
            return themes[index].get("theme_name")

    return None
