from langchain_core.messages import HumanMessage, SystemMessage

from llm.provider import routing_structured_llm
from llm.structured_invoke import invoke_structured
from prompts.change_detection_prompt import CHANGE_DETECTION_SYSTEM_PROMPT
from schemas.change_detection_schema import ChangeDetectionDecision


structured_change_detector_llm = routing_structured_llm.with_structured_output(
    ChangeDetectionDecision
)


def detect_project_change(state, user_input: str) -> ChangeDetectionDecision:
    requirements = state.get("requirements", {})
    project_plan = state.get("project_plan", {})
    workflow_stage = state.get("workflow_stage", "")
    generation_mode = state.get("generation_mode", "mvp")
    messages = state.get("messages", [])
    recent_messages = messages[-6:]

    messages_for_llm = [
        SystemMessage(
            content=[
                {
                    "type": "text",
                    "text": CHANGE_DETECTION_SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        ),
        HumanMessage(
            content=f"""
Workflow Stage:
{workflow_stage}

Generation Mode:
{generation_mode}

Existing Requirements:
{requirements}

Existing Project Plan:
{project_plan}

Recent Messages:
{recent_messages}

Current User Message:
{user_input}
"""
        ),
    ]

    return invoke_structured(
        structured_change_detector_llm,
        messages_for_llm,
        label="change_detection",
    )
