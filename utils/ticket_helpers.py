from typing import Any, Dict, List


def get_sprint_ticket_data(
    generated_tickets: Dict[str, Any],
    sprint_name: str,
) -> Dict[str, Any]:
    return generated_tickets.get(sprint_name, {}) if generated_tickets else {}


def sprint_has_ticket_skeleton(ticket_data: Dict[str, Any]) -> bool:
    return bool(ticket_data.get("skeleton"))


def sprint_ticket_enrichment_complete(ticket_data: Dict[str, Any]) -> bool:
    if ticket_data.get("enrichment_complete"):
        return True
    skeleton = ticket_data.get("skeleton", [])
    enriched = ticket_data.get("tickets", [])
    if not skeleton:
        return False
    enriched_ids = {t.get("ticket_id") for t in enriched}
    return all(s.get("ticket_id") in enriched_ids for s in skeleton)


def pending_ticket_skeleton(ticket_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    skeleton = ticket_data.get("skeleton", [])
    enriched_ids = {t.get("ticket_id") for t in ticket_data.get("tickets", [])}
    return [s for s in skeleton if s.get("ticket_id") not in enriched_ids]


def merge_enriched_tickets(
    ticket_data: Dict[str, Any],
    new_tickets: List[Any],
) -> Dict[str, Any]:
    existing = {t.get("ticket_id"): t for t in ticket_data.get("tickets", [])}
    for ticket in new_tickets:
        payload = ticket.model_dump() if hasattr(ticket, "model_dump") else ticket
        existing[payload["ticket_id"]] = payload
    ticket_data["tickets"] = list(existing.values())
    if sprint_ticket_enrichment_complete(ticket_data):
        ticket_data["enrichment_complete"] = True
    return ticket_data


def format_ticket_skeleton_list(skeleton: List[Dict[str, Any]]) -> str:
    lines = []
    for item in skeleton:
        lines.append(
            f"- {item.get('ticket_id')}: {item.get('title')} "
            f"({item.get('ticket_type')}, {item.get('priority')}) "
            f"— task: {item.get('related_task', 'n/a')}"
        )
    return "\n".join(lines)


def format_enriched_ticket(ticket: Dict[str, Any]) -> str:
    text = f"""
----------------------------------------
Ticket ID:
{ticket.get('ticket_id')}

Title:
{ticket.get('title')}

Type:
{ticket.get('ticket_type')}

Priority:
{ticket.get('priority')}

Estimated Effort:
{ticket.get('estimated_effort')}

Assigned Team:
{ticket.get('assigned_team')}

Description:
{ticket.get('description')}

Dependencies:
"""
    for dep in ticket.get("dependencies", []):
        text += f"\n- {dep}"

    text += "\n\nAcceptance Criteria:\n"
    for criteria in ticket.get("acceptance_criteria", []):
        text += f"\n- {criteria}"

    text += "\n\nTechnical Requirements:\n"
    for req in ticket.get("technical_requirements", []):
        text += f"\n- {req}"

    text += "\n\nTesting Requirements:\n"
    for test in ticket.get("testing_requirements", []):
        text += f"\n- {test}"

    text += "\n\nDefinition of Done:\n"
    for done in ticket.get("definition_of_done", []):
        text += f"\n- {done}"

    return text + "\n"
