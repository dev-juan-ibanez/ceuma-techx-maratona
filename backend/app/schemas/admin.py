from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import Papel


class ProfessorRef(BaseModel):
    id: int
    nome: str


class UsuarioOut(BaseModel):
    id: int
    nome: str
    email: str
    papel: Papel
    ativo: bool
    professores: list[ProfessorRef]  # para monitores: quem ele auxilia
    total_salas: int
    total_questoes: int
    criado_em: datetime


class UsuarioIn(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    papel: Papel
    # Vazio = o sistema gera uma senha temporária (mostrada UMA vez ao admin).
    senha: str | None = Field(default=None, min_length=12, max_length=256)

    @field_validator("email")
    @classmethod
    def _minusculo(cls, v: str) -> str:
        return v.strip().lower()


class UsuarioPatch(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=120)
    papel: Papel | None = None
    ativo: bool | None = None


class UsuarioCriadoOut(BaseModel):
    usuario: UsuarioOut
    senha_temporaria: str | None  # só quando gerada pelo sistema


class SenhaTemporariaOut(BaseModel):
    senha_temporaria: str


class VinculosIn(BaseModel):
    professor_ids: list[int] = Field(max_length=100)
