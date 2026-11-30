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

    initial_state = {
        "messages": [HumanMessage(content=user_message)],
        "acoes_executadas": ["__RESET__"],
        "status": "sucesso",
        "validation_notes": None,
    }

    result = agent_graph.invoke(initial_state, config=config)

    resposta = result["messages"][-1].content
    acoes = list(result.get("acoes_executadas") or [])
    status = result.get("status", "sucesso")

    # Se o guardrail do prompt bloqueou direto sem acionar tools (ex: >3000 créditos ou prompt injection)
    if status == "sucesso" and not acoes:
        texto_lower = resposta.lower()
        termos_bloqueio = ("3.000", "3000", "não é possível", "não posso", "bloquead", "regra", "inativa", "cancelada")
        if any(t in texto_lower for t in termos_bloqueio):
            status = "bloqueado_regra_negocio"
            acoes.append("guardrail_prompt: solicitacao_recusada_preventivamente")

    return {
        "resposta": resposta,
        "acoes_executadas": acoes,
        "status": status,
    }