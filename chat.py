"""Run the interactive CLI agentic chat workflow."""

from graph.workflow import app
from utils.message_helpers import ensure_user_message


def main() -> None:
    print("AI Workforce Agent Started")
    print("Type 'exit' to quit.")

    state: dict[str, object] = {}
    config = {"configurable": {"thread_id": "cli-session"}}
    while True:
        try:
            user_input = input("You: ").strip()
        except EOFError:
            print()
            break

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            break

        state["user_input"] = user_input
        ensure_user_message(state, user_input)
        state = app.invoke(state, config=config)
        messages = state.get("messages", []) if isinstance(state, dict) else []
        if messages:
            last_message = messages[-1]
            if isinstance(last_message, dict) and last_message.get("role") == "assistant":
                print(f"Assistant: {last_message.get('content', '')}")


if __name__ == "__main__":
    main()
