VALID_NEXT_STEPS = frozenset({
    "general_chat",
    "workflow_hint",
    "requirement_clarification",
    "requirements_extraction",
    "planner_agent",
    "task_generation_agent",
    "sprint_planning_agent",
    "ticket_generation_agent",
})

NEXT_STEP_ALIASES = {
    "requirements_agent": "requirements_extraction",
    "requirements_extraction_agent": "requirements_extraction",
    "clarification_agent": "requirement_clarification",
    "requirement_clarification_agent": "requirement_clarification",
    "general_chat_agent": "general_chat",
    "project_planner_agent": "planner_agent",
    "planning_agent": "planner_agent",
    "task_agent": "task_generation_agent",
    "sprint_agent": "sprint_planning_agent",
    "ticket_agent": "ticket_generation_agent",
    "modify_existing_project": "requirements_extraction",
    "modification_agent": "requirements_extraction",
}


from typing import Optional


def normalize_next_step(next_step: Optional[str]) -> str:
    if not next_step:
        return "general_chat"
    cleaned = next_step.strip()
    cleaned = NEXT_STEP_ALIASES.get(cleaned, cleaned)
    if cleaned not in VALID_NEXT_STEPS:
        print(f"[WARN] Unknown next_step '{next_step}' — falling back to general_chat")
        return "general_chat"
    return cleaned
