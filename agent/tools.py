import httpx
from langchain_core.tools import tool
from agent.config import HTTP_TIMEOUT, SAAS_API_BASE_URL
from agent.schemas import (
    BuscarEmpresasInput,
    ConsultarAssinaturasInput,
    IncluirCreditosInput,
)


def _formatar_erro_http(response: httpx.Response) -> dict:
    try:
        detalhe = response.json().get("detail", response.text)
    except Exception:
        detalhe = response.text
    return {
        "erro": True,
        "status_code": response.status_code,
        "mensagem": detalhe,
    }


@tool(args_schema=BuscarEmpresasInput)
def buscar_empresas(nome: str | None = None) -> list[dict] | dict:
    """Busca empresas clientes cadastradas no SaaS, com filtro opcional pelo nome fantasia."""
    params = {"nome": nome.strip()} if nome and nome.strip() else {}
    try:
        with httpx.Client(base_url=SAAS_API_BASE_URL, timeout=HTTP_TIMEOUT) as client:
            response = client.get("/empresas", params=params)
            if response.is_success:
                empresas = response.json()
                if not empresas:
                    return {"empresas": [], "mensagem": "Nenhuma empresa encontrada com esse critério."}
                return empresas
            return _formatar_erro_http(response)
    except httpx.RequestError as exc:
        return {"erro": True, "mensagem": f"Falha de comunicação com a API SaaS: {exc}"}


@tool(args_schema=ConsultarAssinaturasInput)
def consultar_assinaturas_empresa(empresa_id: int) -> list[dict] | dict:
    """Consulta todas as assinaturas vinculadas a uma empresa específica pelo seu empresa_id."""
    try:
        with httpx.Client(base_url=SAAS_API_BASE_URL, timeout=HTTP_TIMEOUT) as client:
            response = client.get(f"/assinaturas/{empresa_id}")
            if response.is_success:
                return response.json()
            return _formatar_erro_http(response)
    except httpx.RequestError as exc:
        return {"erro": True, "mensagem": f"Falha de comunicação com a API SaaS: {exc}"}


@tool(args_schema=IncluirCreditosInput)
def incluir_creditos_assinatura(assinatura_id: int, quantidade: int, motivo: str) -> dict:
    """Inclui créditos de API em uma assinatura ATIVA e registra automaticamente o log de auditoria."""
    payload = {
        "quantidade": quantidade,
        "motivo": motivo.strip(),
    }
    try:
        with httpx.Client(base_url=SAAS_API_BASE_URL, timeout=HTTP_TIMEOUT) as client:
            response = client.post(f"/assinaturas/{assinatura_id}/creditos", json=payload)
            if response.is_success:
                return {
                    "sucesso": True,
                    "assinatura_atualizada": response.json(),
                }
            return _formatar_erro_http(response)
    except httpx.RequestError as exc:
        return {"erro": True, "mensagem": f"Falha de comunicação com a API SaaS: {exc}"}


TOOLS_PERMITIDAS = [
    buscar_empresas,
    consultar_assinaturas_empresa,
    incluir_creditos_assinatura,
]
