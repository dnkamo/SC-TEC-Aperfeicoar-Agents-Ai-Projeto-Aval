import uuid
from typing import Literal

from fastapi import FastAPI
from langgraph.errors import GraphRecursionError
from pydantic import BaseModel, Field

from agent.graph import DEFAULT_RECURSION_LIMIT, run_agent

app = FastAPI(
    title="Agente CS - Gestão de Créditos SaaS",
    description="Microserviço de suporte ao analista de Customer Success com guardrails de negócio.",
    version="1.0.0",
)


class ExecutarRequest(BaseModel):
    mensagem: str = Field(
        ...,
        min_length=1,
        description="Solicitação do analista de CS em linguagem natural.",
        examples=["Adicione 1500 créditos para a empresa Tech Soluções"],
    )
    thread_id: str | None = Field(
        default=None,
        description="Identificador opcional da sessão. Se omitido, um novo UUID é gerado.",
    )


class ExecutarResponse(BaseModel):
    resposta: str = Field(
        ...,
        description="Mensagem final humanizada ao analista de CS.",
    )
    acoes_executadas: list[str] = Field(
        default_factory=list,
        description="Lista auditável das tools chamadas e decisões tomadas.",
    )
    status: Literal["sucesso", "bloqueado_regra_negocio", "erro"] = Field(
        ...,
        description="Indicador claro do desfecho da execução.",
    )
    thread_id: str = Field(
        ...,
        description="Identificador da thread utilizada na execução.",
    )


@app.get("/health", tags=["Monitoramento"])
def health_check() -> dict[str, str]:
    """Verificação rápida de disponibilidade do serviço."""
    return {"status": "ok"}


@app.post("/agente/executar", response_model=ExecutarResponse, tags=["Agente"])
def executar_agente(payload: ExecutarRequest) -> ExecutarResponse:
    """Executa o fluxo do agente LangGraph com validação de regras de negócio."""
    thread_id = (payload.thread_id or "").strip() or str(uuid.uuid4())

    try:
        resultado = run_agent(
            user_message=payload.mensagem,
            thread_id=thread_id,
            recursion_limit=DEFAULT_RECURSION_LIMIT,
        )
        return ExecutarResponse(
            resposta=resultado["resposta"],
            acoes_executadas=resultado["acoes_executadas"],
            status=resultado["status"],
            thread_id=thread_id,
        )

    except GraphRecursionError:
        return ExecutarResponse(
            resposta="A solicitação excedeu o limite máximo de passos permitidos e foi interrompida por segurança.",
            acoes_executadas=["limite_recursao_atingido"],
            status="erro",
            thread_id=thread_id,
        )
    except Exception as exc:
        return ExecutarResponse(
            resposta=f"Ocorreu uma falha técnica ao processar a solicitação: {str(exc)}",
            acoes_executadas=[],
            status="erro",
            thread_id=thread_id,
        )
