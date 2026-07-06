from llm.provider import planning_structured_llm

from schemas.project_requirements_schema import (
    ProjectRequirements
)

from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)

from prompts.requirement_extraction_prompt import (
    REQUIREMENT_EXTRACTION_SYSTEM_PROMPT,
)
from prompts.workflow_ctas import cta_after_requirements
from utils.artifact_retry import invoke_validated_structured
from utils.message_helpers import append_assistant_message, ensure_user_message
from utils.summarization_policy import request_context_summary
from utils.validation import validate_project_requirements_structure


structured_requirements_llm = (
    planning_structured_llm.with_structured_output(
        ProjectRequirements
    )
)


def requirements_extraction_agent(state):

    print("\n[DEBUG] ENTERED REQUIREMENTS EXTRACTION AGENT (Sonnet / planning)")

    user_input = state["user_input"]

    clarification_answers = state.get(
        "clarification_answers",
        ""
    )

    existing_requirements = state.get(
        "requirements",
        None,
    )

    project_type = state.get(
        "project_type",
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
                "text": REQUIREMENT_EXTRACTION_SYSTEM_PROMPT,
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

Recent Messages:
{recent_messages}

Original User Request:
{user_input}

Existing Requirements (update if the user is modifying the project):
{existing_requirements}

Clarification Answers:
{clarification_answers}

Generation Mode:
{generation_mode}

If Existing Requirements are present, apply the user's latest change and return
the full updated requirements document — do not start from scratch unless asked.

"""
    )
]


    ensure_user_message(state, user_input)

    result, validation_errors, _ = invoke_validated_structured(
        structured_requirements_llm,
        messages_for_llm,
        label="requirements_extraction",
        validate_result=lambda candidate: (
            validate_project_requirements_structure(candidate),
            set(),
        ),
        retry_context="""
Return the full requirements artifact.
Do not leave the project identity, business objective, target users, modules,
features, constraints, deployment type, or architecture style empty.
Keep the artifact faithful to the user's requested project and exclusions.
""",
    )
    if validation_errors:
        print(
            "[ERROR] Requirements validation blocked save: "
            + "; ".join(sorted(validation_errors))
        )
        state["workflow_stage"] = "awaiting_clarification"
        state["response"] = f"""
Requirements Rejected

The requirements artifact was not saved.

Validation failed: {'; '.join(sorted(validation_errors))}.

Please provide the missing project details, or say exit to stop.
"""
        append_assistant_message(state, state["response"])
        return state

    # STORE STRUCTURED REQUIREMENTS
    state["requirements"] = (
        result.model_dump()
    )
    request_context_summary(state, "requirements_updated")

    # FORMAT RESPONSE
    formatted_response = f"""
Enterprise Requirements Extracted Successfully

Project Name:
{result.project_name}

Project Category:
{result.project_category}

Architecture Style:
{result.architecture_style}

Deployment Type:
{result.deployment_type}

Estimated Scale:
{result.estimated_scale}

Core Modules:
"""

    for module in result.core_modules:

        formatted_response += (
            f"\n- {module}"
        )

    formatted_response += (
        "\n\nCore Features:\n"
    )

    for feature in result.core_features:

        formatted_response += (
            f"\n- {feature}"
        )

    formatted_response += (
        "\n\nAI Capabilities:\n"
    )

    for capability in result.ai_capabilities:

        formatted_response += (
            f"\n- {capability}"
        )

    formatted_response += (
        "\n\nInfrastructure Stack:\n"
    )

    for infra in result.infrastructure_stack:

        formatted_response += (
            f"\n- {infra}"
        )

    formatted_response += (
        "\n\nSecurity Requirements:\n"
    )

    for security in result.security_requirements:

        formatted_response += (
            f"\n- {security}"
        )

    formatted_response += (
        "\n\nIntegrations:\n"
    )

    for integration in result.integrations:

        formatted_response += (
            f"\n- {integration}"
        )
    
    state["workflow_stage"] = (
    "requirements_generated"
)

    formatted_response += cta_after_requirements()

    # SAVE RESPONSE
    state["response"] = (
        formatted_response
    )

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
    
    print("\n[DEBUG] EXITING REQUIREMENTS EXTRACTION AGENT")

    return state
