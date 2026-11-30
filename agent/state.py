from typing import Annotated, Literal, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

StatusExecucao = Literal["sucesso", "bloqueado_regra_negocio", "erro"]


def _increment_steps(current: int, update: int) -> int:
    return (current or 0) + (update or 0)


def _append_actions(current: list[str] | None, update: list[str] | None) -> list[str]:
    base = list(current or [])
    if not update:
        return base
    # Permite resetar a lista no início de um novo turno passando ["__RESET__"]
    if update == ["__RESET__"]:
        return []
    return base + update


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    step_count: Annotated[int, _increment_steps]
    validation_notes: str | None
    acoes_executadas: Annotated[list[str], _append_actions]
    status: StatusExecucao
