# schemas/context_summary_schema.py

from pydantic import BaseModel
from typing import List


class ContextSummary(BaseModel):

    project_name: str

    project_type: str

    business_goal: str

    current_stage: str

    key_requirements: List[str]

    architecture_decisions: List[str]

    technology_choices: List[str]

    completed_workflows: List[str]

    pending_workflows: List[str]

    important_constraints: List[str]

    unresolved_questions: List[str]

    latest_user_intent: str

    summarized_context: str