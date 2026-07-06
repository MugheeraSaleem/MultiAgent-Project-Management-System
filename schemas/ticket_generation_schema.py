from pydantic import BaseModel
from typing import List
 

class Ticket(BaseModel):

    ticket_id: str

    title: str

    description: str

    ticket_type: str

    priority: str

    estimated_effort: str

    assigned_team: str

    dependencies: List[str]

    acceptance_criteria: List[str]

    technical_requirements: List[str]

    testing_requirements: List[str]

    definition_of_done: List[str]


class TicketGroup(BaseModel):

    epic_name: str

    tickets: List[Ticket]


class TicketGenerationOutput(BaseModel):

    project_name: str

    project_type: str

    ticketing_strategy: str

    ticket_groups: List[TicketGroup]


class TicketSkeletonItem(BaseModel):

    ticket_id: str

    title: str

    ticket_type: str

    priority: str

    related_task: str


class TicketSkeletonOutput(BaseModel):

    project_name: str

    sprint_name: str

    epic_name: str

    tickets: List[TicketSkeletonItem]


class TicketEnrichmentOutput(BaseModel):

    sprint_name: str

    epic_name: str

    tickets: List[Ticket]