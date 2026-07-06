from typing import Any, Dict


SUMMARY_TURN_INTERVAL = 8
SUMMARY_MESSAGE_CHAR_THRESHOLD = 12000


def request_context_summary(state: Dict[str, Any], reason: str) -> None:
    state["force_context_summary"] = True
    state["context_summary_reason"] = reason


def _recent_message_chars(state: Dict[str, Any], limit: int = 12) -> int:
    messages = state.get("messages", []) or []
    recent_messages = messages[-limit:]
    return sum(len(str(message.get("content", ""))) for message in recent_messages)


def should_summarize_context(state: Dict[str, Any]) -> bool:
    if state.get("force_context_summary"):
        return True

    turns_since_summary = state.get("turns_since_context_summary", 0) or 0
    if turns_since_summary >= SUMMARY_TURN_INTERVAL:
        return True

    return _recent_message_chars(state) >= SUMMARY_MESSAGE_CHAR_THRESHOLD


def context_summarization_gate(state: Dict[str, Any]) -> Dict[str, Any]:
    should_summarize = should_summarize_context(state)
    state["should_summarize_context"] = should_summarize

    if should_summarize:
        print(
            "\n[DEBUG] CONTEXT SUMMARY GATE: summarization enabled "
            f"({state.get('context_summary_reason', 'threshold')})"
        )
    else:
        state["turns_since_context_summary"] = (
            state.get("turns_since_context_summary", 0) or 0
        ) + 1
        state["context_summary_reason"] = None
        print("\n[DEBUG] CONTEXT SUMMARY GATE: skipped")

    return state
