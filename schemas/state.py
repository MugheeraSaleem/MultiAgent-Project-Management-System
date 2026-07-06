from typing import (
    TypedDict,
    List,
    Optional,
    Dict,
    Any
)


class AgentState(TypedDict, total=False):

    # USER INPUT
    user_input: str

    # ROUTER
    intent: Optional[str]

    project_type: Optional[str]

    enough_information: Optional[bool]

    next_step: Optional[str]

    router_reasoning: Optional[str]

    change_detection: Optional[Dict[str, Any]]

    # CLARIFICATION
    clarification_questions: Optional[List[str]]

    clarification_answers: Optional[str]

    # REQUIREMENTS
    requirements: Optional[Dict[str, Any]]

    # PLANNING
    project_plan: Optional[Dict[str, Any]]

    # EPICS (lightweight list for chunking)
    generated_epics: Optional[List[Dict[str, Any]]]

    selected_epic: Optional[str]

    selected_sprint: Optional[str]

    # TASKS - accumulated by epic name
    generated_tasks: Optional[Dict[str, Any]]

    # SPRINTS - accumulated by epic name
    generated_sprints: Optional[Dict[str, Any]]

    # TICKETS - accumulated by sprint name
    generated_tickets: Optional[Dict[str, Any]]

    # RESPONSES
    response: Optional[str]

    summary_response: Optional[str]

    prompt: Optional[str]
    
    # MODES HANDLING AND WORKFLOW CONTROL
    generation_mode: Optional[str]

    awaiting_user_confirmation: Optional[bool]

    pending_step: Optional[str]

    pending_change_request: Optional[str]

    pending_change_reason: Optional[str]
    
    workflow_stage: Optional[str]

    # TASK CHUNKING (in-memory until DB in production)
    task_enrichment_strategy: Optional[str]

    task_enrichment_batch_index: Optional[int]

    selected_task_theme: Optional[str]

    # TICKET CHUNKING
    ticket_enrichment_batch_index: Optional[int]

    # MEMORY
    conversation_history: Optional[str]

    memory_summary: Optional[Dict[str, Any]]

    messages: Optional[List[Dict[str, str]]]

    force_context_summary: Optional[bool]

    context_summary_reason: Optional[str]

    should_summarize_context: Optional[bool]

    turns_since_context_summary: Optional[int]
