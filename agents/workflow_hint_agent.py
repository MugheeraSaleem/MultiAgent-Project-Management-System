"""Passthrough node when the router already set state['response']."""


def workflow_hint_agent(state):
    print("\n[DEBUG] WORKFLOW HINT (response already set by router)")
    return state
