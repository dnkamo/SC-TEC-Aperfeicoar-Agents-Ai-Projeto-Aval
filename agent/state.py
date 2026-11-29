from typing import Annotated, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

def _increment_steps(current: int, update: int) -> int:
    return (current or 0) + (update or 0)

class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    step_count: Annotated[int, _increment_steps]
    validation_notes: str | None
