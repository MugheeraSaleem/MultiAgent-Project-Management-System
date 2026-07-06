from langchain_ollama import ChatOllama

conversational_llm = ChatOllama(
    model="llama3.2:3b",
    temperature=0
)


structured_llm = ChatOllama(
    model="llama3.2:3b",
    temperature=0,
    format="json"
)