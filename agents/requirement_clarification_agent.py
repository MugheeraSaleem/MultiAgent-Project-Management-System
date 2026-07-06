from llm.provider import routing_structured_llm

from schemas.clarification_schema import (
    ClarificationQuestions
)

from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)

from prompts.requirement_clarification_prompt import (
    REQUIREMENT_CLARIFICATION_SYSTEM_PROMPT,
)
from prompts.workflow_ctas import cta_after_clarification
from utils.message_helpers import append_assistant_message, ensure_user_message
from llm.structured_invoke import invoke_structured


structured_clarification_llm = (
    routing_structured_llm.with_structured_output(
        ClarificationQuestions
    )
)


def requirement_clarification_agent(state):
    
    print("\n[DEBUG] ENTERED REQUIREMENT CLARIFICATION AGENT")

    user_input = state["user_input"]

    project_type = state.get(
        "project_type",
        ""
    )

    reasoning = state.get(
        "router_reasoning",
        ""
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

    requirements = state.get(
        "requirements",
        None
    )

    generation_mode = state.get(
        "generation_mode",
        "mvp"
    )

    messages_for_llm = [

    SystemMessage(
        content=[
            {
                "type": "text",
                "text": REQUIREMENT_CLARIFICATION_SYSTEM_PROMPT,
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

Router Reasoning:
{reasoning}


Recent Messages:
{recent_messages}

Existing Requirements:
{requirements}

Previous Clarification Answers:
{clarification_answers}

Current User Message:
{user_input}

Generation Mode:
{generation_mode}
"""
    )
]

    ensure_user_message(state, user_input)

    result = invoke_structured(
        structured_clarification_llm,
        messages_for_llm,
        label="requirement_clarification",
    )

    # STORE QUESTIONS
    state["clarification_questions"] = (
        result.questions
    )

    # FORMAT RESPONSE
    formatted_response = (
        "Before I create the enterprise project plan, "
        "I need a few important details:\n\n"
    )

    for index, question in enumerate(
        result.questions,
        start=1
    ):

        formatted_response += (
            f"{index}. {question}\n"
        )

    formatted_response += cta_after_clarification()
    state["workflow_stage"] = "awaiting_clarification"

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

    print("\n[DEBUG] EXITING REQUIREMENT CLARIFICATION AGENT")

    return state
