from typing import Any
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langchain_core.messages import HumanMessage

from agent.nodes import MAX_INTERNAL_STEPS, agent_node, tools_node, validate_rules_node
from agent.state import AgentState

DEFAULT_RECURSION_LIMIT = 15


def route_after_agent(state: AgentState) -> str:
    """Aresta condicional: decide se executa ferramentas ou encerra no END."""
    if state.get("step_count", 0) >= MAX_INTERNAL_STEPS:
        return END

    last_message = state["messages"][-1]
    if getattr(last_message, "tool_calls", None):
        return "tools"
    return END


def create_graph():
    workflow = StateGraph(AgentState)

    # Nós com responsabilidades bem definidas
    workflow.add_node("agent", agent_node)
    workflow.add_node("tools", tools_node)
    workflow.add_node("validate_rules", validate_rules_node)

    # Fluxo e arestas condicionais
    workflow.add_edge(START, "agent")
    workflow.add_conditional_edges(
        "agent",
        route_after_agent,
        {
            "tools": "tools",
            END: END,
        },
    )
    workflow.add_edge("tools", "validate_rules")
    workflow.add_edge("validate_rules", "agent")

    memory = MemorySaver()
    return workflow.compile(checkpointer=memory)


agent_graph = create_graph()


def run_agent(
    user_message: str,
    thread_id: str,
    recursion_limit: int = DEFAULT_RECURSION_LIMIT,
) -> dict[str, Any]:
    """Executa o grafo com limite de recursão explícito e retorna dados auditáveis."""
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": recursion_limit,
    }
    
    # Reinicia flags por turno para evitar contaminação caso o mesmo thread_id seja usado
    initial_input = {
        "messages": [HumanMessage(content=user_message)],
        "acoes_executadas": [],
        "bloqueado": False,
        "erro": False,
    }
    
    result = agent_graph.invoke(initial_input, config=config)

    # 1. Resposta final
    resposta = result["messages"][-1].content

    # 2. Ações executadas (lê do estado ou extrai dos tool_calls do turno atual como fallback)
    acoes = list(result.get("acoes_executadas") or [])
    if not acoes:
        for msg in result["messages"]:
            if getattr(msg, "tool_calls", None):
                for tc in msg.tool_calls:
                    acoes.append(f"{tc['name']}({tc.get('args', {})})")

    # 3. Classificação determinística do status
    status_estado = result.get("status")
    if status_estado in ("sucesso", "bloqueado_regra_negocio", "erro"):
        status = status_estado
    elif result.get("erro") or result.get("has_error"):
        status = "erro"
    elif result.get("bloqueado") or result.get("rule_blocked") or result.get("bloqueado_regra_negocio"):
        status = "bloqueado_regra_negocio"
    else:
        status = "sucesso"

    return {
        "resposta": resposta,
        "acoes_executadas": acoes,
        "status": status,
    }