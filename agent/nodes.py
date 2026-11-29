from langchain_core.messages import SystemMessage
from langchain_groq import ChatGroq
from langgraph.prebuilt import ToolNode

from agent.config import API_KEY, LLM_MODEL
from agent.prompts import SYSTEM_PROMPT
from agent.tools import TOOLS_PERMITIDAS


def _build_llm():
    llm = ChatGroq(
        api_key=API_KEY,
        model=LLM_MODEL,
        temperature=0.0,
    )
    return llm.bind_tools(TOOLS_PERMITIDAS)


llm_with_tools = _build_llm()


def agent_node(state: dict) -> dict:
    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}


tools_node = ToolNode(TOOLS_PERMITIDAS)
