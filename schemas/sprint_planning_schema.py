from pydantic import BaseModel

from typing import List


class Sprint(BaseModel):

    sprint_name: str

    sprint_objective: str

    sprint_duration: str

    sprint_goals: List[str]

    tasks: List[str]

    dependencies: List[str]

    deliverables: List[str]

    risks: List[str]


class SprintPlanningOutput(BaseModel):

    project_name: str

    sprint_model: str

    total_sprints: int

    sprints: List[Sprint]