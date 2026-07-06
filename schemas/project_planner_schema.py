from pydantic import BaseModel
from typing import List


class Phase(BaseModel):

    phase_name: str

    objectives: List[str]


class ProjectPlan(BaseModel):

    project_name: str

    project_type: str

    tech_stack: List[str]

    estimated_duration: str

    phases: List[Phase]