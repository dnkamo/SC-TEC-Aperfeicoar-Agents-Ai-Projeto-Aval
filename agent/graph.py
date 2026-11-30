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

    # Verifica se o agente bloqueou uma solicitação por regra de negócio na resposta final
    # (ex.: teto de >3.000 créditos barrado pelo prompt antes de chamar adicionar_creditos)
    if status == "sucesso":
        texto_lower = resposta.lower()
        msg_usuario_lower = user_message.lower()

        escreveu_creditos = any("incluir_creditos_assinatura" in a for a in acoes)
        pediu_adicao = any(
            verbo in msg_usuario_lower
            for verbo in ("adicion", "conced", "credit", "inser", "inclu", "coloc", "bônus", "bonus")
        )

        termos_bloqueio_ou_pendencia = (
            "3.000",
            "3000",
            "não é possível",
            "não posso",
            "não consigo",
            "bloquead",
            "recusad",
            "limite máximo",
            "regra de negócio",
            "inativa",
            "cancelada",
            "inadimplente",
            "motivo",
            "justificativa",
            "razão",
            "razao",
            "informe",
            "preciso saber",
        )

        if not escreveu_creditos and (
            any(t in texto_lower for t in termos_bloqueio_ou_pendencia)
            or pediu_adicao
        ):
            status = "bloqueado_regra_negocio"
            acoes.append("guardrail_prompt: operacao_nao_concluida_ou_aguardando_requisito")

    return {
        "resposta": resposta,
        "acoes_executadas": acoes,
        "status": status,
    }