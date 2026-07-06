from llm.provider import chat_conversational_llm

from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)

from prompts.general_chat_prompt import (
    GENERAL_CHAT_SYSTEM_PROMPT,
)
from utils.message_helpers import append_assistant_message, ensure_user_message
from llm.structured_invoke import invoke_with_retries


def general_chat(state):
    
    print("\n[DEBUG] ENTERED GENERAL CHAT AGENT")

    user_input = state["user_input"]

    # conversation_history = state.get(
    #     "conversation_history",
    #     ""
    # )
    
    memory_summary = state.get(
    "memory_summary",
    {}
)

    messages = state.get(
    "messages",
    []
)

    recent_messages = messages[-6:]

    requirements = state.get(
        "requirements",
        {}
    )

    project_plan = state.get(
        "project_plan",
        {}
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
                "text": GENERAL_CHAT_SYSTEM_PROMPT,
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

Generation Mode:
{generation_mode}


Enterprise Memory Summary:
{memory_summary}

Existing Requirements:
{requirements}

Existing Project Plan:
{project_plan}

Current User Message:
{user_input}
"""
    )
]


    response = invoke_with_retries(
        chat_conversational_llm,
        messages_for_llm,
        label="general_chat",
    )

    response_text = response.content

    state["response"] = response_text
    state["intent"] = "general_chat"
    ensure_user_message(state, user_input)
    append_assistant_message(state, response_text)

    # UPDATE CONVERSATION HISTORY
    # updated_history = (
    #     conversation_history
    #     + f"\nUser: {user_input}"
    #     + f"\nAssistant: {response_text}"
    # )

    # state["conversation_history"] = (
    #     updated_history
    # )

    print("\n[DEBUG] EXITING GENERAL CHAT AGENT")

    return state
