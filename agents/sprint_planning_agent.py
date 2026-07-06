from llm.provider import planning_structured_llm

from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)

from prompts.sprint_planning_prompt import (
    SPRINT_PLANNING_SYSTEM_PROMPT,
)
from prompts.workflow_ctas import cta_sprints_generated

from schemas.sprint_planning_schema import (
    SprintPlanningOutput
)
from utils.artifact_retry import invoke_validated_structured
from utils.message_helpers import append_assistant_message, ensure_user_message
from utils.task_helpers import epic_enrichment_complete, get_epic_task_data
from utils.validation import (
    format_blocking_validation_error,
    format_validation_warning,
    validate_sprint_plan_tasks,
)
from prompts.workflow_ctas import (
    cta_sprints_blocked_not_enriched,
    cta_tasks_complete_for_epic,
)


structured_sprint_llm = planning_structured_llm.with_structured_output(
    SprintPlanningOutput
)


def sprint_planning_agent(state):

    print("\n[DEBUG] ENTERED SPRINT PLANNING AGENT (Sonnet / planning)")

    user_input = state.get(
        "user_input",
        ""
    )

    generated_tasks = state.get(
        "generated_tasks",
        {}
    )

    selected_epic = state.get(
        "selected_epic",
        ""
    )

    requirements = state.get(
        "requirements",
        {}
    )

    project_plan = state.get(
        "project_plan",
        {}
    )

    messages = state.get(
        "messages",
        []
    )

    recent_messages = messages[-6:]

    generation_mode = state.get(
        "generation_mode",
        "mvp"
    )

    # ==========================================
    # FILTER: ONLY pass the selected epic's tasks
    # ==========================================
    epic_tasks_raw = generated_tasks.get(selected_epic, {})
    if isinstance(epic_tasks_raw, dict) and epic_tasks_raw.get("tasks"):
        epic_tasks = {
            "epic_name": epic_tasks_raw.get("epic_name", selected_epic),
            "delivery_model": epic_tasks_raw.get("delivery_model", ""),
            "tasks": epic_tasks_raw.get("tasks", []),
        }
    else:
        epic_tasks = epic_tasks_raw

    epic_data = get_epic_task_data(generated_tasks, selected_epic)
    if not epic_enrichment_complete(epic_data):
        state["response"] = cta_sprints_blocked_not_enriched(selected_epic)
        ensure_user_message(state, user_input)
        append_assistant_message(state, state["response"])
        return state

    print(f"\n[DEBUG] GENERATING SPRINTS FOR EPIC: {selected_epic}")
    print(f"[DEBUG] TASK DATA AVAILABLE: {bool(epic_tasks)}")

    messages_for_llm = [

        SystemMessage(
            content=[
                {
                    "type": "text",
                    "text": SPRINT_PLANNING_SYSTEM_PROMPT,
                    "cache_control": {
                        "type": "ephemeral"
                    }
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

Selected Epic (sprints for this epic ONLY):
{selected_epic}

Tasks for this Epic:
{epic_tasks}

Current User Request:
{user_input}

Generation Mode:
{generation_mode}

IMPORTANT: You are generating sprints for ONLY the '{selected_epic}' epic.
The tasks above are the ONLY tasks you should organize into sprints.
DO NOT generate sprints for tasks from other epics.
"""
        )
    ]

    ensure_user_message(state, user_input)

    known_tasks = epic_data.get("tasks", [])
    result, validation_errors, _ = invoke_validated_structured(
        structured_sprint_llm,
        messages_for_llm,
        label="sprint_planning",
        validate_result=lambda candidate: (
            set().union(*validate_sprint_plan_tasks(known_tasks, candidate.sprints)),
            set(),
        ),
        retry_context=f"""
Regenerate the sprint plan for epic '{selected_epic}' only.
Every enriched task from this epic must be assigned to exactly one sprint.
Do not reference tasks from other epics and do not duplicate task assignments.
Known task IDs: {[task.get('task_id') for task in known_tasks if isinstance(task, dict)]}
""",
    )
    missing, extra, duplicates = validate_sprint_plan_tasks(
        known_tasks,
        result.sprints,
    )
    if missing or extra or duplicates:
        combined_extra = set(extra) | {
            f"duplicate task assignment: {task_id}"
            for task_id in duplicates
        }
        print(
            f"[ERROR] Sprint validation blocked save: "
            f"{format_validation_warning('task', missing, combined_extra)}"
        )
        state["workflow_stage"] = "tasks_generated"
        state["response"] = f"""
Sprint Plan Rejected for EPIC: {selected_epic}

The sprint plan was not saved.

{format_blocking_validation_error("task", missing, combined_extra)}

{cta_tasks_complete_for_epic(selected_epic)}"""
        append_assistant_message(state, state["response"])
        return state

    # Accumulate sprints in dict under this epic's name
    if "generated_sprints" not in state or state["generated_sprints"] is None:
        state["generated_sprints"] = {}

    state["generated_sprints"][selected_epic] = result.model_dump()

    formatted_response = f"""
Sprint Planning Generated Successfully for EPIC: {selected_epic}

Project:
{result.project_name}

Sprint Model:
{result.sprint_model}

Total Sprints:
{result.total_sprints}

==================================================
SPRINT BREAKDOWN
==================================================
"""

    for sprint in result.sprints:

        formatted_response += f"""

----------------------------------------
Sprint:
{sprint.sprint_name}

Objective:
{sprint.sprint_objective}

Duration:
{sprint.sprint_duration}

Sprint Goals:
"""

        for goal in sprint.sprint_goals:

            formatted_response += (
                f"\n- {goal}"
            )

        formatted_response += (
            "\n\nIncluded Tasks:\n"
        )

        for task in sprint.tasks:

            formatted_response += (
                f"\n- {task}"
            )

        formatted_response += (
            "\n\nDependencies:\n"
        )

        for dep in sprint.dependencies:

            formatted_response += (
                f"\n- {dep}"
            )

        formatted_response += (
            "\n\nDeliverables:\n"
        )

        for deliverable in sprint.deliverables:

            formatted_response += (
                f"\n- {deliverable}"
            )

        formatted_response += (
            "\n\nRisks / Blockers:\n"
        )

        for risk in sprint.risks:

            formatted_response += (
                f"\n- {risk}"
            )

        formatted_response += "\n"

    state["workflow_stage"] = (
        "sprints_generated"
    )

    example_sprint = (
        result.sprints[0].sprint_name if result.sprints else "Sprint 1"
    )
    formatted_response += cta_sprints_generated(selected_epic, example_sprint)

    state["response"] = (
        formatted_response
    )

    append_assistant_message(state, formatted_response)

    print("\n[DEBUG] EXITING SPRINT PLANNING AGENT")

    return state
