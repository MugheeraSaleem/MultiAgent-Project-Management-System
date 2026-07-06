from pydantic import BaseModel


class ProjectClassification(BaseModel):

    intent: str

    project_type: str

    enough_information: bool

    reasoning: str