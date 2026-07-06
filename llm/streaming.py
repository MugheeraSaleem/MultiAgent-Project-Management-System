from llm.ollama_client import conversational_llm


def stream_response(prompt):

    full_response = ""

    for chunk in conversational_llm.stream(prompt):

        content = chunk.content

        full_response += content

    return full_response