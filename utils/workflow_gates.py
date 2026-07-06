"""Deterministic phrase matching for staged workflow routing."""

import re
from typing import Optional


def _matches_any(lower_input: str, phrases: tuple) -> bool:
    return any(phrase in lower_input for phrase in phrases)


PLAN_GATE_PHRASES = (
    "generate plan",
    "create plan",
    "create a plan",
    "build plan",
    "build a plan",
    "make a plan",
    "start planning",
    "project plan",
    "continue with the plan",
    "continue with plan",
    "proceed with plan",
    "create the plan",
    "plan the project",
)

TASK_GATE_PHRASES = (
    "generate tasks",
    "create tasks",
    "break down tasks",
    "task breakdown",
    "generate epics",
    "create epics",
    "epic list",
    "break down the plan",
    "break down into tasks",
)

SPRINT_GATE_PHRASES = (
    "generate sprint",
    "create sprint",
    "sprint plan",
    "plan sprint",
    "plan sprints",
    "generate sprints",
    "create sprints",
)

TICKET_GATE_PHRASES = (
    "generate ticket",
    "create ticket",
    "generate tickets",
    "create tickets",
    "break down tickets",
    "development tickets",
)

MODE_SWITCH_PHRASES = {
    "mvp": (
        "switch to mvp",
        "use mvp mode",
        "mvp mode",
        "change to mvp",
        "set mvp mode",
    ),
    "startup": (
        "switch to startup",
        "use startup mode",
        "startup mode",
        "change to startup",
    ),
    "enterprise": (
        "switch to enterprise",
        "use enterprise mode",
        "enterprise mode",
        "change to enterprise",
    ),
    "detailed": (
        "switch to detailed",
        "use detailed mode",
        "detailed mode",
        "change to detailed",
        "exhaustive mode",
    ),
}

MODIFICATION_PHRASES = (
    "changed my mind",
    "change my mind",
    "change the",
    "change this",
    "change it",
    "change to",
    "change stack",
    "change architecture",
    "change requirements",
    "change platform",
    "modify the",
    "modify project",
    "modify requirements",
    "update the",
    "update requirements",
    "update architecture",
    "update stack",
    "instead of",
    "replace with",
    "make it",
    "make this",
    "now use",
    "let's use",
    "i want to use",
    "we want to use",
    "remove the",
    "remove feature",
    "add feature",
    "add a feature",
    "add module",
    "add integration",
    "switch from",
    "actually use",
    "actually we",
    "actually i want",
    "actually want",
)

SKIP_MODIFICATION_STAGES = frozenset({
    "awaiting_clarification",
})

BATCH_ENRICHMENT_PHRASES = (
    "batches",
    "in batches",
    "batch mode",
    "by batch",
    "batch enrichment",
    "5 at a time",
    "five at a time",
    "use batches",
)

THEME_ENRICHMENT_PHRASES = (
    "by theme",
    "theme mode",
    "group by theme",
    "use theme",
    "use themes",
)

NEXT_BATCH_PHRASES = (
    "next batch",
    "continue batch",
    "enrich next",
    "next 5",
    "continue tasks",
    "more tasks",
)

NEXT_TICKET_BATCH_PHRASES = (
    "next ticket batch",
    "continue tickets",
    "next tickets",
    "more tickets",
    "enrich tickets",
)

WORKFLOW_CONTINUATION_PHRASES = (
    PLAN_GATE_PHRASES
    + TASK_GATE_PHRASES
    + SPRINT_GATE_PHRASES
    + TICKET_GATE_PHRASES
    + BATCH_ENRICHMENT_PHRASES
    + THEME_ENRICHMENT_PHRASES
    + NEXT_BATCH_PHRASES
    + NEXT_TICKET_BATCH_PHRASES
    + ("phase ", "first phase", "second phase", "third phase", "another epic", "different epic")
)


def wants_batch_enrichment(lower_input: str) -> bool:
    if _matches_any(lower_input, BATCH_ENRICHMENT_PHRASES):
        return True
    stripped = lower_input.strip()
    return stripped in ("batch", "batches")


def wants_theme_enrichment(lower_input: str) -> bool:
    if _matches_any(lower_input, THEME_ENRICHMENT_PHRASES):
        return True
    stripped = lower_input.strip()
    return stripped in ("theme", "themes")


def wants_next_task_batch(lower_input: str) -> bool:
    return _matches_any(lower_input, NEXT_BATCH_PHRASES)


def wants_next_ticket_batch(lower_input: str) -> bool:
    return _matches_any(lower_input, NEXT_TICKET_BATCH_PHRASES)


def wants_plan(lower_input: str) -> bool:
    return _matches_any(lower_input, PLAN_GATE_PHRASES)


def wants_tasks(lower_input: str) -> bool:
    return _matches_any(lower_input, TASK_GATE_PHRASES)


def wants_sprints(lower_input: str) -> bool:
    return _matches_any(lower_input, SPRINT_GATE_PHRASES)


def wants_tickets(lower_input: str) -> bool:
    return _matches_any(lower_input, TICKET_GATE_PHRASES)


def detect_mode_switch(lower_input: str) -> Optional[str]:
    for mode, phrases in MODE_SWITCH_PHRASES.items():
        if _matches_any(lower_input, phrases):
            return mode
    return None


def _is_tech_stack_switch(lower_input: str) -> bool:
    if detect_mode_switch(lower_input):
        return False
    if re.search(r"\bswitch\s+to\b", lower_input):
        return True
    if lower_input.rstrip().endswith("instead"):
        return True
    if re.search(r"\bchange\b.{0,40}\b(to|this|it)\b", lower_input):
        return True
    return False


def is_project_modification(lower_input: str, workflow_stage: str) -> bool:
    if workflow_stage in SKIP_MODIFICATION_STAGES:
        return False
    if _matches_any(lower_input, WORKFLOW_CONTINUATION_PHRASES):
        return False
    if _matches_any(lower_input, MODIFICATION_PHRASES):
        return True
    return _is_tech_stack_switch(lower_input)


def is_workflow_continuation(lower_input: str) -> bool:
    return _matches_any(lower_input, WORKFLOW_CONTINUATION_PHRASES)
