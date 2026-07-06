from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)

from prompts.context_summarization_prompt import (
    CONTEXT_SUMMARIZATION_SYSTEM_PROMPT,
)

from llm.provider import bulk_structured_llm

from schemas.context_summary_schema import (
    ContextSummary
)

from llm.structured_invoke import invoke_structured


structured_summary_llm = bulk_structured_llm.with_structured_output(
    ContextSummary
)


def _compact_artifacts(state: dict) -> dict:
    generated_tasks = state.get("generated_tasks", {}) or {}
    generated_sprints = state.get("generated_sprints", {}) or {}
    generated_tickets = state.get("generated_tickets", {}) or {}

    tasks_compact = {
        epic: {
            "enrichment_complete": data.get("enrichment_complete", False),
            "skeleton_count": len(data.get("skeleton", [])),
            "enriched_count": len(data.get("tasks", [])),
        }
        for epic, data in generated_tasks.items()
        if isinstance(data, dict)
    }

    sprints_compact = {
        epic: {
            "sprint_count": len(data.get("sprints", [])),
        }
        for epic, data in generated_sprints.items()
        if isinstance(data, dict)
    }

    tickets_compact = {
        sprint: {
            "enrichment_complete": data.get("enrichment_complete", False),
            "skeleton_count": len(data.get("skeleton", [])),
            "enriched_count": len(data.get("tickets", [])),
        }
        for sprint, data in generated_tickets.items()
        if isinstance(data, dict)
    }

    return {
        "workflow_stage": state.get("workflow_stage", ""),
        "selected_epic": state.get("selected_epic"),
        "selected_sprint": state.get("selected_sprint"),
        "task_enrichment_strategy": state.get("task_enrichment_strategy"),
        "generated_epics_count": len(state.get("generated_epics", []) or []),
        "tasks_by_epic": tasks_compact,
        "sprints_by_epic": sprints_compact,
        "tickets_by_sprint": tickets_compact,
    }


def context_summarization_agent(state):

    print("\n[DEBUG] ENTERED CONTEXT SUMMARIZATION AGENT")

    user_input = state.get("user_input", "")
    messages = state.get("messages", [])
    recent_messages = messages[-20:]
    requirements = state.get("requirements", {})
    project_plan = state.get("project_plan", {})
    generation_mode = state.get("generation_mode", "mvp")
    artifact_summary = _compact_artifacts(state)

    messages_for_llm = [
        SystemMessage(
            content=[
                {
                    "type": "text",
                    "text": CONTEXT_SUMMARIZATION_SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        ),
        HumanMessage(
            content=f"""
Recent Messages:
{recent_messages}

Requirements:
{requirements}

Generation Mode:
{generation_mode}

Project Plan:
{project_plan}

Workflow / Artifact Summary:
{artifact_summary}

Latest User Message:
{user_input}
"""
        ),
    ]

    try:
        result = invoke_structured(
            structured_summary_llm,
            messages_for_llm,
            label="context_summarization",
        )
        state["memory_summary"] = result.model_dump()
        state["conversation_history"] = result.summarized_context
        state["turns_since_context_summary"] = 0
        state["force_context_summary"] = False
        state["context_summary_reason"] = None
        state["should_summarize_context"] = False
    except Exception as exc:
        print(f"[WARN] Context summarization failed: {exc}")

    print("\n[DEBUG] EXITING CONTEXT SUMMARIZATION AGENT")
    return state
