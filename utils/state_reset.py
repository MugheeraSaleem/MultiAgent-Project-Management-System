"""Reset downstream planning artifacts after requirement changes."""


def reset_downstream_planning_state(state: dict) -> None:
    """Clear plan/tasks/sprints/tickets when requirements are being re-extracted."""
    state["project_plan"] = None
    state["generated_epics"] = []
    state["generated_epics_source"] = None
    state["generated_tasks"] = {}
    state["generated_sprints"] = {}
    state["generated_tickets"] = {}
    state["selected_epic"] = None
    state["selected_sprint"] = None
    state["selected_task_theme"] = None
    state["task_enrichment_strategy"] = None
    state["task_enrichment_batch_index"] = 0
    state["ticket_enrichment_batch_index"] = 0
    state["awaiting_user_confirmation"] = None
    state["pending_step"] = None
    state["pending_change_request"] = None
    state["pending_change_reason"] = None
