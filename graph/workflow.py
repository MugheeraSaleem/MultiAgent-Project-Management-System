from langgraph.graph import (
    StateGraph,
    END
)

from langgraph.checkpoint.memory import (
    MemorySaver
)

from schemas.state import AgentState
from graph.routing import normalize_next_step


# AGENTS
from agents.router_agent import (
    router_agent
)

from agents.context_summarization_agent import (
    context_summarization_agent
)

from agents.general_chat_agent import (
    general_chat
)

from agents.requirement_clarification_agent import (
    requirement_clarification_agent
)

from agents.requirement_extraction_agent import (
    requirements_extraction_agent
)

from agents.project_planner_agent import (
    generate_project_plan
)

from agents.task_generation_agent import (
    task_generation_agent
)

from agents.ticket_generation_agent import (
    ticket_generation_agent
)

from agents.sprint_planning_agent import (
    sprint_planning_agent
)

from agents.workflow_hint_agent import (
    workflow_hint_agent
)
from utils.summarization_policy import context_summarization_gate


# GRAPH
workflow = StateGraph(AgentState)

memory = MemorySaver()


# NODES
workflow.add_node(
    "router_agent",
    router_agent
)

workflow.add_node(
    "context_summarization_agent",
    context_summarization_agent
)

workflow.add_node(
    "general_chat_agent",
    general_chat
)

workflow.add_node(
    "clarification_agent",
    requirement_clarification_agent
)

workflow.add_node(
    "requirements_agent",
    requirements_extraction_agent
)

workflow.add_node(
    "planner_agent",
    generate_project_plan
)

workflow.add_node(
    "task_generation_agent",
    task_generation_agent
)

workflow.add_node(
    "ticket_generation_agent",
    ticket_generation_agent
)

workflow.add_node(
    "sprint_planning_agent",
    sprint_planning_agent
)

workflow.add_node(
    "workflow_hint_agent",
    workflow_hint_agent
)

workflow.add_node(
    "context_summarization_gate",
    context_summarization_gate
)


# ENTRY
workflow.set_entry_point(
    "router_agent"
)


# ROUTER FUNCTION
def route_next_step(state):
    return normalize_next_step(state.get("next_step"))


def route_context_summary(state):
    if state.get("should_summarize_context"):
        return "context_summarization_agent"
    return END


# CONDITIONAL ROUTING
workflow.add_conditional_edges(
    "router_agent",
    route_next_step,
    {

        "general_chat":
            "general_chat_agent",

        "workflow_hint":
            "workflow_hint_agent",

        "requirement_clarification":
            "clarification_agent",

        "requirements_extraction":
            "requirements_agent",

        "planner_agent":
            "planner_agent",

        "task_generation_agent":
            "task_generation_agent",

        "sprint_planning_agent":
            "sprint_planning_agent",

        "ticket_generation_agent":
            "ticket_generation_agent"

    }
)


# All planning agents update memory before END
_PLANNING_TERMINALS = (
    "general_chat_agent",
    "workflow_hint_agent",
    "clarification_agent",
    "requirements_agent",
    "planner_agent",
    "task_generation_agent",
    "sprint_planning_agent",
    "ticket_generation_agent",
)

for _node in _PLANNING_TERMINALS:
    workflow.add_edge(_node, "context_summarization_gate")

workflow.add_conditional_edges(
    "context_summarization_gate",
    route_context_summary,
    {
        "context_summarization_agent": "context_summarization_agent",
        END: END,
    }
)

workflow.add_edge(
    "context_summarization_agent",
    END
)


print("[INFO] Compiling Workflow...")

# COMPILE
app = workflow.compile(
    checkpointer=memory
)

print("[INFO] Workflow Ready.")
