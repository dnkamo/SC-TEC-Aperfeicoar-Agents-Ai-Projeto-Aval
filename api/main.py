import uuid
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from langgraph.errors import GraphRecursionError

from agent.graph import DEFAULT_RECURSION_LIMIT, run_agent

app = FastAPI(
    title="Assistente Operacional de CS B2B - API do Agente",
    description="API conversacional baseada em LangGraph para consulta de clientes/assinaturas e inclusão segura de créditos.",
    version="1.0.0",
)


class ChatRequest(BaseModel):
    message: str = Field(
        ...,
        min_length=1,
        description="Mensagem ou solicitação do analista de Customer Success.",
        examples=["Quais empresas estão cadastradas na base?"],
    )
    thread_id: str | None = Field(
        default=None,
        description="Identificador da sessão/conversa para manter memória multi-turno. Se omitido, será gerado automaticamente.",
        examples=["sessao-cs-001"],
    )


class ChatResponse(BaseModel):
    thread_id: str = Field(..., description="Identificador da conversa utilizado nesta interação.")
    response: str = Field(..., description="Resposta gerada pelo Assistente Operacional de CS.")


@app.get("/health", tags=["Operação"])
def health_check() -> dict:
    return {"status": "ok", "service": "cs-b2b-agent"}


@app.post("/chat", response_model=ChatResponse, tags=["Agente"])
def chat_endpoint(payload: ChatRequest) -> ChatResponse:
    session_id = (payload.thread_id or "").strip() or str(uuid.uuid4())
    try:
        answer = run_agent(
            user_message=payload.message,
            thread_id=session_id,
            recursion_limit=DEFAULT_RECURSION_LIMIT,
        )
        return ChatResponse(thread_id=session_id, response=answer)
    except GraphRecursionError:
        raise HTTPException(
            status_code=422,
            detail="Limite máximo de iterações atingido durante o processamento. Reformule a solicitação com mais detalhes.",
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Erro interno ao processar a solicitação no agente: {exc}",
        )
