from llm.provider import bulk_structured_llm, planning_structured_llm
from llm.structured_invoke import LLMGenerationFailedError, LLMServiceUnavailableError

from schemas.project_planner_schema import (
    ProjectPlan
)

from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)

from prompts.project_planner_prompt import (
    PROJECT_PLANNER_SYSTEM_PROMPT,
)
from prompts.workflow_ctas import cta_after_plan, cta_after_requirements
from utils.artifact_retry import invoke_validated_structured
from utils.message_helpers import append_assistant_message, ensure_user_message
from utils.summarization_policy import request_context_summary
from utils.validation import requirements_present, validate_project_plan_structure


structured_project_planner_llm = planning_structured_llm.with_structured_output(
    ProjectPlan
)

fallback_project_planner_llm = bulk_structured_llm.with_structured_output(
    ProjectPlan
)


def _invoke_project_planner_with_fallback(messages_for_llm):
    try:
        return invoke_validated_structured(
            structured_project_planner_llm,
            messages_for_llm,
            label="project_planner",
            validate_result=lambda candidate: (
                validate_project_plan_structure(candidate),
                set(),
            ),
            retry_context="""
Return a complete project plan with stable phase names and objectives.
The phases must reflect the extracted requirements and must not add excluded
platforms, integrations, AI features, monetization, or enterprise concerns.
""",
        )
    except (LLMServiceUnavailableError, LLMGenerationFailedError) as exc:
        print(
            "[WARN] Project planner primary model failed after retries; "
            f"trying fallback model. Reason: {exc}"
        )
        return invoke_validated_structured(
            fallback_project_planner_llm,
            messages_for_llm,
            label="project_planner_fallback",
            validate_result=lambda candidate: (
                validate_project_plan_structure(candidate),
                set(),
            ),
            retry_context="""
Return a complete project plan with stable phase names and objectives.
The phases must reflect the extracted requirements and must not add excluded
platforms, integrations, AI features, monetization, or enterprise concerns.
""",
        )


def generate_project_plan(state):
    
    print("\n[DEBUG] ENTERED PROJECT PLANNER AGENT (Sonnet / planning)")

    user_input = state["user_input"]

    if not requirements_present(state.get("requirements")):
        state["workflow_stage"] = "requirements_generated"
        state["response"] = (
            "Requirements are missing. Extract requirements before planning.\n"
            + cta_after_requirements()
        )
        ensure_user_message(state, user_input)
        append_assistant_message(state, state["response"])
        return state

    project_type = state.get(
        "project_type",
        ""
    )

    requirements = state.get(
        "requirements",
        {}
    )

    clarification_answers = state.get(
        "clarification_answers",
        ""
    )

    # conversation_history = state.get(
    #     "conversation_history",
    #     ""
    # )
    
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
                "text": PROJECT_PLANNER_SYSTEM_PROMPT,
                "cache_control": {
                    "type": "ephemeral"
                }
            }
        ]
    ),

    HumanMessage(
        content=f"""

Project Type:
{project_type}

Generation Mode:
{generation_mode}


Recent Messages:
{recent_messages}

Clarification Answers:
{clarification_answers}

Extracted Requirements:
{requirements}

Latest User Request:
{user_input}
"""
    )
]
    
    ensure_user_message(state, user_input)

    result, validation_errors, _ = _invoke_project_planner_with_fallback(
        messages_for_llm
    )
    if validation_errors:
        print(
            "[ERROR] Project plan validation blocked save: "
            + "; ".join(sorted(validation_errors))
        )
        state["workflow_stage"] = "requirements_generated"
        state["response"] = f"""
Project Plan Rejected

The project plan was not saved.

Validation failed: {'; '.join(sorted(validation_errors))}.

Requirements are still available. Retry planning with:
  generate plan
"""
        append_assistant_message(state, state["response"])
        return state

    # SAVE STRUCTURED PLAN
    state["project_plan"] = (
        result.model_dump()
    )
    request_context_summary(state, "project_plan_updated")

    # FORMAT RESPONSE
    formatted_response = f"""
Project Plan Created Successfully

Project Name:
{result.project_name}

Project Type:
{result.project_type}

Estimated Duration:
{result.estimated_duration}

Suggested Tech Stack:
"""

    for tech in result.tech_stack:

        formatted_response += (
            f"\n- {tech}"
        )

    formatted_response += (
        "\n\nPhases:\n"
    )

    for phase in result.phases:

        formatted_response += (
            f"\n{phase.phase_name}\n"
        )

        for objective in phase.objectives:

            formatted_response += (
                f"  - {objective}\n"
            )
    
    state["workflow_stage"] = "plan_generated"
    
    formatted_response += cta_after_plan()

    state["response"] = formatted_response

    append_assistant_message(state, formatted_response)

    # UPDATE CONVERSATION HISTORY
    # updated_history = (
    #     conversation_history
    #     + f"\nUser: {user_input}"
    #     + f"\nAssistant: {formatted_response}"
    # )

    # state["conversation_history"] = (
    #     updated_history
    # )
    
    print("\n[DEBUG] EXITING PROJECT PLANNER AGENT")

    return state
