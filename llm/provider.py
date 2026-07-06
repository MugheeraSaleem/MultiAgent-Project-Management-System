import os

from dotenv import load_dotenv

from langchain_anthropic import ChatAnthropic


load_dotenv()


# ---------------------------------------------------------------------------
# Model routing policy
# ---------------------------------------------------------------------------
# Sonnet — planning, architecture, complex reasoning (lower volume, higher quality)
#   e.g. project plan, requirements extraction, sprint planning
#
# Haiku — bulk / high-token structured output (lists, skeletons, batch enrichment)
#   e.g. epic lists, task skeletons, task/ticket enrichment batches
#
# Swap to DeepSeek later by changing the ChatAnthropic bindings below.
# ---------------------------------------------------------------------------

_SONNET = "claude-sonnet-4-6"
_HAIKU = "claude-haiku-4-5-20251001"

_CACHE = {"type": "ephemeral"}


# --- Sonnet (planning & complex) -------------------------------------------

planning_conversational_llm = ChatAnthropic(
    model=_SONNET,
    temperature=0,
    cache_control=_CACHE,
)

planning_structured_llm = ChatAnthropic(
    model=_SONNET,
    temperature=0,
    cache_control=_CACHE,
)

# --- Haiku (bulk & high-token) ---------------------------------------------

bulk_conversational_llm = ChatAnthropic(
    model=_HAIKU,
    temperature=0,
    cache_control=_CACHE,
)

bulk_structured_llm = ChatAnthropic(
    model=_HAIKU,
    temperature=0,
    cache_control=_CACHE,
)

# --- Haiku (lightweight routing / chat) --------------------------------------

routing_structured_llm = bulk_structured_llm

chat_conversational_llm = bulk_conversational_llm

# --- Backward-compatible aliases (deprecated names) --------------------------

conversational_llm = planning_conversational_llm
structured_llm = planning_structured_llm
haiku_conversational_llm = bulk_conversational_llm
haiku_structured_llm = bulk_structured_llm
