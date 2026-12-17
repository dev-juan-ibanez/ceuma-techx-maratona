"""Envio final automático: quem não entregou a prova não perde o código que deixou no editor.

Quando o tempo da sala acaba (ou o professor encerra), para cada aluno que NÃO entregou (inclusive
quem ficou BLOQUEADO até o fim, sem o professor liberar), o último código salvo (rascunho no
servidor) de cada questão ainda não resolvida é enviado automaticamente, usando uma das
tentativas restantes. O envio fica marcado como "automático" no painel e nos relatórios.

Não é enviado: questão já aceita; sem tentativas restantes; código vazio ou só com comentários;
código igual ao do último envio daquela questão.

O professor ou monitor também pode encerrar a prova de UM aluno (ex.: bloqueado por infrações):
o envio final dele é feito na hora (enviar_do_aluno).

Quem estava SEM INTERNET no fim fica de fora: o rascunho dele no servidor é antigo. O próprio
navegador dele guarda o envio final na fila offline (marcado com MARCA_ENVIO_FINAL), que chega
depois pela sincronização automática ou pelo arquivo do pendrive.

Roda pela tarefa periódica da API (a cada minuto), com uma folga depois do fim para chegarem
os últimos salvamentos e as sincronizações de quem estava sem internet.
"""

import logging
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.judge import JudgeService, SandboxError
from app.models import Aluno, OrigemEnvio, RascunhoCodigo, Sala, StatusSubmissao, Submissao
from app.models.base import agora_utc, como_utc
from app.services.tentativas import vaga_livre

log = logging.getLogger(__name__)

FOLGA_APOS_O_FIM = timedelta(minutes=2)
# A prova do aluno conversa com o servidor a cada ~15 s (e salva tudo ao zerar o tempo):
# sem contato nos últimos 45 s = estava sem internet no fim.
CONECTADO_NO_FIM = timedelta(seconds=45)
MARCA_ENVIO_FINAL = "envio_final"  # campo "detalhes" do evento offline
_JANELA = timedelta(days=2)  # não reprocessa salas antigas (de antes deste recurso existir)


def tem_codigo(codigo: str) -> bool:
    """Ignora o editor vazio ou só com comentários (o modelo inicial é um comentário)."""
    return any(linha.strip() and not linha.strip().startswith("#") for linha in codigo.splitlines())


def salas_pendentes(db: Session) -> list[int]:
    agora = agora_utc()
    candidatas = db.scalars(
        select(Sala).where(
            Sala.envio_final_em.is_(None),
            Sala.rascunho.is_(False),
            Sala.ativa.is_(True),
            Sala.inicio_em > agora - _JANELA,
        )
    )
    return [s.id for s in candidatas if como_utc(s.fim_em) + FOLGA_APOS_O_FIM <= agora]


def processar_sala(db: Session, judge: JudgeService, sala_id: int) -> int:
    """Envia os rascunhos pendentes da sala. Devolve quantos envios automáticos foram feitos.

    Reivindica a sala com um UPDATE condicional (dois processos não fazem o mesmo trabalho).
    Se o juiz falhar, libera a sala para tentar de novo no próximo minuto.
    """
    reivindicou = db.execute(
        update(Sala).where(Sala.id == sala_id, Sala.envio_final_em.is_(None)).values(envio_final_em=agora_utc())
    ).rowcount
    db.commit()
    if not reivindicou:
        return 0
    sala = db.get(Sala, sala_id)
    feitos = 0
    try:
        questoes = {sq.questao_id: sq.questao for sq in sala.questoes}
        alunos = db.scalars(select(Aluno).where(Aluno.sala_id == sala.id, Aluno.finalizado_em.is_(None))).all()
        fim = como_utc(sala.fim_em)
        for aluno in alunos:
            # Bloqueado: o servidor recusa as requisições dele, então "último contato" não diz nada;
            # vale o último rascunho salvo antes do bloqueio.
            sem_internet = aluno.ultimo_acesso_em is None or como_utc(aluno.ultimo_acesso_em) < fim - CONECTADO_NO_FIM
            if sem_internet and not aluno.bloqueado:
                continue  # sem internet no fim: o envio final vem pela fila offline/pendrive
            feitos += enviar_do_aluno(db, judge, sala, aluno, questoes)
    except SandboxError:
        log.warning("Juiz indisponível no envio final da sala %s: tento de novo no próximo minuto", sala_id)
        db.rollback()
        db.execute(update(Sala).where(Sala.id == sala_id).values(envio_final_em=None))
        db.commit()
        return feitos
    if feitos:
        log.info("Envio final automático da sala %s: %s envio(s)", sala_id, feitos)
    return feitos


def enviar_do_aluno(db: Session, judge: JudgeService, sala: Sala, aluno: Aluno, questoes: dict | None = None) -> int:
    """Envia o último rascunho de cada questão não resolvida deste aluno. Devolve quantos enviou.
    Pode levantar SandboxError (o envio daquela questão é desfeito e a tentativa devolvida)."""
    if questoes is None:
        questoes = {sq.questao_id: sq.questao for sq in sala.questoes}
    rascunhos = db.scalars(
        select(RascunhoCodigo).where(RascunhoCodigo.aluno_id == aluno.id, RascunhoCodigo.questao_id.in_(questoes))
    ).all()
    return sum(1 for r in rascunhos if _enviar_rascunho(db, judge, sala, aluno, questoes[r.questao_id], r))


def _enviar_rascunho(db: Session, judge: JudgeService, sala: Sala, aluno: Aluno, questao, rascunho) -> bool:
    if not tem_codigo(rascunho.codigo):
        return False
    envios = db.scalars(
        select(Submissao)
        .where(Submissao.aluno_id == aluno.id, Submissao.questao_id == questao.id)
        .order_by(Submissao.criado_em.desc(), Submissao.id.desc())
    ).all()
    if any(s.status is StatusSubmissao.ACCEPTED for s in envios):
        return False
    if envios and envios[0].codigo.strip() == rascunho.codigo.strip():
        return False  # já foi julgado exatamente este código
    vaga = vaga_livre(db, aluno.id, questao.id, sala.max_tentativas)
    if vaga is None:
        return False

    inicio = como_utc(sala.inicio_em)
    salvo_em = como_utc(rascunho.atualizado_em) if rascunho.atualizado_em else sala.fim_em
    momento = min(max(salvo_em, inicio), como_utc(sala.fim_em))
    sub = Submissao(
        aluno_id=aluno.id,
        sala_id=sala.id,
        questao_id=questao.id,
        tentativa=vaga,
        codigo=rascunho.codigo,
        status=StatusSubmissao.PENDENTE,
        origem=OrigemEnvio.AUTOMATICO,
        # O "tempo" do envio é quando o código foi salvo (nunca depois do fim da prova).
        segundos_desde_inicio=int((momento - inicio).total_seconds()),
        criado_no_cliente_em=momento,
    )
    casos = [(c.entrada, c.saida_esperada) for c in questao.casos]
    db.add(sub)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # outro envio ocupou a vaga ao mesmo tempo
        return False
    try:
        r = judge.avaliar(
            rascunho.codigo,
            casos,
            questao.limite_tempo_ms,
            questao.limite_memoria_mb,
            [not c.eh_exemplo for c in questao.casos],
        )
    except (SandboxError, ValueError):
        db.delete(sub)  # devolve a tentativa
        db.commit()
        raise
    sub.status = r.status
    sub.casos_aprovados = r.casos_aprovados
    sub.casos_total = r.casos_total
    sub.aproveitamento = r.aproveitamento
    sub.tempo_execucao_ms = r.tempo_max_ms
    sub.memoria_kb = r.memoria_max_kb
    sub.stderr = r.stderr_completo
    db.commit()
    return True
