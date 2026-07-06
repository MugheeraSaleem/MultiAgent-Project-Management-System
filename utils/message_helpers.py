from typing import Dict, List, Any


def get_messages(state: Dict[str, Any]) -> List[Dict[str, str]]:
    return state.get("messages", [])


def ensure_user_message(state: Dict[str, Any], user_input: str) -> None:
    """Append user message once per turn (skip if router already added it)."""
    if not user_input.strip():
        return
    messages = get_messages(state)
    if (
        messages
        and messages[-1].get("role") == "user"
        and messages[-1].get("content") == user_input
    ):
        return
    messages.append({"role": "user", "content": user_input})
    state["messages"] = messages


def append_assistant_message(state: Dict[str, Any], content: str) -> None:
    messages = get_messages(state)
    messages.append({"role": "assistant", "content": content})
    state["messages"] = messages


def append_turn(state: Dict[str, Any], user_input: str, assistant_content: str) -> None:
    ensure_user_message(state, user_input)
    append_assistant_message(state, assistant_content)
