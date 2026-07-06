from pydantic import BaseModel
from typing import List


class ClarificationQuestions(BaseModel):

    missing_information: List[str]

    questions: List[str]