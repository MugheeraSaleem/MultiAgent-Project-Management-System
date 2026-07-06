from pydantic import BaseModel


class ChangeDetectionDecision(BaseModel):

    is_change_request: bool

    confidence: float

    change_level: str

    normalized_change: str

    reasoning: str
