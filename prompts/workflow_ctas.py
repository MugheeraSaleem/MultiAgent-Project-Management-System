"""
User-facing CTAs and command phrases aligned with agents/workflow_gates.py.
Keep assistant footers and system prompts in sync by importing from here.
"""

from utils.chunk_config import TASK_ENRICHMENT_BATCH_SIZE, TICKET_ENRICHMENT_BATCH_SIZE


CTA_DIVIDER = """
==================================================
NEXT STEP
==================================================
"""


WORKFLOW_USER_COMMANDS = f"""
WORKFLOW USER COMMANDS (use these exact phrases in assistant guidance):

1. After requirements:
   - generate plan | create plan | continue with plan

2. After project plan:
   - generate tasks | create tasks | break down tasks

3. After phase picker:
   - phase name, or phase 1 | first phase | the first phase

4. After task skeleton (Call 1):
   - batches | batch  → enrich {TASK_ENRICHMENT_BATCH_SIZE} tasks per call
   - theme | themes   → group by theme, then pick a theme

5. During batch task enrichment:
   - next batch | continue batch | more tasks

6. During theme task enrichment:
   - theme name, or theme 1 | theme 2

7. After all tasks enriched for an epic:
   - generate sprints for <epic name> | plan sprints

8. After sprints:
   - sprint name | sprint number | generate tickets for sprint <number/name>
   (creates ticket skeleton first)

9. After ticket skeleton:
   - next batch | continue tickets | more tickets
   (enriches up to {TICKET_ENRICHMENT_BATCH_SIZE} tickets per call)

10. Mode switch (any time):
   - switch to mvp mode | use enterprise mode | detailed mode

11. Other:
   - another epic | different epic
"""


def cta_after_clarification() -> str:
    return f"""{CTA_DIVIDER}
Please answer the clarification questions above in one message.

Then say: generate plan (or create plan) once requirements are extracted.
"""


def cta_after_requirements() -> str:
    return f"""{CTA_DIVIDER}
Requirements are ready.

Reply with:
  generate plan
  (also: create plan, continue with plan, start planning)
"""


def cta_after_plan() -> str:
    return f"""{CTA_DIVIDER}
Project plan is ready.

Reply with:
  generate tasks
  (also: create tasks, break down tasks)

Then select a phase for task skeleton (Call 1).
"""


def cta_pick_epic(first_epic_name: str = "Phase 1") -> str:
    return f"""{CTA_DIVIDER}
Select a phase for task skeleton (Call 1).

Reply with:
  - Full phase name, or
  - phase 1 | first phase | the first phase

Example: "{first_epic_name}"
"""


def cta_pick_epic_from_list(epic_list: str) -> str:
    return f"""{CTA_DIVIDER}
Select a phase for task skeleton (Call 1).

{epic_list}

Reply with phase name or: phase 1 | first phase
"""


def cta_after_task_skeleton() -> str:
    return f"""{CTA_DIVIDER}
Task skeleton (Call 1) is ready. Choose how to add full task detail:

  batches  — enrich {TASK_ENRICHMENT_BATCH_SIZE} tasks per call (then: next batch)
  theme    — group by theme, then pick a theme to enrich
"""


def cta_choose_enrichment_mode() -> str:
    return cta_after_task_skeleton()


def cta_after_task_themes(example_theme: str = "Infrastructure") -> str:
    return f"""{CTA_DIVIDER}
Themes are ready. Pick one to enrich.

Reply with:
  - Theme name (e.g. "{example_theme}"), or
  - theme 1 | theme 2
"""


def cta_task_batch_continue(remaining_count: int) -> str:
    return f"""{CTA_DIVIDER}
{remaining_count} task(s) still need enrichment.

Reply with:
  next batch
  (also: continue batch, more tasks, next 5)

Each batch enriches up to {TASK_ENRICHMENT_BATCH_SIZE} tasks.
"""


def cta_task_theme_continue(remaining_count: int) -> str:
    return f"""{CTA_DIVIDER}
{remaining_count} task(s) still need enrichment.

Reply with another theme name or theme 1 | theme 2.
"""


def cta_tasks_complete_for_epic(epic_name: str) -> str:
    return f"""{CTA_DIVIDER}
All tasks for "{epic_name}" are fully enriched.

Reply with:
  generate sprints for {epic_name}
  (also: plan sprints, generate sprints)

Or pick another epic: phase 2 | another epic
"""


def cta_tasks_complete_with_remaining(
    selected_epic: str,
    remaining_epics: str,
) -> str:
    return f"""{CTA_DIVIDER}
Tasks for "{selected_epic}" are complete.

Reply with:
  generate sprints for {selected_epic}

Remaining epics without tasks:
{remaining_epics}

Reply with an epic name or phase N for the next epic.
"""


def cta_pick_sprint(sprint_list: str, example_sprint: str = "Sprint 1") -> str:
    return f"""{CTA_DIVIDER}
Pick a sprint for ticket skeleton (Call 1).

{sprint_list}

Reply with the sprint name.
You can also say: generate tickets for {example_sprint}
Example: "{example_sprint}"
"""


def cta_sprints_generated(epic_name: str, example_sprint: str = "Sprint 1") -> str:
    return f"""{CTA_DIVIDER}
Sprints are ready for "{epic_name}".

Reply with the sprint name to start ticket skeleton (Call 1).
You can also say: generate tickets for {example_sprint}
Example: "{example_sprint}"
"""


def cta_after_ticket_skeleton() -> str:
    return f"""{CTA_DIVIDER}
Ticket skeleton (Call 1) is ready.

Reply with:
  next batch
  (also: continue tickets, more tickets, enrich tickets)

Each batch adds full detail for up to {TICKET_ENRICHMENT_BATCH_SIZE} tickets.
"""


def cta_ticket_batch_continue(remaining_count: int) -> str:
    return f"""{CTA_DIVIDER}
{remaining_count} ticket(s) still need enrichment.

Reply with:
  next batch
  (also: continue tickets, more tickets)
"""


def cta_tickets_complete_for_sprint(
    sprint_name: str,
    remaining_sprints: str = "",
) -> str:
    base = f"""{CTA_DIVIDER}
All tickets for sprint "{sprint_name}" are fully enriched.
"""
    if remaining_sprints:
        base += f"""
Remaining sprints without tickets:
{remaining_sprints}

Reply with the next sprint name.
"""
    else:
        base += """
All sprints in this epic have tickets. Say another epic for a different epic.
"""
    return base


def cta_pick_epic_for_sprints(epic_list: str) -> str:
    return f"""{CTA_DIVIDER}
Pick an epic for sprint planning.

{epic_list}

Reply with epic name or: phase 1 | first phase
Then: generate sprints for <epic name>
"""


def cta_sprints_blocked_not_enriched(epic_name: str) -> str:
    return f"""{CTA_DIVIDER}
Tasks for "{epic_name}" are not fully enriched yet.

Finish with:
  next batch  (batch mode), or
  theme name / theme N  (theme mode)

Then use: generate sprints for {epic_name}
"""
