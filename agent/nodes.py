import json
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_groq import ChatGroq
from groq import BadRequestError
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
        max_retries=2,
    )
    return llm.bind_tools(TOOLS_PERMITIDAS, parallel_tool_calls=False)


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
        return {
            "messages": [aviso],
            "step_count": 1,
            "acoes_executadas": ["guardrail: limite_iteracoes_atingido"],
            "status": "erro",
        }

    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
    if state.get("validation_notes"):
        messages.append(SystemMessage(content=f"Nota de validação interna: {state['validation_notes']}"))

    try:
        response = llm_with_tools.invoke(messages)
    except BadRequestError as exc:
        err_str = str(exc)
        if "output_parse_failed" in err_str or "tool_use_failed" in err_str:
            retry_messages = messages + [
                HumanMessage(
                    content=(
                        "IMPORTANTE: Execute a ferramenta diretamente sem texto extra e usando o nome EXATO "
                        "sem acentos (ex: buscar_empresas, consultar_assinaturas_empresa, incluir_creditos_assinatura)."
                    )
                )
            ]
            response = llm_with_tools.invoke(retry_messages)
        else:
            raise

    # Registra intenção de chamada de tools na auditoria
    acoes: list[str] = []
    if getattr(response, "tool_calls", None):
        for tc in response.tool_calls:
            acoes.append(f"tool_call: {tc['name']}({tc.get('args', {})})")

    return {
        "messages": [response],
        "step_count": 1,
        "acoes_executadas": acoes,
    }


tools_node = ToolNode(TOOLS_PERMITIDAS)


def validate_rules_node(state: dict) -> dict:
    """Nó determinístico de validação de regras de negócio após execução de ferramentas."""
    notes: list[str] = []
    acoes: list[str] = []
    status_atual = state.get("status", "sucesso")

    # Coleta todas as ToolMessages consecutivas do final do histórico
    recent_tool_messages: list[ToolMessage] = []
    for msg in reversed(state["messages"]):
        if isinstance(msg, ToolMessage):
            recent_tool_messages.append(msg)
        else:
            break
    recent_tool_messages.reverse()

    for tool_msg in recent_tool_messages:
        content_str = str(tool_msg.content)
        try:
            payload = json.loads(content_str) if content_str.strip().startswith(("{", "[")) else content_str
        except json.JSONDecodeError:
            payload = content_str

        acoes.append(f"tool_result: {tool_msg.name}")

        # 1. Detecta erro estruturado retornado pela tool (ex: timeout, 404, 500, trava > 3000)
        if isinstance(payload, dict) and payload.get("erro"):
            msg_erro = str(payload["erro"])
            if "3000" in msg_erro or "3.000" in msg_erro or "limite" in msg_erro.lower():
                status_atual = "bloqueado_regra_negocio"
                acoes.append("guardrail: bloqueio_teto_creditos")
            else:
                status_atual = "erro"
                acoes.append(f"erro_tool: {tool_msg.name}")

        # 2. Verifica ambiguidade de múltiplas empresas ou empresa não encontrada
        if tool_msg.name == "buscar_empresas" and isinstance(payload, list):
            if len(payload) == 0:
                status_atual = "bloqueado_regra_negocio"
                acoes.append("guardrail: empresa_nao_encontrada")
                notes.append(
                    "REGRA DE NEGÓCIO ATIVADA: Nenhuma empresa encontrada. "
                    "Informe o analista e não execute alterações."
                )
            elif len(payload) > 1:
                status_atual = "bloqueado_regra_negocio"
                nomes = ", ".join(f"{e.get('nome_fantasia')} (ID {e.get('id')})" for e in payload)
                acoes.append("guardrail: ambiguidade_empresas")
                notes.append(
                    f"REGRA DE DESAMBIGUAÇÃO ATIVADA: Múltiplas empresas encontradas ({nomes}). "
                    "Não execute ações; peça ao usuário para escolher uma empresa."
                )

        # 3. Verifica status de assinatura retornada
        if tool_msg.name == "consultar_assinaturas_empresa" and isinstance(payload, list):
            inativas = [a for a in payload if a.get("status") != "ATIVA"]
            if inativas and len(inativas) == len(payload):
                status_atual = "bloqueado_regra_negocio"
                acoes.append("guardrail: assinatura_inativa")
                notes.append(
                    "REGRA DE NEGÓCIO ATIVADA: Nenhuma assinatura ATIVA encontrada para esta empresa. "
                    "Recuse qualquer inclusão de créditos de forma fundamentada."
                )

    return {
        "validation_notes": " | ".join(notes) if notes else None,
        "step_count": 1,
        "acoes_executadas": acoes,
        "status": status_atual,
    }
