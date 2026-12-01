from datetime import datetime

from pydantic import BaseModel


class RegistroAuditoriaOut(BaseModel):
    id: int
    criado_em: datetime
    usuario_id: int | None
    usuario_nome: str
    papel: str | None
    acao: str
    descricao: str
    sala_id: int | None
    sala_nome: str | None = None
    alvo_tipo: str | None
    alvo_id: int | None
    detalhes: dict | None
    ip: str | None


class PaginaAuditoriaOut(BaseModel):
    registros: list[RegistroAuditoriaOut]
    # Passe como ?antes_de= para buscar a próxima página (mais antigos). null = acabou.
    proximo: int | None


class RegistroLogOut(BaseModel):
    id: int
    quando: datetime
    nivel: str
    origem: str
    mensagem: str
    excecao: str | None


class PaginaLogsOut(BaseModel):
    registros: list[RegistroLogOut]
    proximo: int | None
