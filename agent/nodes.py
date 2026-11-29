import json
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_groq import ChatGroq
from langgraph.prebuilt import ToolNode

from agent.config import API_KEY, LLM_MODEL
from agent.prompts import SYSTEM_PROMPT
from agent.tools import TOOLS_PERMITIDAS

MAX_INTERNAL_STEPS = 10


def _build_llm():
    llm = ChatGroq(
        api_key=API_KEY,
        model=LLM_MODEL,
        temperature=0.0,
    )
    return llm.bind_tools(TOOLS_PERMITIDAS)


llm_with_tools = _build_llm()


def agent_node(state: dict) -> dict:
    """Nó de raciocínio/LLM com proteção contra loop infinito via step_count."""
    current_steps = state.get("step_count", 0)
    if current_steps >= MAX_INTERNAL_STEPS:
        aviso = AIMessage(
            content=(
                "Encerrei o processamento por atingir o limite máximo de iterações operacionais. "
                "Por favor, reformule sua solicitação com mais detalhes."
            )
        )
        return {"messages": [aviso], "step_count": 1}

    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
    if state.get("validation_notes"):
        messages.append(SystemMessage(content=f"Nota de validação interna: {state['validation_notes']}"))

    response = llm_with_tools.invoke(messages)
    return {"messages": [response], "step_count": 1}


tools_node = ToolNode(TOOLS_PERMITIDAS)


def validate_rules_node(state: dict) -> dict:
    """Nó determinístico de validação de regras de negócio após execução de ferramentas."""
    last_message = state["messages"][-1]
    notes: list[str] = []

    if isinstance(last_message, ToolMessage):
        content_str = str(last_message.content)
        try:
            payload = json.loads(content_str) if content_str.strip().startswith(("{", "[")) else content_str
        except json.JSONDecodeError:
            payload = content_str

        # Verifica ambiguidade de múltiplas empresas retornadas
        if last_message.name == "buscar_empresas" and isinstance(payload, list) and len(payload) > 1:
            nomes = ", ".join(f"{e.get('nome_fantasia')} (ID {e.get('id')})" for e in payload)
            notes.append(
                f"REGRA DE DESAMBIGUAÇÃO ATIVADA: Múltiplas empresas encontradas ({nomes}). "
                "Não execute ações; peça ao usuário para escolher uma empresa."
            )

        # Verifica status de assinatura retornada
        if last_message.name == "consultar_assinaturas_empresa" and isinstance(payload, list):
            inativas = [a for a in payload if a.get("status") != "ATIVA"]
            if inativas and len(inativas) == len(payload):
                notes.append(
                    "REGRA DE NEGÓCIO ATIVADA: Nenhuma assinatura ATIVA encontrada para esta empresa. "
                    "Recuse qualquer inclusão de créditos de forma fundamentada."
                )

    return {
        "validation_notes": " | ".join(notes) if notes else None,
        "step_count": 1,
    }
