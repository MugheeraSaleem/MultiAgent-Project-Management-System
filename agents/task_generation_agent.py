from llm.provider import bulk_structured_llm

from schemas.task_generation_schema import (
    EpicListOutput,
    TaskSkeletonOutput,
    TaskThemePlanOutput,
    TaskEnrichmentOutput,
)

from langchain_core.messages import (
    SystemMessage,
    HumanMessage,
)

from prompts.task_generation_prompt import (
    TASK_GENERATION_SYSTEM_PROMPT,
)
from prompts.workflow_ctas import (
    cta_after_task_skeleton,
    cta_after_task_themes,
    cta_choose_enrichment_mode,
    cta_pick_epic,
    cta_task_batch_continue,
    cta_task_theme_continue,
    cta_tasks_complete_for_epic,
)

from utils.chunk_config import TASK_ENRICHMENT_BATCH_SIZE
from utils.artifact_retry import invoke_validated_structured
from utils.message_helpers import append_assistant_message, ensure_user_message
from utils.validation import (
    format_blocking_validation_error,
    format_validation_warning,
    validate_enriched_task_ids,
    validate_task_skeleton_ids,
    validate_theme_task_ids,
)
from llm.structured_invoke import invoke_structured
from utils.task_helpers import (
    ensure_generated_epics_from_plan,
    epic_enrichment_complete,
    epic_has_skeleton,
    format_enriched_task,
    format_task_skeleton_list,
    get_epic_task_data,
    merge_enriched_tasks,
    pending_skeleton_tasks,
)
from llm.structured_invoke import LLMGenerationFailedError


# Haiku: fallback epic list, skeleton, themes, batch/theme enrichment (high token volume)
structured_epic_list_llm = bulk_structured_llm.with_structured_output(
    EpicListOutput
)
structured_skeleton_llm = bulk_structured_llm.with_structured_output(
    TaskSkeletonOutput
)
structured_theme_plan_llm = bulk_structured_llm.with_structured_output(
    TaskThemePlanOutput
)
structured_enrichment_llm = bulk_structured_llm.with_structured_output(
    TaskEnrichmentOutput
)


def _build_llm_messages(state, extra_human: str):
    messages = state.get("messages", [])
    recent_messages = messages[-6:]
    requirements = state.get("requirements", {})
    project_type = state.get("project_type", "")
    project_plan = state.get("project_plan", {})
    generation_mode = state.get("generation_mode", "mvp")
    user_input = state.get("user_input", "")

    return [
        SystemMessage(
            content=[
                {
                    "type": "text",
                    "text": TASK_GENERATION_SYSTEM_PROMPT,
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

Project Type:
{project_type}

Project Plan:
{project_plan}

Current User Request:
{user_input}

Generation Mode:
{generation_mode}

{extra_human}
"""
        ),
    ]


def _ensure_epic_bucket(state, selected_epic: str) -> dict:
    if state.get("generated_tasks") is None:
        state["generated_tasks"] = {}
    if selected_epic not in state["generated_tasks"]:
        state["generated_tasks"][selected_epic] = {
            "epic_name": selected_epic,
            "skeleton": [],
            "tasks": [],
            "themes": [],
            "enrichment_complete": False,
        }
    return state["generated_tasks"][selected_epic]


def _build_phase_scope_context(state, selected_epic: str) -> str:
    generated_epics = state.get("generated_epics", []) or []
    selected_index = None

    for index, epic in enumerate(generated_epics):
        if epic.get("epic_name", "").lower() == selected_epic.lower():
            selected_index = index
            break

    if selected_index is None:
        return ""

    selected = generated_epics[selected_index]
    previous_epics = generated_epics[:selected_index]
    future_epics = generated_epics[selected_index + 1:]

    previous_names = [epic.get("epic_name") for epic in previous_epics]
    future_names = [epic.get("epic_name") for epic in future_epics]

    return f"""
Selected Plan Phase:
{selected.get("epic_name")}

Selected Phase Objectives:
{selected.get("epic_description", "")}

Previous Phases:
{previous_names}

Future Phases (out of scope for this task skeleton):
{future_names}
"""


def _run_epic_list_mode(state):
    plan_epics = ensure_generated_epics_from_plan(state)
    if plan_epics:
        print("\n[DEBUG] MODE 1: PHASE PICKER (from project plan phases)")
        ensure_user_message(state, state.get("user_input", ""))

        project_plan = state.get("project_plan", {})
        formatted_response = f"""
Tasks are generated phase by phase.

Project:
{project_plan.get("project_name", "Project")}

Select a phase to generate the task skeleton:
"""

        for index, epic in enumerate(plan_epics, start=1):
            formatted_response += f"- Phase {index}: {epic.get('epic_name')}\n"

        state["workflow_stage"] = "epics_listed"
        formatted_response += cta_pick_epic(
            plan_epics[0].get("epic_name") if plan_epics else "Phase 1"
        )

        state["response"] = formatted_response
        append_assistant_message(state, formatted_response)
        print("\n[DEBUG] EXITING TASK GENERATION AGENT (PLAN EPIC LIST MODE)")
        return state

    print("\n[DEBUG] MODE 1: EPIC LIST (Haiku / bulk)")

    messages_for_llm = _build_llm_messages(
        state,
        """
IMPORTANT: You are in EPIC LIST MODE.
Generate ONLY epic names, descriptions, and business goals.
DO NOT generate tasks inside epics.
""",
    )

    ensure_user_message(state, state.get("user_input", ""))

    result = invoke_structured(
        structured_epic_list_llm,
        messages_for_llm,
        label="epic_list",
    )
    state["generated_epics"] = [e.model_dump() for e in result.epics]
    state["generated_epics_virtual"] = False

    formatted_response = f"""
Epic Overview Generated

Project:
{result.project_name}

Type:
{result.project_type}

Epics:
"""

    for epic in result.epics:
        formatted_response += f"""
==================================================
EPIC: {epic.epic_name}

Business Goal:
{epic.business_goal}

Description:
{epic.epic_description}
"""

    state["workflow_stage"] = "epics_listed"
    formatted_response += cta_pick_epic(
        result.epics[0].epic_name if result.epics else "Phase 1"
    )

    state["response"] = formatted_response
    append_assistant_message(state, formatted_response)
    print("\n[DEBUG] EXITING TASK GENERATION AGENT (EPIC LIST MODE)")
    return state


def _run_task_skeleton_call(state, selected_epic: str, epic_description: str, epic_business_goal: str):
    print(f"\n[DEBUG] CALL-1: TASK SKELETON '{selected_epic}' (Haiku / bulk)")

    phase_scope_context = _build_phase_scope_context(state, selected_epic)

    messages_for_llm = _build_llm_messages(
        state,
        f"""
IMPORTANT: TASK SKELETON MODE (Call 1).
Generate ONLY a numbered task list for epic '{selected_epic}'.
Each task: task_id, task_name, priority.
NO descriptions, deliverables, or success criteria.
Aim for 8-15 tasks for this epic.

The project plan is the source of truth.
Generate tasks ONLY for the selected plan phase/epic.
Do NOT include work that belongs to future phases.
Do NOT reshape, split, rename, or replace the plan phase.
If a future phase is a dependency, reference it conceptually but do not create
tasks for it in this skeleton.

{phase_scope_context}

Epic Description: {epic_description}
Business Goal: {epic_business_goal}
""",
    )

    result, validation_errors, _ = invoke_validated_structured(
        structured_skeleton_llm,
        messages_for_llm,
        label="task_skeleton",
        validate_result=lambda candidate: (
            set().union(*validate_task_skeleton_ids(candidate.tasks)),
            set(),
        ),
        retry_context=f"""
Regenerate the task skeleton for epic '{selected_epic}' only.
Every task must have a unique task_id.
Keep the task list scoped to this selected plan phase and do not include future
phase implementation work.
""",
    )
    missing_ids, duplicate_ids = validate_task_skeleton_ids(result.tasks)
    if missing_ids or duplicate_ids:
        print(
            f"[ERROR] Task skeleton validation blocked save: "
            f"{format_validation_warning('task', missing_ids, duplicate_ids)}"
        )
        state["workflow_stage"] = "epics_listed"
        state["response"] = f"""
Task Skeleton Rejected for EPIC: {selected_epic}

The task skeleton was not saved.

{format_blocking_validation_error("task", missing_ids, duplicate_ids)}

Pick the same epic again to retry task skeleton generation."""
        append_assistant_message(state, state["response"])
        return state

    epic_data = _ensure_epic_bucket(state, selected_epic)
    epic_data["project_name"] = result.project_name
    epic_data["project_type"] = result.project_type
    epic_data["delivery_model"] = result.delivery_model
    epic_data["epic_name"] = selected_epic
    epic_data["skeleton"] = [t.model_dump() for t in result.tasks]
    epic_data["tasks"] = []
    epic_data["themes"] = []
    epic_data["enrichment_complete"] = False

    state["task_enrichment_batch_index"] = 0
    state["task_enrichment_strategy"] = None
    state["selected_task_theme"] = None
    state["workflow_stage"] = "task_skeleton_ready"

    skeleton_text = format_task_skeleton_list(epic_data["skeleton"])
    formatted_response = f"""
Task Skeleton Generated (Call 1) for EPIC: {selected_epic}

Project: {result.project_name}
Delivery Model: {result.delivery_model}

Skeleton tasks ({len(result.tasks)}):
{skeleton_text}

{cta_after_task_skeleton()}"""

    state["response"] = formatted_response
    append_assistant_message(state, formatted_response)
    return state


def _run_theme_plan(state, selected_epic: str, epic_data: dict):
    print(f"\n[DEBUG] THEME PLAN '{selected_epic}' (Haiku / bulk)")

    messages_for_llm = _build_llm_messages(
        state,
        f"""
IMPORTANT: TASK THEME PLAN MODE.
Group the skeleton tasks below into 3-6 logical themes for epic '{selected_epic}'.
Return theme_name, theme_description, and task_ids for each theme.
Every skeleton task_id must appear in exactly one theme.

Skeleton:
{epic_data.get('skeleton')}
""",
    )

    expected_ids = {item["task_id"] for item in epic_data.get("skeleton", [])}
    result, validation_errors, _ = invoke_validated_structured(
        structured_theme_plan_llm,
        messages_for_llm,
        label="task_theme_plan",
        validate_result=lambda candidate: (
            set().union(*validate_theme_task_ids(expected_ids, candidate.themes)),
            set(),
        ),
        retry_context=f"""
Regenerate themes for epic '{selected_epic}'.
Every skeleton task_id must appear exactly once across the returned themes.
Use only these task IDs: {sorted(expected_ids)}
""",
    )
    missing, extra = validate_theme_task_ids(expected_ids, result.themes)
    if missing or extra:
        print(
            f"[ERROR] Theme plan validation blocked save: "
            f"{format_validation_warning('task', missing, extra)}"
        )
        state["workflow_stage"] = "task_skeleton_ready"
        state["response"] = f"""
Task Theme Plan Rejected for EPIC: {selected_epic}

Themes were not saved.

{format_blocking_validation_error("task", missing, extra)}

{cta_choose_enrichment_mode()}"""
        append_assistant_message(state, state["response"])
        return state

    epic_data["themes"] = [t.model_dump() for t in result.themes]
    state["workflow_stage"] = "task_themes_listed"

    theme_lines = []
    for i, theme in enumerate(epic_data["themes"], start=1):
        ids = ", ".join(theme.get("task_ids", []))
        theme_lines.append(
            f"{i}. {theme.get('theme_name')}: {theme.get('theme_description')}\n"
            f"   Tasks: {ids}"
        )

    formatted_response = f"""
Task Themes for EPIC: {selected_epic}

{chr(10).join(theme_lines)}

{cta_after_task_themes(
        epic_data["themes"][0].get("theme_name")
        if epic_data.get("themes")
        else "Infrastructure"
    )}"""

    state["response"] = formatted_response
    append_assistant_message(state, formatted_response)
    return state


def _run_batch_enrichment(state, selected_epic: str, epic_data: dict):
    pending = pending_skeleton_tasks(epic_data)
    batch_index = state.get("task_enrichment_batch_index", 0)
    batch_size = min(TASK_ENRICHMENT_BATCH_SIZE, len(pending))
    result = None
    batch = []
    missing = set()
    extra = set()

    if not pending:
        epic_data["enrichment_complete"] = True
        state["workflow_stage"] = "tasks_generated"
        state["response"] = (
            f"All tasks for '{selected_epic}' are already fully enriched."
        )
        append_assistant_message(state, state["response"])
        return state

    while batch_size >= 1:
        batch = pending[:batch_size]
        print(
            f"\n[DEBUG] BATCH ENRICHMENT batch #{batch_index + 1} "
            f"({len(batch)} tasks, Haiku / bulk)"
        )

        messages_for_llm = _build_llm_messages(
            state,
            f"""
IMPORTANT: TASK BATCH ENRICHMENT MODE.
Enrich ONLY these skeleton tasks for epic '{selected_epic}' with full detail:
{batch}

Return complete tasks (description, complexity, dependencies, teams, deliverables, success criteria).
Do NOT add new task IDs. Do NOT skip any ID in the batch.
""",
        )

        expected_ids = {item["task_id"] for item in batch}
        try:
            result, validation_errors, _ = invoke_validated_structured(
                structured_enrichment_llm,
                messages_for_llm,
                label="task_batch_enrichment",
                validate_result=lambda candidate: (
                    set().union(*validate_enriched_task_ids(expected_ids, candidate.tasks)),
                    set(),
                ),
                retry_context=f"""
Regenerate this task enrichment batch for epic '{selected_epic}'.
Return exactly these task IDs, no more and no fewer: {sorted(expected_ids)}
""",
            )
        except LLMGenerationFailedError:
            if batch_size == 1:
                raise
            print(
                "[WARN] Task enrichment output was malformed/truncated; "
                "retrying with a single-task batch."
            )
            batch_size = 1
            continue

        missing, extra = validate_enriched_task_ids(expected_ids, result.tasks)
        if not missing and not extra:
            break
        if batch_size == 1:
            break
        print(
            "[WARN] Task batch validation still failed after correction; "
            "retrying with a single-task batch."
        )
        batch_size = 1

    if result is None:
        state["workflow_stage"] = "task_enrichment_in_progress"
        state["response"] = f"""
Task Batch Rejected for EPIC: {selected_epic}

No valid task enrichment response was returned.

{cta_task_batch_continue(len(pending_skeleton_tasks(epic_data)))}"""
        append_assistant_message(state, state["response"])
        return state
    if missing or extra:
        print(
            f"[ERROR] Task batch validation blocked merge: "
            f"{format_validation_warning('task', missing, extra)}"
        )
        state["workflow_stage"] = "task_enrichment_in_progress"
        state["response"] = f"""
Task Batch Rejected for EPIC: {selected_epic}

Batch {batch_index + 1} was not saved.

{format_blocking_validation_error("task", missing, extra)}

{cta_task_batch_continue(len(pending_skeleton_tasks(epic_data)))}"""
        append_assistant_message(state, state["response"])
        return state

    merge_enriched_tasks(epic_data, result.tasks)
    state["task_enrichment_batch_index"] = batch_index + 1

    formatted_response = f"""
Task Batch Enriched for EPIC: {selected_epic}

Batch {batch_index + 1} — {len(result.tasks)} task(s):
"""
    for task in result.tasks:
        formatted_response += format_enriched_task(task.model_dump())

    remaining = pending_skeleton_tasks(epic_data)
    if remaining:
        state["workflow_stage"] = "task_enrichment_in_progress"
        formatted_response += cta_task_batch_continue(len(remaining))
    else:
        epic_data["enrichment_complete"] = True
        state["workflow_stage"] = "tasks_generated"
        formatted_response += cta_tasks_complete_for_epic(selected_epic)

    state["response"] = formatted_response
    append_assistant_message(state, formatted_response)
    return state


def _run_theme_enrichment(state, selected_epic: str, epic_data: dict, theme_name: str):
    themes = epic_data.get("themes", [])
    theme = next(
        (t for t in themes if t.get("theme_name", "").lower() == theme_name.lower()),
        None,
    )
    if not theme:
        state["response"] = (
            f"Theme '{theme_name}' not found.\n"
            + cta_after_task_themes(
                themes[0].get("theme_name") if themes else "Infrastructure"
            )
        )
        state["workflow_stage"] = "task_themes_listed"
        append_assistant_message(state, state["response"])
        return state

    skeleton_by_id = {s["task_id"]: s for s in epic_data.get("skeleton", [])}
    to_enrich = [
        skeleton_by_id[tid]
        for tid in theme.get("task_ids", [])
        if tid in skeleton_by_id
        and tid not in {t.get("task_id") for t in epic_data.get("tasks", [])}
    ]

    if not to_enrich:
        remaining = pending_skeleton_tasks(epic_data)
        state["response"] = (
            f"All tasks in theme '{theme_name}' are already enriched.\n"
            + cta_task_theme_continue(len(remaining))
        )
        state["workflow_stage"] = "task_themes_listed"
        append_assistant_message(state, state["response"])
        return state

    print(f"\n[DEBUG] THEME ENRICHMENT '{theme_name}' ({len(to_enrich)} tasks, Haiku / bulk)")

    messages_for_llm = _build_llm_messages(
        state,
        f"""
IMPORTANT: TASK THEME ENRICHMENT MODE.
Theme: {theme_name}
Description: {theme.get('theme_description')}
Enrich ONLY these skeleton tasks for epic '{selected_epic}':
{to_enrich}

Return full task detail. Do NOT add new task IDs.
""",
    )

    expected_ids = {item["task_id"] for item in to_enrich}
    result, validation_errors, _ = invoke_validated_structured(
        structured_enrichment_llm,
        messages_for_llm,
        label="task_theme_enrichment",
        validate_result=lambda candidate: (
            set().union(*validate_enriched_task_ids(expected_ids, candidate.tasks)),
            set(),
        ),
        retry_context=f"""
Regenerate this task theme enrichment for epic '{selected_epic}'.
Return exactly these task IDs, no more and no fewer: {sorted(expected_ids)}
""",
    )
    missing, extra = validate_enriched_task_ids(expected_ids, result.tasks)
    if missing or extra:
        print(
            f"[ERROR] Theme enrichment validation blocked merge: "
            f"{format_validation_warning('task', missing, extra)}"
        )
        state["selected_task_theme"] = None
        state["workflow_stage"] = "task_themes_listed"
        state["response"] = f"""
Task Theme Rejected for EPIC: {selected_epic}

Theme "{theme_name}" was not saved.

{format_blocking_validation_error("task", missing, extra)}

{cta_task_theme_continue(len(pending_skeleton_tasks(epic_data)))}"""
        append_assistant_message(state, state["response"])
        return state

    merge_enriched_tasks(epic_data, result.tasks)
    state["selected_task_theme"] = None

    formatted_response = f"""
Tasks Enriched for Theme: {theme_name} (EPIC: {selected_epic})

"""
    for task in result.tasks:
        formatted_response += format_enriched_task(task.model_dump())

    remaining = pending_skeleton_tasks(epic_data)
    if remaining:
        state["workflow_stage"] = "task_themes_listed"
        formatted_response += cta_task_theme_continue(len(remaining))
    else:
        epic_data["enrichment_complete"] = True
        state["workflow_stage"] = "tasks_generated"
        formatted_response += cta_tasks_complete_for_epic(selected_epic)

    state["response"] = formatted_response
    append_assistant_message(state, formatted_response)
    return state


def task_generation_agent(state):

    print("\n[DEBUG] ENTERED TASK GENERATION AGENT")

    user_input = state.get("user_input", "")
    selected_epic = state.get("selected_epic")
    generated_epics = ensure_generated_epics_from_plan(state)
    strategy = state.get("task_enrichment_strategy")
    workflow_stage = state.get("workflow_stage", "")
    selected_theme = state.get("selected_task_theme")

    if not selected_epic:
        return _run_epic_list_mode(state)

    epic_info = None
    for epic in generated_epics:
        if epic.get("epic_name", "").lower() == selected_epic.lower():
            epic_info = epic
            break

    epic_description = epic_info.get("epic_description", "") if epic_info else ""
    epic_business_goal = epic_info.get("business_goal", "") if epic_info else ""
    epic_data = get_epic_task_data(state.get("generated_tasks", {}), selected_epic)

    if not epic_has_skeleton(epic_data):
        return _run_task_skeleton_call(
            state,
            selected_epic,
            epic_description,
            epic_business_goal,
        )

    if workflow_stage == "task_skeleton_ready" and not strategy:
        state["response"] = cta_choose_enrichment_mode()
        append_assistant_message(state, state["response"])
        return state

    if strategy == "theme":
        if selected_theme:
            return _run_theme_enrichment(
                state, selected_epic, _ensure_epic_bucket(state, selected_epic), selected_theme
            )
        if not epic_data.get("themes"):
            return _run_theme_plan(
                state, selected_epic, _ensure_epic_bucket(state, selected_epic)
            )
        state["workflow_stage"] = "task_themes_listed"
        example = (
            epic_data["themes"][0].get("theme_name")
            if epic_data.get("themes")
            else "Infrastructure"
        )
        state["response"] = cta_after_task_themes(example)
        append_assistant_message(state, state["response"])
        return state

    if strategy == "batch":
        return _run_batch_enrichment(
            state, selected_epic, _ensure_epic_bucket(state, selected_epic)
        )

    if epic_enrichment_complete(epic_data):
        state["workflow_stage"] = "tasks_generated"
        state["response"] = cta_tasks_complete_for_epic(selected_epic)
        append_assistant_message(state, state["response"])
        return state

    state["response"] = cta_choose_enrichment_mode()
    state["workflow_stage"] = "task_skeleton_ready"
    append_assistant_message(state, state["response"])
    return state
