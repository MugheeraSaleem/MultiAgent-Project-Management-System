# Agentic Chat Workflow

This project is a terminal-based agentic workflow for helping users plan and execute software projects through a conversational chat experience.

## What this workflow does

The workflow takes a user’s natural-language request and guides it through a sequence of specialized agents that can:

- clarify ambiguous requirements
- extract structured requirements
- create a project plan
- generate tasks
- generate tickets
- create sprint plans
- provide workflow hints and follow-up guidance

It is designed to run entirely from the command line, without any web app or database layer.

## How it works

The system uses LangGraph to orchestrate a stateful workflow.

1. The user sends a message through the CLI.
2. The router examines the request and decides which next step is appropriate.
3. The selected agent processes the request and updates the shared workflow state.
4. The workflow continues until the agent reaches a terminal step or the user asks for more help.
5. The chat loop prints the latest assistant response back to the terminal.

## Main components

- chat.py: CLI entrypoint for the interactive chat loop
- graph/workflow.py: LangGraph workflow definition and compilation
- graph/routing.py: routing helpers that normalize the next action
- agents/: contains the specialized agents used by the workflow
- prompts/: prompt templates used by the agents
- schemas/: structured schemas for agent outputs
- utils/: shared helper utilities for message handling, validation, routing gates, and summarization

## Agents in the workflow

The workflow currently includes these agents:

- router_agent: decides the next step based on user input and current state
- general_chat_agent: handles casual or general conversation replies
- requirement_clarification_agent: asks follow-up questions when the request is incomplete
- requirements_extraction_agent: turns user input into structured requirements
- project_planner_agent: creates a project plan from requirements
- task_generation_agent: decomposes the plan into tasks
- ticket_generation_agent: creates tickets from tasks or plan content
- sprint_planning_agent: groups work into sprints
- workflow_hint_agent: offers suggestions about what to do next
- context_summarization_agent: summarizes prior context to keep the conversation manageable

## How the router works

The router is the entry point of the workflow.

It inspects the current state and the user’s latest input to determine the next action. It can route to:

- general chat
- requirement clarification
- requirement extraction
- planning
- task generation
- sprint planning
- ticket generation
- workflow hints

The router uses a combination of:

- user intent detection
- workflow state inspection
- mode/direction checks
- enrichment and continuation signals

This allows the workflow to stay conversational while still supporting structured planning steps.

## How LangGraph is used

LangGraph is used as the orchestration engine for the workflow.

Key ideas:

- The workflow is represented as a state graph.
- Each node is an agent or processing step.
- The graph transitions between nodes based on routing logic.
- A shared state object carries user input, requirements, plan data, generated tasks, tickets, and conversation history between steps.
- A memory checkpointer is used so the workflow can preserve state across turns.

This gives the system a structured, step-by-step execution path while still feeling conversational.

## Where and why Pydantic is used

Pydantic is used to give the workflow structured, validated output from the LLM-backed agents.

Why it is used:

- to enforce a consistent response shape for agent outputs
- to validate required fields before the data is passed along in the workflow
- to reduce the risk of malformed or inconsistent LLM responses
- to make downstream processing easier and safer

Where it appears:

- in the schema modules under the schemas directory, where response models are defined
- in agent-specific structured output handling, where the model output is parsed into known types
- in the router decision object, where the router’s intent and next-step output are validated before being used by the workflow

In short, Pydantic helps bridge the gap between free-form language model responses and the structured state that the workflow relies on.

## Workflow state flow

The workflow state evolves as the conversation progresses.

```mermaid
flowchart TD
    A[User Input] --> B[Router Agent]
    B --> C{Next Step}
    C -->|General Chat| D[General Chat Agent]
    C -->|Clarification Needed| E[Requirement Clarification Agent]
    C -->|Requirements Extraction| F[Requirements Extraction Agent]
    C -->|Planning| G[Project Planner Agent]
    C -->|Tasks| H[Task Generation Agent]
    C -->|Tickets| I[Ticket Generation Agent]
    C -->|Sprints| J[Sprint Planning Agent]
    C -->|Hint| K[Workflow Hint Agent]

    D --> L[Context Summary Gate]
    E --> L
    F --> L
    G --> L
    H --> L
    I --> L
    J --> L
    K --> L

    L -->|Summarize| M[Context Summarization Agent]
    L -->|Continue| N[End]
    M --> N
```

## How to run it

From the project root, run:

```powershell
.\.venv\Scripts\python.exe chat.py
```

Then type your request in the terminal.

## Notes

This version is intentionally lightweight and focused on the agentic conversation experience. It does not include a web app, authentication layer, or database persistence.
