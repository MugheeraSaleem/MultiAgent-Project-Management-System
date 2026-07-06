import re

from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)

from prompts.router_prompt import (
    ROUTER_SYSTEM_PROMPT,
)

from llm.provider import routing_structured_llm

from pydantic import BaseModel

from agents.change_detection_agent import detect_project_change
from utils.epic_resolver import resolve_epic_from_user_input
from utils.workflow_gates import (
    detect_mode_switch,
    is_project_modification,
    is_workflow_continuation,
    wants_batch_enrichment,
    wants_next_task_batch,
    wants_next_ticket_batch,
    wants_plan,
    wants_tasks,
    wants_sprints,
    wants_theme_enrichment,
    wants_tickets,
)
from utils.task_helpers import (
    ensure_generated_epics_from_plan,
    epic_enrichment_complete,
    get_epic_task_data,
    resolve_task_theme,
)
from utils.message_helpers import ensure_user_message
from utils.state_reset import reset_downstream_planning_state
from utils.validation import requirements_present
from graph.routing import normalize_next_step
from llm.structured_invoke import invoke_structured
from llm.structured_invoke import LLMGenerationFailedError, LLMServiceUnavailableError
from prompts.workflow_ctas import (
    cta_after_task_themes,
    cta_choose_enrichment_mode,
    cta_pick_epic_for_sprints,
    cta_pick_epic_from_list,
    cta_pick_sprint,
    cta_sprints_blocked_not_enriched,
)


class RouterDecision(BaseModel):

    intent: str

    project_type: str

    enough_information: bool

    next_step: str

    router_reasoning: str


structured_router_llm = routing_structured_llm.with_structured_output(
    RouterDecision
)


CHANGE_DETECTION_HIGH_CONFIDENCE = 0.75

AFFIRMATIVE_CONFIRMATIONS = (
    "yes",
    "yeah",
    "yep",
    "correct",
    "confirm",
    "do it",
    "go ahead",
    "please do",
    "update it",
    "make the change",
)

NEGATIVE_CONFIRMATIONS = (
    "no",
    "nope",
    "cancel",
    "don't",
    "do not",
    "keep it",
    "ignore",
    "nevermind",
    "never mind",
)


SPRINT_NUMBER_WORDS = {
    "one": 1,
    "first": 1,
    "two": 2,
    "second": 2,
    "three": 3,
    "third": 3,
    "four": 4,
    "fourth": 4,
    "five": 5,
    "fifth": 5,
    "six": 6,
    "sixth": 6,
    "seven": 7,
    "seventh": 7,
    "eight": 8,
    "eighth": 8,
    "nine": 9,
    "ninth": 9,
    "ten": 10,
    "tenth": 10,
}


def _is_affirmative_confirmation(lower_input: str) -> bool:
    return any(
        re.search(rf"\b{re.escape(phrase)}\b", lower_input)
        for phrase in AFFIRMATIVE_CONFIRMATIONS
    )


def _is_negative_confirmation(lower_input: str) -> bool:
    return any(
        re.search(rf"\b{re.escape(phrase)}\b", lower_input)
        for phrase in NEGATIVE_CONFIRMATIONS
    )


def _has_active_project_context(state) -> bool:
    return bool(
        requirements_present(state.get("requirements"))
        or state.get("project_plan")
        or state.get("generated_tasks")
        or state.get("generated_sprints")
        or state.get("generated_tickets")
    )


def _normalize_selection_text(text: str) -> str:
    return re.sub(r"[^\w]+", " ", (text or "").lower()).strip()


def _get_sprints_for_epic(generated_sprints, selected_epic):
    if not generated_sprints:
        return []
    epic_sprints = generated_sprints.get(selected_epic, {}) if selected_epic else {}
    if not epic_sprints and len(generated_sprints) == 1:
        epic_sprints = next(iter(generated_sprints.values()))
    if isinstance(epic_sprints, dict):
        return epic_sprints.get("sprints", [])
    return epic_sprints


def _extract_sprint_number(user_input_lower: str):
    patterns = (
        r"\bsprint\s*#?\s*(\d+)\b",
        r"\b(\d+)(?:st|nd|rd|th)?\s+sprint\b",
    )
    for pattern in patterns:
        match = re.search(pattern, user_input_lower)
        if match:
            return int(match.group(1))

    normalized_input = _normalize_selection_text(user_input_lower)
    for word, number in SPRINT_NUMBER_WORDS.items():
        if re.search(rf"\bsprint\s+{word}\b", normalized_input):
            return number
        if re.search(rf"\b{word}\s+sprint\b", normalized_input):
            return number
    return None


def _extract_sprint_code(user_input_lower: str):
    patterns = (
        r"\bsprint\s*#?\s*(\d+(?:[.-]\d+)*)\b",
        r"\b(\d+(?:[.-]\d+)*)\s+sprint\b",
    )
    for pattern in patterns:
        match = re.search(pattern, user_input_lower)
        if match:
            return match.group(1).replace("-", ".")
    return None


def _match_sprint_name(user_input_lower, generated_sprints, selected_epic):
    """Try to match user input to a generated sprint name."""
    if not generated_sprints:
        return None
    sprints_list = _get_sprints_for_epic(generated_sprints, selected_epic)
    if not sprints_list:
        return None

    sprint_code = _extract_sprint_code(user_input_lower)
    normalized_sprint_code = _normalize_selection_text(
        f"sprint {sprint_code}"
    ) if sprint_code else ""
    if normalized_sprint_code:
        for sprint in sprints_list:
            sprint_name = sprint.get("sprint_name", "")
            normalized_name = _normalize_selection_text(sprint_name)
            if re.search(rf"\b{re.escape(normalized_sprint_code)}\b", normalized_name):
                return sprint.get("sprint_name")

    sprint_number = _extract_sprint_number(user_input_lower)
    if sprint_number and 1 <= sprint_number <= len(sprints_list):
        return sprints_list[sprint_number - 1].get("sprint_name")

    normalized_input = _normalize_selection_text(user_input_lower)
    for sprint in sprints_list:
        sprint_name = sprint.get("sprint_name", "")
        normalized_name = _normalize_selection_text(sprint_name)
        if normalized_name and normalized_name in normalized_input:
            return sprint.get("sprint_name")
        if len(normalized_input) >= 6 and normalized_input in normalized_name:
            return sprint.get("sprint_name")
    return None


def _respond_general_chat(state, user_input, response_text, messages):
    state["next_step"] = "workflow_hint"
    state["intent"] = "workflow_hint"
    state["response"] = response_text
    ensure_user_message(state, user_input)
    messages.append({"role": "assistant", "content": response_text})
    state["messages"] = messages
    return state


def _looks_like_new_project_request(lower_input: str) -> bool:
    if wants_plan(lower_input):
        return True
    if re.search(
        r"\b(create|build|develop|make|plan)\b.{0,80}\b(app|application|website|platform|system|tool|crm|saas|project)\b",
        lower_input,
    ):
        return True
    return False


def router_agent(state):

    print("\n[DEBUG] ENTERED ROUTER AGENT")

    user_input = state["user_input"]

    clarification_answers = state.get(
        "clarification_answers",
        ""
    )

    requirements = state.get(
        "requirements",
        None
    )

    memory_summary = state.get(
        "memory_summary",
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

    messages_for_llm = [

        SystemMessage(
            content=[
                {
                    "type": "text",
                    "text": ROUTER_SYSTEM_PROMPT,
                    "cache_control": {
                        "type": "ephemeral"
                    }
                }
            ]
        ),

        HumanMessage(
            content=f"""
Previous Clarification Answers:
{clarification_answers}

Existing Requirements:
{requirements}

Recent Messages:
{recent_messages}

Enterprise Memory Summary:
{memory_summary}

Generation Mode:
{generation_mode}

Current User Message:
{user_input}
"""
        )
    ]

    workflow_stage = state.get(
        "workflow_stage",
        ""
    )

    lower_input = user_input.lower()

    if state.get("generation_mode") is None:
        state["generation_mode"] = "mvp"

    # ==========================================
    # FIRST-TURN PROJECT REQUESTS
    # ==========================================
    # Obvious project-planning requests should not depend on router LLM
    # availability. Requirements extraction is still the first artifact step.
    if (
        not requirements_present(requirements)
        and workflow_stage in ("", None)
        and _looks_like_new_project_request(lower_input)
    ):
        state["intent"] = "create_project_plan"
        state["project_type"] = ""
        state["enough_information"] = True
        state["router_reasoning"] = "Deterministic first-turn project planning gate."
        state["next_step"] = "requirements_extraction"
        ensure_user_message(state, user_input)
        print("\n[DEBUG] FIRST-TURN PROJECT GATE MATCHED")
        return state

    # ==========================================
    # CLARIFICATION ANSWERS → requirements extraction
    # ==========================================
    if (
        state.get("clarification_questions")
        and not requirements_present(requirements)
        and workflow_stage == "awaiting_clarification"
    ):
        prev = clarification_answers or ""
        state["clarification_answers"] = (
            f"{prev}\nUser: {user_input}".strip() if prev else user_input
        )
        state["next_step"] = "requirements_extraction"
        ensure_user_message(state, user_input)
        print("\n[DEBUG] CLARIFICATION ANSWER RECORDED — routing to requirements")
        return state

    # ==========================================
    # GENERATION MODE SWITCHING (explicit only)
    # ==========================================

    mode_switch = detect_mode_switch(lower_input)
    if mode_switch:
        old_mode = state.get("generation_mode", "mvp")
        state["generation_mode"] = mode_switch
        state["next_step"] = "workflow_hint"
        state["response"] = (
        f"\u2705 Generation mode changed from '{old_mode}' \u2192 '{mode_switch}'.\n"
        f"All future generations will use {mode_switch} settings."
        )
        messages.append({
            "role": "user",
            "content": user_input
        })
        messages.append({
            "role": "assistant",
            "content": state["response"]
        })
        state["messages"] = messages
        print(f"\n[DEBUG] MODE SWITCHED: {old_mode} -> {mode_switch}")
        return state

    # ==========================================
    # PENDING CHANGE CONFIRMATION
    # ==========================================

    if state.get("awaiting_user_confirmation") and state.get(
        "pending_step"
    ) == "confirm_project_change":
        if _is_affirmative_confirmation(lower_input):
            pending_change = state.get("pending_change_request", "")
            ensure_user_message(state, user_input)
            state["user_input"] = pending_change or user_input
            state["intent"] = "modify_existing_project"
            state["next_step"] = "requirements_extraction"
            reset_downstream_planning_state(state)
            print(
                "\n[DEBUG] PROJECT CHANGE CONFIRMED "
                "- resetting downstream artifacts and re-extracting requirements"
            )
            return state

        if _is_negative_confirmation(lower_input):
            state["awaiting_user_confirmation"] = None
            state["pending_step"] = None
            state["pending_change_request"] = None
            state["pending_change_reason"] = None
            return _respond_general_chat(
                state,
                user_input,
                (
                    "Okay, I kept the current project artifacts unchanged. "
                    "Continue with the current workflow when you're ready."
                ),
                messages,
            )

        return _respond_general_chat(
            state,
            user_input,
            (
                "Please confirm whether you want to update the project "
                "requirements and clear the existing plan, tasks, sprints, "
                "and tickets. Reply with yes or no."
            ),
            messages,
        )

    # ==========================================
    # PROJECT MODIFICATION DETECTION
    # ==========================================

    if is_project_modification(lower_input, workflow_stage):

        state["intent"] = "modify_existing_project"
        state["next_step"] = "requirements_extraction"
        reset_downstream_planning_state(state)
        ensure_user_message(state, user_input)
        print(
            "\n[DEBUG] PROJECT MODIFICATION DETECTED "
            "— resetting downstream artifacts and re-extracting requirements"
        )
        return state

    if (
        _has_active_project_context(state)
        and not is_workflow_continuation(lower_input)
    ):
        change_decision = detect_project_change(state, user_input)
        state["change_detection"] = change_decision.model_dump()
        if (
            change_decision.is_change_request
            and change_decision.confidence >= CHANGE_DETECTION_HIGH_CONFIDENCE
        ):
            state["intent"] = "modify_existing_project"
            state["next_step"] = "requirements_extraction"
            reset_downstream_planning_state(state)
            ensure_user_message(state, user_input)
            print(
                "\n[DEBUG] CHANGE DETECTOR CONFIRMED PROJECT MODIFICATION "
                f"({change_decision.confidence})"
            )
            return state

        if (
            change_decision.is_change_request
            and change_decision.confidence < CHANGE_DETECTION_HIGH_CONFIDENCE
        ):
            state["awaiting_user_confirmation"] = True
            state["pending_step"] = "confirm_project_change"
            state["pending_change_request"] = user_input
            state["pending_change_reason"] = change_decision.reasoning
            response = f"""
It sounds like you may want to change the project:

{change_decision.normalized_change}

If yes, I will update the requirements and clear the existing plan, tasks,
sprints, and tickets so the pipeline restarts cleanly.

Reply with:
  yes  - update the project
  no   - keep the current artifacts
"""
            return _respond_general_chat(state, user_input, response, messages)

    # ==========================================
    # INTERACTIVE WORKFLOW: EPIC / SPRINT SELECTION
    # ==========================================

    generated_epics = ensure_generated_epics_from_plan(state)
    generated_sprints = state.get("generated_sprints", {})
    selected_epic = state.get("selected_epic", None)
    selected_sprint = state.get("selected_sprint", None)

    matched_epic = resolve_epic_from_user_input(
        user_input,
        generated_epics,
    )

    def _reset_task_enrichment_state():
        state["task_enrichment_strategy"] = None
        state["task_enrichment_batch_index"] = 0
        state["selected_task_theme"] = None

    def _reset_ticket_enrichment_state():
        state["ticket_enrichment_batch_index"] = 0

    # TASK SKELETON — user chooses batch vs theme enrichment
    if workflow_stage == "plan_generated" and matched_epic:
        state["selected_epic"] = matched_epic
        state["selected_sprint"] = None
        _reset_task_enrichment_state()
        state["next_step"] = "task_generation_agent"
        ensure_user_message(state, user_input)
        print(
            f"\n[DEBUG] PLAN PHASE RESOLVED: {matched_epic} "
            f"- routing to task generation (skeleton)"
        )
        return state

    if workflow_stage == "task_skeleton_ready":
        if wants_batch_enrichment(lower_input):
            state["task_enrichment_strategy"] = "batch"
            state["task_enrichment_batch_index"] = 0
            state["next_step"] = "task_generation_agent"
            ensure_user_message(state, user_input)
            print("\n[DEBUG] TASK ENRICHMENT: batch mode selected")
            return state
        if wants_theme_enrichment(lower_input):
            state["task_enrichment_strategy"] = "theme"
            state["selected_task_theme"] = None
            state["next_step"] = "task_generation_agent"
            ensure_user_message(state, user_input)
            print("\n[DEBUG] TASK ENRICHMENT: theme mode selected")
            return state
        return _respond_general_chat(
            state, user_input, cta_choose_enrichment_mode(), messages
        )

    # TASK THEMES LISTED — user picks a theme to enrich
    if workflow_stage == "task_themes_listed":
        epic_data = get_epic_task_data(
            state.get("generated_tasks", {}),
            selected_epic or "",
        )
        theme_name = resolve_task_theme(
            user_input,
            epic_data.get("themes", []),
        )
        if theme_name:
            state["selected_task_theme"] = theme_name
            state["next_step"] = "task_generation_agent"
            ensure_user_message(state, user_input)
            print(f"\n[DEBUG] TASK THEME SELECTED: {theme_name}")
            return state

        example_theme = (
            epic_data.get("themes", [{}])[0].get("theme_name", "Infrastructure")
            if epic_data.get("themes")
            else "Infrastructure"
        )
        return _respond_general_chat(
            state,
            user_input,
            cta_after_task_themes(example_theme),
            messages,
        )

    # TASK BATCH ENRICHMENT — continue next batch
    if workflow_stage == "task_enrichment_in_progress":
        if wants_next_task_batch(lower_input) and state.get(
            "task_enrichment_strategy"
        ) == "batch":
            state["next_step"] = "task_generation_agent"
            ensure_user_message(state, user_input)
            print("\n[DEBUG] NEXT TASK BATCH REQUESTED")
            return state

    if workflow_stage == "task_enrichment_in_progress":
        if wants_theme_enrichment(lower_input):
            state["task_enrichment_strategy"] = "theme"
            state["selected_task_theme"] = None
            state["next_step"] = "task_generation_agent"
            ensure_user_message(state, user_input)
            return state

    # TICKET SKELETON / ENRICHMENT — next batch
    if workflow_stage in (
        "ticket_skeleton_ready",
        "ticket_enrichment_in_progress",
    ):
        if wants_next_ticket_batch(lower_input) or wants_tickets(lower_input):
            state["next_step"] = "ticket_generation_agent"
            ensure_user_message(state, user_input)
            print("\n[DEBUG] NEXT TICKET BATCH REQUESTED")
            return state

    # EPICS LISTED — user picks an epic for detailed task generation
    if workflow_stage == "epics_listed":
        if matched_epic:
            state["selected_epic"] = matched_epic
            _reset_task_enrichment_state()
            state["next_step"] = "task_generation_agent"
            ensure_user_message(state, user_input)
            print(
                f"\n[DEBUG] EPIC RESOLVED: {matched_epic} "
                f"— routing to task generation (skeleton)"
            )
            return state

        if wants_tasks(lower_input) or not matched_epic:
            epic_list = "\n".join([
                f"- {e.get('epic_name', 'Unknown')}"
                for e in generated_epics
            ])
            return _respond_general_chat(
                state,
                user_input,
                cta_pick_epic_from_list(epic_list),
                messages,
            )

    # TASKS GENERATED — another epic for tasks OR sprint planning
    if workflow_stage == "tasks_generated":

        if wants_sprints(lower_input):
            target_epic = matched_epic or selected_epic
            if target_epic:
                epic_data = get_epic_task_data(
                    state.get("generated_tasks", {}),
                    target_epic,
                )
                if not epic_enrichment_complete(epic_data):
                    return _respond_general_chat(
                        state,
                        user_input,
                        cta_sprints_blocked_not_enriched(target_epic),
                        messages,
                    )
                state["selected_epic"] = target_epic
                state["next_step"] = "sprint_planning_agent"
                ensure_user_message(state, user_input)
                print(f"\n[DEBUG] SPRINTS REQUESTED FOR EPIC: {target_epic}")
                return state

        if matched_epic:
            state["selected_epic"] = matched_epic
            _reset_task_enrichment_state()
            state["next_step"] = "task_generation_agent"
            ensure_user_message(state, user_input)
            print(f"\n[DEBUG] EPIC RESOLVED FOR TASKS: {matched_epic}")
            return state

        if "another epic" in lower_input or "different epic" in lower_input:
            epic_list = "\n".join([
                f"- {e.get('epic_name', 'Unknown')}"
                for e in generated_epics
            ])
            return _respond_general_chat(
                state,
                user_input,
                cta_pick_epic_from_list(epic_list),
                messages,
            )

    # SPRINTS GENERATED — user picks a sprint for tickets
    if workflow_stage == "sprints_generated":
        matched_sprint = _match_sprint_name(
            lower_input,
            generated_sprints,
            selected_epic,
        )
        if matched_sprint:
            state["selected_sprint"] = matched_sprint
            _reset_ticket_enrichment_state()
            state["next_step"] = "ticket_generation_agent"
            ensure_user_message(state, user_input)
            print(
                f"\n[DEBUG] SPRINT SELECTED: {matched_sprint} "
                f"— routing to ticket generation (skeleton)"
            )
            return state

        if matched_epic:
            state["selected_epic"] = matched_epic
            state["next_step"] = "sprint_planning_agent"
            ensure_user_message(state, user_input)
            print(f"\n[DEBUG] EPIC RESOLVED FOR SPRINTS: {matched_epic}")
            return state

        if "another epic" in lower_input or "different epic" in lower_input:
            epic_list = "\n".join([
                f"- {e.get('epic_name', 'Unknown')}"
                for e in generated_epics
            ])
            return _respond_general_chat(
                state,
                user_input,
                cta_pick_epic_for_sprints(epic_list),
                messages,
            )

        if not matched_sprint and not wants_tickets(lower_input):
            epic_sprints = generated_sprints.get(selected_epic, {})
            sprints_list = epic_sprints.get("sprints", [])
            sprint_lines = "\n".join([
                f"- {s.get('sprint_name', 'Unknown')}" for s in sprints_list
            ])
            example = (
                sprints_list[0].get("sprint_name", "Sprint 1")
                if sprints_list else "Sprint 1"
            )
            return _respond_general_chat(
                state,
                user_input,
                cta_pick_sprint(sprint_lines, example),
                messages,
            )

    # TICKETS GENERATED — another sprint or epic
    if workflow_stage == "tickets_generated":
        matched_sprint = _match_sprint_name(
            lower_input,
            generated_sprints,
            selected_epic,
        )
        if matched_sprint:
            state["selected_sprint"] = matched_sprint
            state["next_step"] = "ticket_generation_agent"
            ensure_user_message(state, user_input)
            print(f"\n[DEBUG] ANOTHER SPRINT SELECTED: {matched_sprint}")
            return state

        if "another epic" in lower_input or "different epic" in lower_input:
            epic_list = "\n".join([
                f"- {e.get('epic_name', 'Unknown')}"
                for e in generated_epics
            ])
            return _respond_general_chat(
                state,
                user_input,
                cta_pick_epic_for_sprints(epic_list),
                messages,
            )

    # ==========================================
    # MANUAL WORKFLOW CONTROL (synonym gates)
    # ==========================================

    if workflow_stage == "requirements_generated" and wants_plan(lower_input):
        state["next_step"] = "planner_agent"
        ensure_user_message(state, user_input)
        print("\n[DEBUG] PLAN GATE MATCHED")
        return state

    if workflow_stage == "plan_generated" and wants_tasks(lower_input):
        state["selected_epic"] = None
        state["selected_sprint"] = None
        state["task_enrichment_strategy"] = None
        state["next_step"] = "task_generation_agent"
        ensure_user_message(state, user_input)
        print("\n[DEBUG] TASK GATE MATCHED (phase picker mode)")
        return state

    if workflow_stage == "tasks_generated" and wants_sprints(lower_input):
        if selected_epic:
            epic_data = get_epic_task_data(
                state.get("generated_tasks", {}),
                selected_epic,
            )
            if epic_enrichment_complete(epic_data):
                state["next_step"] = "sprint_planning_agent"
                ensure_user_message(state, user_input)
                print("\n[DEBUG] SPRINT GATE MATCHED")
                return state

    if workflow_stage == "sprints_generated" and wants_tickets(lower_input):
        if selected_sprint:
            _reset_ticket_enrichment_state()
            state["next_step"] = "ticket_generation_agent"
            ensure_user_message(state, user_input)
            print("\n[DEBUG] TICKET GATE MATCHED")
            return state

    if workflow_stage == "tickets_generated" and wants_tickets(lower_input):
        state["next_step"] = "ticket_generation_agent"
        ensure_user_message(state, user_input)
        return state

    # ==========================================
    # PROJECT MODIFICATION DETECTION
    # ==========================================

    if is_project_modification(lower_input, workflow_stage):

        state["intent"] = "modify_existing_project"
        state["next_step"] = "requirements_extraction"
        reset_downstream_planning_state(state)
        ensure_user_message(state, user_input)
        print("\n[DEBUG] PROJECT MODIFICATION DETECTED — re-extracting requirements")
        return state

    try:
        result = invoke_structured(
            structured_router_llm,
            messages_for_llm,
            label="router",
        )
    except (LLMServiceUnavailableError, LLMGenerationFailedError) as exc:
        if not requirements_present(requirements) and _looks_like_new_project_request(
            lower_input
        ):
            state["intent"] = "create_project_plan"
            state["project_type"] = ""
            state["enough_information"] = True
            state["router_reasoning"] = (
                "Router LLM unavailable; deterministic first-turn fallback used."
            )
            state["next_step"] = "requirements_extraction"
            ensure_user_message(state, user_input)
            print(
                "\n[DEBUG] ROUTER FALLBACK: first-turn project request "
                f"after router failure: {exc}"
            )
            return state
        raise

    state["intent"] = result.intent
    state["project_type"] = result.project_type
    state["enough_information"] = result.enough_information
    state["router_reasoning"] = result.router_reasoning

    if result.intent == "modify_existing_project":
        state["next_step"] = "requirements_extraction"
        reset_downstream_planning_state(state)
        print("\n[DEBUG] LLM MODIFICATION INTENT — routing to requirements extraction")
    else:
        state["next_step"] = normalize_next_step(result.next_step)

    ensure_user_message(state, user_input)

    print("\n[DEBUG] EXITING ROUTER AGENT")

    return state
