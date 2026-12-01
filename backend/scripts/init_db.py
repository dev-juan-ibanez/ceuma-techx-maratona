"""Aplica as migrações (alembic upgrade head) e, com --demo, cria professor, 10 questões e uma sala aberta.

Uso (a partir de backend/):  python -m scripts.init_db [--demo]
"""

import sys
from datetime import timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select

from app.core.security import gerar_codigo_sala, hash_senha
from app.db.session import SessionLocal
from app.models import Aluno, CasoTeste, Papel, Professor, Questao, Sala, SalaQuestao, SituacaoSala
from app.models.base import agora_utc
from scripts.questao_padrao import TITULO_BOAS_VINDAS
from scripts.questoes_demo import QUESTOES, TEMAS_DEMO

EMAIL_DEMO = "prof@demo.local"
SENHA_DEMO = "troque-esta-senha"
NOME_SALA_DEMO = "Maratona Demo"
DURACAO_DEMO_MIN = 180


def criar_demo() -> None:
    """Idempotente: pode rodar a cada boot do container sem duplicar nada.

    - cria o professor demo (se não existir);
    - cria as 10 questões de scripts/questoes_demo.py que ainda não existirem (por título);
    - garante uma sala "Maratona Demo" aberta com as 10 questões (ver regras abaixo).
    """
    with SessionLocal() as db:
        prof = db.scalar(select(Professor).where(Professor.email == EMAIL_DEMO))
        if prof is None:
            prof = Professor(nome="Professor Demo", email=EMAIL_DEMO, senha_hash=hash_senha(SENHA_DEMO))
            db.add(prof)
            db.flush()
        # Admin e monitor de demonstração (mesma senha). Em produção: SEED_DEMO=false.
        if db.scalar(select(Professor).where(Professor.email == "admin@demo.local")) is None:
            db.add(
                Professor(
                    nome="Admin Demo", email="admin@demo.local", senha_hash=hash_senha(SENHA_DEMO), papel=Papel.ADMIN
                )
            )
        if db.scalar(select(Professor).where(Professor.email == "monitor@demo.local")) is None:
            monitor = Professor(
                nome="Monitor Demo", email="monitor@demo.local", senha_hash=hash_senha(SENHA_DEMO), papel=Papel.MONITOR
            )
            monitor.professores_auxiliados = [prof]
            db.add(monitor)
        db.flush()

        existentes = {q.titulo: q for q in db.scalars(select(Questao).where(Questao.professor_id == prof.id))}
        questoes = []
        for dados in QUESTOES:
            q = existentes.get(dados["titulo"])
            if q is None and dados["titulo"] == TITULO_BOAS_VINDAS:  # a padrão pode ser de outro dono
                q = db.scalar(select(Questao).where(Questao.titulo == TITULO_BOAS_VINDAS).order_by(Questao.id))
            if q is not None and not q.temas:  # bancos antigos: classifica as de demonstração
                q.nivel, q.temas = "facil", TEMAS_DEMO.get(dados["titulo"], [])
            if q is None:
                q = Questao(
                    professor_id=prof.id,
                    titulo=dados["titulo"],
                    nivel="facil",
                    temas=TEMAS_DEMO.get(dados["titulo"], []),
                    descricao=dados["descricao"],
                    formato_entrada=dados["formato_entrada"],
                    formato_saida=dados["formato_saida"],
                    limite_tempo_ms=1000,
                    limite_memoria_mb=128,
                    casos=[
                        CasoTeste(entrada=e, saida_esperada=s, eh_exemplo=ex, ordem=i)
                        for i, (e, s, ex) in enumerate(dados["casos"])
                    ],
                )
                db.add(q)
            questoes.append(q)
        db.flush()

        # A sala demo mais recente. Regras (nunca apaga histórico):
        # - não existe, ou já foi usada E encerrou  -> cria uma NOVA sala demo aberta;
        # - existe e ninguém entrou ainda          -> atualiza questões e reabre agora;
        # - existe, tem alunos e está em andamento -> não mexe.
        sala = db.scalar(
            select(Sala).where(Sala.professor_id == prof.id, Sala.nome == NOME_SALA_DEMO).order_by(Sala.id.desc())
        )
        tem_alunos = bool(
            sala is not None and db.scalar(select(func.count()).select_from(Aluno).where(Aluno.sala_id == sala.id))
        )
        if sala is None or (tem_alunos and sala.situacao() is SituacaoSala.ENCERRADA):
            sala = Sala(
                codigo=gerar_codigo_sala(),
                senha=gerar_codigo_sala(),
                nome=NOME_SALA_DEMO,
                professor_id=prof.id,
                max_tentativas=3,
            )
            db.add(sala)
            tem_alunos = False
        if not tem_alunos:
            sala.inicio_em = agora_utc() - timedelta(minutes=1)
            sala.duracao_minutos = DURACAO_DEMO_MIN
            sala.ativa = True
            sala.encerrada_em = None
            sala.questoes.clear()
            db.flush()
            sala.questoes.extend(SalaQuestao(questao_id=q.id, ordem=i) for i, q in enumerate(questoes))
        db.commit()
        print(
            f"Demo pronta: {len(questoes)} questões. Logins (senha {SENHA_DEMO}): {EMAIL_DEMO}, "
            f"admin@demo.local, monitor@demo.local | "
            f"Código da sala: {sala.codigo} | Senha: {sala.senha} ({sala.situacao().value})"
        )


if __name__ == "__main__":
    command.upgrade(Config(str(Path(__file__).resolve().parent.parent / "alembic.ini")), "head")
    print("Migrações aplicadas.")
    if "--demo" in sys.argv:
        criar_demo()
