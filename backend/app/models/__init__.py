"""Importar todos os modelos aqui garante que o metadata (e o Alembic) enxerguem todas as tabelas."""

from app.models.aluno import Aluno, MembroEquipe
from app.models.auditoria import RegistroAuditoria
from app.models.base import Base
from app.models.enums import Faixa, OrigemEnvio, Papel, SituacaoSala, StatusSubmissao, TipoInfracao
from app.models.professor import Professor
from app.models.questao import CasoTeste, Questao
from app.models.rascunho import RascunhoCodigo
from app.models.sala import Sala, SalaQuestao
from app.models.submissao import Infracao, Submissao

__all__ = [
    "Aluno",
    "Base",
    "CasoTeste",
    "Faixa",
    "Infracao",
    "MembroEquipe",
    "OrigemEnvio",
    "Papel",
    "Professor",
    "Questao",
    "RegistroAuditoria",
    "RascunhoCodigo",
    "Sala",
    "SalaQuestao",
    "SituacaoSala",
    "StatusSubmissao",
    "Submissao",
    "TipoInfracao",
]
