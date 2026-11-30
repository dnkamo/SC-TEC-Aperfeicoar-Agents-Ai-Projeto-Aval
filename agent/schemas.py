from pydantic import BaseModel, Field


class BuscarEmpresasInput(BaseModel):
    nome: str | None = Field(
        default=None,
        description=(
            "Nome fantasia (ou parte do nome) da empresa cliente para filtrar. "
            "Deixe vazio (None) apenas se precisar listar todas as empresas."
        ),
    )


class ConsultarAssinaturasInput(BaseModel):
    empresa_id: int = Field(
        ...,
        gt=0,
        description="ID numérico inteiro e positivo da empresa obtido na consulta de empresas.",
    )


class IncluirCreditosInput(BaseModel):
    assinatura_id: int = Field(
        ...,
        gt=0,
        description="ID numérico inteiro e positivo da assinatura que receberá os créditos.",
    )
    quantidade: int = Field(
        ...,
        gt=0,
        le=3000,
        description="Quantidade positiva de créditos extras (entre 1 e o limite máximo de 3.000 por operação).",
    )
    motivo: str = Field(
        ...,
        min_length=3,
        description="Justificativa clara e objetiva (mínimo 3 caracteres) para auditoria da inclusão.",
    )
