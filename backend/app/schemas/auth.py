from pydantic import BaseModel, Field, field_validator


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    senha: str = Field(min_length=1, max_length=256)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AlterarSenhaIn(BaseModel):
    senha_atual: str = Field(min_length=1, max_length=256)
    nova_senha: str = Field(min_length=12, max_length=256)


class ResponsavelOut(BaseModel):
    id: int
    nome: str


class ProfessorOut(BaseModel):
    id: int
    nome: str
    email: str
    papel: str  # admin | professor | monitor
    # Em nome de quem pode criar salas/questões (o front mostra um seletor se houver mais de um).
    responsaveis: list[ResponsavelOut]
    # Para monitores: os professores que auxilia (mostrado no perfil).
    auxilia: list[ResponsavelOut] = []


class PerfilIn(BaseModel):
    """O próprio usuário altera nome e/ou e-mail. Trocar o e-mail (que é o login) exige a senha atual."""

    nome: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    senha_atual: str | None = Field(default=None, min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _minusculo(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else v

    @field_validator("nome")
    @classmethod
    def _aparar(cls, v: str | None) -> str | None:
        return v.strip() if v else v
