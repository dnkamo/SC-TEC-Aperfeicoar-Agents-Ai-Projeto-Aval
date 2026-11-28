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
        description="Quantidade positiva (maior que zero) de créditos de API a serem adicionados.",
    )
    motivo: str = Field(
        ...,
        min_length=3,
        description="Justificativa clara e objetiva (mínimo 3 caracteres) para a inclusão dos créditos.",
    )
