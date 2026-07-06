from pydantic import BaseModel
from typing import List, Optional


class EpicListItem(BaseModel):

    epic_name: str

    epic_description: str

    business_goal: str


class EpicListOutput(BaseModel):

    project_name: str

    project_type: str

    epics: List[EpicListItem]


class Task(BaseModel):

    task_id: str

    task_name: str

    task_description: str

    priority: str

    estimated_complexity: str

    dependencies: List[str]

    recommended_team: List[str]

    deliverables: List[str]

    success_criteria: List[str]


class Epic(BaseModel):

    epic_name: str

    epic_description: str

    business_goal: str

    tasks: List[Task]


class TaskGenerationOutput(BaseModel):

    project_name: str

    project_type: str

    delivery_model: str

    epics: List[Epic]


class TaskSkeletonItem(BaseModel):

    task_id: str

    task_name: str

    priority: str


class TaskSkeletonOutput(BaseModel):

    project_name: str

    project_type: str

    delivery_model: str

    epic_name: str

    tasks: List[TaskSkeletonItem]


class TaskThemeGroup(BaseModel):

    theme_name: str

    theme_description: str

    task_ids: List[str]


class TaskThemePlanOutput(BaseModel):

    epic_name: str

    themes: List[TaskThemeGroup]


class TaskEnrichmentOutput(BaseModel):

    epic_name: str

    tasks: List[Task]