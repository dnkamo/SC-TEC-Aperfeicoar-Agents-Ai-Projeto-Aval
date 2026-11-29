from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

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


def run_agent(user_message: str, thread_id: str, recursion_limit: int = DEFAULT_RECURSION_LIMIT) -> str:
    """Executa o grafo com limite de recursão explícito e persistência de thread."""
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": recursion_limit,
    }
    result = agent_graph.invoke(
        {"messages": [("user", user_message)]},
        config=config,
    )
    return result["messages"][-1].content
