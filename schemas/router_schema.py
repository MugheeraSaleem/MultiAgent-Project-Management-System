from pydantic import BaseModel


class RouterDecision(BaseModel):

    intent: str

    project_type: str

    enough_information: bool

    next_step: str

    router_reasoning: str