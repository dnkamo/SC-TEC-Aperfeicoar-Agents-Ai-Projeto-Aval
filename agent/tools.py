import os
import unicodedata
from typing import Any

import httpx
from langchain_core.tools import tool
from rapidfuzz import fuzz

from agent.config import (
    SAAS_API_BASE_URL,
    HTTP_TIMEOUT,
)
from agent.schemas import (
    BuscarEmpresasInput,
    ConsultarAssinaturasInput,
    IncluirCreditosInput,
)

MAX_CREDITOS_OPERACAO = int(os.getenv("MAX_CREDITOS_OPERACAO", "3000"))
FUZZY_SCORE_THRESHOLD = int(os.getenv("FUZZY_SCORE_THRESHOLD", "70"))

def _normalizar_texto(texto: str) -> str:
    """Remove acentos, espaços extras e converte para minúsculas para comparação fuzzy."""
    nfkd = unicodedata.normalize("NFKD", texto or "")
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return " ".join(sem_acento.lower().strip().split())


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


@tool("buscar_empresas", args_schema=BuscarEmpresasInput)
def buscar_empresas(nome: str | None = None, cnpj: str | None = None) -> list[dict[str, Any]]:
    """Busca empresas por nome (com correspondência aproximada/parcial) ou CNPJ exato."""
    termo_nome = (nome or "").strip()
    termo_cnpj = (cnpj or "").strip()

    if not termo_nome and not termo_cnpj:
        return [{"erro": "Informe ao menos o nome ou o CNPJ da empresa para realizar a busca."}]

    try:
        with httpx.Client(base_url=SAAS_API_BASE_URL, timeout=HTTP_TIMEOUT) as client:
            params: dict[str, Any] = {}
            if termo_nome:
                params["nome"] = termo_nome
            if termo_cnpj:
                params["cnpj"] = termo_cnpj

            resp = client.get("/empresas", params=params)
            resp.raise_for_status()
            empresas = resp.json()

            # Fallback: se a API filtrou com acento/exato e voltou vazio, busca todas para rodar RapidFuzz
            if not empresas and termo_nome and not termo_cnpj:
                resp_todas = client.get("/empresas")
                resp_todas.raise_for_status()
                empresas = resp_todas.json()

    except httpx.TimeoutException:
        return [{"erro": f"Timeout ({HTTP_TIMEOUT}s) ao buscar empresas na API SaaS."}]
    except httpx.HTTPStatusError as exc:
        return [{"erro": f"Erro HTTP {exc.response.status_code} ao buscar empresas."}]
    except httpx.RequestError as exc:
        return [{"erro": f"Falha de conexão com a API SaaS: {exc}"}]

    if not empresas:
        return [{"aviso": f"Nenhuma empresa encontrada para '{termo_nome or termo_cnpj}'."}]

    if termo_nome:
        termo_norm = _normalizar_texto(termo_nome)
        ranqueadas: list[tuple[float, dict[str, Any]]] = []

        for emp in empresas:
            nome_emp = emp.get("nome_fantasia") or emp.get("razao_social") or ""
            nome_norm = _normalizar_texto(nome_emp)

            score_w = fuzz.WRatio(termo_norm, nome_norm)
            score_p = fuzz.partial_ratio(termo_norm, nome_norm) if len(termo_norm) >= 4 else 0.0
            score = max(score_w, score_p)

            if score >= FUZZY_SCORE_THRESHOLD:
                ranqueadas.append((score, emp))

        ranqueadas.sort(key=lambda item: item[0], reverse=True)
        empresas = [emp for _, emp in ranqueadas]

        if not empresas:
            return [{"aviso": f"Nenhuma empresa semelhante a '{termo_nome}' foi encontrada."}]

    return empresas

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
