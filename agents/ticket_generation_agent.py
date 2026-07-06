from llm.provider import bulk_structured_llm

from schemas.ticket_generation_schema import (
    TicketSkeletonOutput,
    TicketEnrichmentOutput,
)

from langchain_core.messages import (
    SystemMessage,
    HumanMessage,
)

from prompts.ticket_generation_prompt import (
    TICKET_GENERATION_SYSTEM_PROMPT,
)
from prompts.workflow_ctas import (
    cta_after_ticket_skeleton,
    cta_sprints_generated,
    cta_sprints_blocked_not_enriched,
    cta_ticket_batch_continue,
    cta_tickets_complete_for_sprint,
)
from utils.artifact_retry import invoke_validated_structured
from utils.validation import (
    format_blocking_validation_error,
    format_validation_warning,
    validate_enriched_ticket_ids,
    validate_ticket_skeleton,
)

from utils.chunk_config import TICKET_ENRICHMENT_BATCH_SIZE
from utils.message_helpers import append_assistant_message, ensure_user_message
from utils.task_helpers import epic_enrichment_complete, get_epic_task_data
from utils.ticket_helpers import (
    format_enriched_ticket,
    format_ticket_skeleton_list,
    get_sprint_ticket_data,
    merge_enriched_tickets,
    pending_ticket_skeleton,
    sprint_has_ticket_skeleton,
    sprint_ticket_enrichment_complete,
)
from llm.structured_invoke import LLMGenerationFailedError


# Haiku: ticket skeleton + batch enrichment (high token volume)
structured_ticket_skeleton_llm = bulk_structured_llm.with_structured_output(
    TicketSkeletonOutput
)
structured_ticket_enrichment_llm = bulk_structured_llm.with_structured_output(
    TicketEnrichmentOutput
)


def _get_sprint_context(state):
    selected_epic = state.get("selected_epic", "")
    selected_sprint = state.get("selected_sprint", "")
    generated_sprints = state.get("generated_sprints", {})
    generated_tasks = state.get("generated_tasks", {})

    sprint_data = {}
    if selected_epic and selected_sprint and generated_sprints:
        epic_sprints = generated_sprints.get(selected_epic, {})
        sprints_list = epic_sprints.get("sprints", [])
        for sprint in sprints_list:
            if sprint.get("sprint_name", "").lower() == selected_sprint.lower():
                sprint_data = sprint
                break

    epic_tasks = generated_tasks.get(selected_epic, {})
    return selected_epic, selected_sprint, sprint_data, epic_tasks


def ticket_generation_agent(state):

    print("\n[DEBUG] ENTERED TICKET GENERATION AGENT")

    user_input = state.get("user_input", "")
    project_type = state.get("project_type", "")
    requirements = state.get("requirements", {})
    project_plan = state.get("project_plan", {})
    messages = state.get("messages", [])
    recent_messages = messages[-6:]
    generation_mode = state.get("generation_mode", "mvp")

    generated_tasks = state.get("generated_tasks", {})
    selected_epic, selected_sprint, sprint_data, epic_tasks = _get_sprint_context(state)

    if not selected_sprint:
        state["response"] = "Select a sprint before generating tickets."
        ensure_user_message(state, user_input)
        append_assistant_message(state, state["response"])
        return state

    if not sprint_data:
        state["workflow_stage"] = "sprints_generated"
        state["response"] = (
            f"Sprint '{selected_sprint}' was not found for epic "
            f"'{selected_epic}'. Pick one of the generated sprint names."
        )
        ensure_user_message(state, user_input)
        append_assistant_message(state, state["response"])
        return state

    epic_data = get_epic_task_data(generated_tasks, selected_epic)
    if not epic_enrichment_complete(epic_data):
        state["response"] = cta_sprints_blocked_not_enriched(selected_epic)
        ensure_user_message(state, user_input)
        append_assistant_message(state, state["response"])
        return state

    if state.get("generated_tickets") is None:
        state["generated_tickets"] = {}

    ticket_data = get_sprint_ticket_data(
        state["generated_tickets"],
        selected_sprint,
    )

    if selected_sprint not in state["generated_tickets"]:
        state["generated_tickets"][selected_sprint] = {
            "epic_name": selected_epic,
            "sprint_name": selected_sprint,
            "skeleton": [],
            "tickets": [],
            "enrichment_complete": False,
        }
        ticket_data = state["generated_tickets"][selected_sprint]

    # ==========================================
    # CALL 1: TICKET SKELETON (Haiku)
    # ==========================================
    if not sprint_has_ticket_skeleton(ticket_data):

        print(
            f"\n[DEBUG] CALL-1: TICKET SKELETON for sprint "
            f"'{selected_sprint}' (Haiku / bulk)"
        )

        messages_for_llm = [
            SystemMessage(
                content=[
                    {
                        "type": "text",
                        "text": TICKET_GENERATION_SYSTEM_PROMPT,
                        "cache_control": {"type": "ephemeral"},
                    }
                ]
            ),
            HumanMessage(
                content=f"""
Recent Messages:
{recent_messages}

Project Requirements:
{requirements}

Project Plan:
{project_plan}

Enriched Tasks for Epic:
{epic_tasks}

Sprint Details (generate tickets ONLY for this sprint):
{sprint_data}

Selected Epic: {selected_epic}
Selected Sprint: {selected_sprint}

Generation Mode: {generation_mode}
Project Type: {project_type}

IMPORTANT: TICKET SKELETON MODE (Call 1).
Generate ONLY ticket_id, title, ticket_type, priority, related_task.
NO long descriptions or acceptance criteria yet.
Create 1-3 tickets per sprint task where appropriate.
Cap total skeleton tickets at 20 for this sprint.
"""
            ),
        ]

        result, validation_errors, validation_warnings = invoke_validated_structured(
            structured_ticket_skeleton_llm,
            messages_for_llm,
            label="ticket_skeleton",
            validate_result=lambda candidate: validate_ticket_skeleton(
                candidate.tickets,
                selected_epic=selected_epic,
                selected_sprint=selected_sprint,
                result_epic=candidate.epic_name,
                result_sprint=candidate.sprint_name,
                sprint_task_refs=sprint_data.get("tasks", []),
                known_tasks=epic_data.get("tasks", []),
                max_tickets=20,
            ),
            retry_context=f"""
Regenerate the ticket skeleton for sprint '{selected_sprint}' only.
Every ticket related_task must resolve to a task in this selected sprint.
Do not create tickets for other sprints or epics.
""",
        )
        validation_errors, validation_warnings = validate_ticket_skeleton(
            result.tickets,
            selected_epic=selected_epic,
            selected_sprint=selected_sprint,
            result_epic=result.epic_name,
            result_sprint=result.sprint_name,
            sprint_task_refs=sprint_data.get("tasks", []),
            known_tasks=epic_data.get("tasks", []),
            max_tickets=20,
        )
        if validation_warnings:
            print(
                "[WARN] Ticket skeleton validation warnings: "
                + "; ".join(sorted(validation_warnings))
            )
        if validation_errors:
            print(
                "[ERROR] Ticket skeleton validation blocked save: "
                + "; ".join(sorted(validation_errors))
            )
            state["workflow_stage"] = "sprints_generated"
            state["response"] = f"""
Ticket Skeleton Rejected for SPRINT: {selected_sprint}

The ticket skeleton was not saved.

Validation failed: {'; '.join(sorted(validation_errors))}.

The selected sprint and enriched task artifacts are still unchanged, so picking
the same sprint will retry ticket skeleton generation.

{cta_sprints_generated(selected_epic, selected_sprint)}"""
            ensure_user_message(state, user_input)
            append_assistant_message(state, state["response"])
            return state

        ticket_data["project_name"] = result.project_name
        ticket_data["epic_name"] = selected_epic
        ticket_data["sprint_name"] = selected_sprint
        ticket_data["skeleton"] = [t.model_dump() for t in result.tickets]
        ticket_data["tickets"] = []
        ticket_data["enrichment_complete"] = False
        state["ticket_enrichment_batch_index"] = 0
        state["workflow_stage"] = "ticket_skeleton_ready"

        skeleton_text = format_ticket_skeleton_list(ticket_data["skeleton"])
        formatted_response = f"""
Ticket Skeleton Generated (Call 1) for SPRINT: {selected_sprint}

Epic: {selected_epic}
Project: {result.project_name}

Skeleton tickets ({len(result.tickets)}):
{skeleton_text}

{cta_after_ticket_skeleton()}"""

        state["response"] = formatted_response
        ensure_user_message(state, user_input)
        append_assistant_message(state, formatted_response)
        print("\n[DEBUG] EXITING TICKET GENERATION AGENT (SKELETON)")
        return state

    # ==========================================
    # BATCH ENRICHMENT (Sonnet)
    # ==========================================
    pending = pending_ticket_skeleton(ticket_data)
    batch_index = state.get("ticket_enrichment_batch_index", 0)

    if not pending:
        ticket_data["enrichment_complete"] = True
        state["workflow_stage"] = "tickets_generated"
        state["response"] = (
            f"All tickets for sprint '{selected_sprint}' are already enriched."
        )
        append_assistant_message(state, state["response"])
        return state

    batch_size = min(TICKET_ENRICHMENT_BATCH_SIZE, len(pending))
    result = None
    batch = []
    missing = set()
    extra = set()

    while batch_size >= 1:
        batch = pending[:batch_size]
        expected_ids = {item["ticket_id"] for item in batch}
        print(
            f"\n[DEBUG] TICKET BATCH ENRICHMENT #{batch_index + 1} "
            f"({len(batch)} tickets, Haiku / bulk)"
        )

        messages_for_llm = [
            SystemMessage(
                content=[
                    {
                        "type": "text",
                        "text": TICKET_GENERATION_SYSTEM_PROMPT,
                        "cache_control": {"type": "ephemeral"},
                    }
                ]
            ),
            HumanMessage(
                content=f"""
Project Requirements:
{requirements}

Enriched Tasks for Epic:
{epic_tasks}

Sprint Details:
{sprint_data}

IMPORTANT: TICKET BATCH ENRICHMENT.
Enrich ONLY these skeleton tickets with full implementation detail:
{batch}

Return complete tickets (description, effort, team, acceptance criteria,
technical requirements, testing requirements, definition of done, dependencies).
Keep each description to 2-4 sentences, acceptance criteria and technical
requirements to 3-5 bullets each, testing requirements to 2-4 bullets, and
definition of done to 3-5 bullets.
Do NOT add new ticket IDs.
"""
            ),
        ]

        try:
            result, validation_errors, _ = invoke_validated_structured(
                structured_ticket_enrichment_llm,
                messages_for_llm,
                label="ticket_batch_enrichment",
                validate_result=lambda candidate: (
                    set().union(
                        *validate_enriched_ticket_ids(expected_ids, candidate.tickets)
                    ),
                    set(),
                ),
                retry_context=f"""
Regenerate this ticket enrichment batch for sprint '{selected_sprint}'.
Return exactly these ticket IDs, no more and no fewer: {sorted(expected_ids)}
""",
            )
        except LLMGenerationFailedError:
            if batch_size == 1:
                raise
            print(
                "[WARN] Ticket enrichment output was malformed/truncated; "
                "retrying with a single-ticket batch."
            )
            batch_size = 1
            continue

        missing, extra = validate_enriched_ticket_ids(expected_ids, result.tickets)
        if not missing and not extra:
            break
        if batch_size == 1:
            break
        print(
            "[WARN] Ticket batch validation still failed after correction; "
            "retrying with a single-ticket batch."
        )
        batch_size = 1

    if result is None:
        state["workflow_stage"] = "ticket_enrichment_in_progress"
        state["response"] = f"""
Ticket Batch Rejected for SPRINT: {selected_sprint}

No valid ticket enrichment response was returned.

{cta_ticket_batch_continue(len(pending_ticket_skeleton(ticket_data)))}"""
        ensure_user_message(state, user_input)
        append_assistant_message(state, state["response"])
        return state
    if missing or extra:
        print(
            f"[ERROR] Ticket batch validation blocked merge: "
            f"{format_validation_warning('ticket', missing, extra)}"
        )
        state["workflow_stage"] = "ticket_enrichment_in_progress"
        state["response"] = f"""
Ticket Batch Rejected for SPRINT: {selected_sprint}

Batch {batch_index + 1} was not saved.

{format_blocking_validation_error("ticket", missing, extra)}

{cta_ticket_batch_continue(len(pending_ticket_skeleton(ticket_data)))}"""
        ensure_user_message(state, user_input)
        append_assistant_message(state, state["response"])
        return state

    merge_enriched_tickets(ticket_data, result.tickets)
    state["ticket_enrichment_batch_index"] = batch_index + 1

    formatted_response = f"""
Ticket Batch Enriched for SPRINT: {selected_sprint}

Batch {batch_index + 1} — {len(result.tickets)} ticket(s):
"""
    for ticket in result.tickets:
        formatted_response += format_enriched_ticket(ticket.model_dump())

    remaining = pending_ticket_skeleton(ticket_data)
    if remaining:
        state["workflow_stage"] = "ticket_enrichment_in_progress"
        formatted_response += cta_ticket_batch_continue(len(remaining))
    else:
        ticket_data["enrichment_complete"] = True
        state["workflow_stage"] = "tickets_generated"
        generated_sprints = state.get("generated_sprints", {})
        epic_sprints = generated_sprints.get(selected_epic, {})
        all_sprints = epic_sprints.get("sprints", [])
        completed = [
            s.get("sprint_name")
            for s in all_sprints
            if get_sprint_ticket_data(
                state["generated_tickets"], s.get("sprint_name", "")
            ).get("enrichment_complete")
        ]
        remaining_sprints = [
            s.get("sprint_name")
            for s in all_sprints
            if s.get("sprint_name") not in completed
        ]
        if remaining_sprints:
            sprints_str = "\n".join([f"- {s}" for s in remaining_sprints])
            formatted_response += cta_tickets_complete_for_sprint(
                selected_sprint,
                sprints_str,
            )
        else:
            formatted_response += cta_tickets_complete_for_sprint(
                selected_sprint,
            )

    state["response"] = formatted_response
    ensure_user_message(state, user_input)
    append_assistant_message(state, formatted_response)
    print("\n[DEBUG] EXITING TICKET GENERATION AGENT (ENRICHMENT)")
    return state
