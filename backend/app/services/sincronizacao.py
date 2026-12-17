"""Julga e grava os eventos de um pacote offline (ver app/core/offline.py).

Usado em dois caminhos:
  * o próprio aluno, quando a internet volta (origem = offline);
  * o professor, importando o arquivo trazido no pendrive (origem = pendrive).
"""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.offline import TOLERANCIA_RELOGIO, PacoteInvalido, validar_estrutura, verificar_ancora
from app.judge import JudgeService, SandboxError
from app.models import Aluno, Infracao, OrigemEnvio, SalaQuestao, StatusSubmissao, Submissao, TipoInfracao
from app.models.base import agora_utc, como_utc
from app.services.envio_final import MARCA_ENVIO_FINAL, tem_codigo
from app.services.tentativas import vaga_livre

MAX_EVENTOS = 300
MAX_CODIGO = 64 * 1024


@dataclass
class ItemRelatorio:
    seq: int
    tipo: str
    resultado: str  # aceito | duplicado | rejeitado
    motivo: str | None = None
    questao_numero: int | None = None
    status: StatusSubmissao | None = None


@dataclass
class Relatorio:
    aluno_id: int
    aluno_nome: str
    itens: list[ItemRelatorio] = field(default_factory=list)
    interrompido: str | None = None  # juiz fora do ar: basta importar de novo (é idempotente)

    @property
    def aceitos(self) -> int:
        return sum(1 for i in self.itens if i.resultado == "aceito")


def _data(valor: object) -> datetime | None:
    if not isinstance(valor, str):
        return None
    try:
        return como_utc(datetime.fromisoformat(valor))
    except ValueError:
        return None


def processar_pacote(db: Session, judge: JudgeService, aluno: Aluno, pacote: dict, origem: OrigemEnvio) -> Relatorio:
    sala = aluno.sala
    eventos = validar_estrutura(pacote, aluno.chave_offline, aluno.id, sala.id)
    if len(eventos) > MAX_EVENTOS:
        raise PacoteInvalido("Arquivo com eventos demais")

    questoes = {sq.questao_id: sq for sq in db.scalars(select(SalaQuestao).where(SalaQuestao.sala_id == sala.id))}
    inicio, fim = como_utc(sala.inicio_em), sala.fim_em
    agora = agora_utc()
    rel = Relatorio(aluno_id=aluno.id, aluno_nome=aluno.nome_completo)

    for ev in eventos:
        seq, tipo, id_cliente = ev["seq"], ev.get("tipo"), ev.get("id")
        item = ItemRelatorio(seq=seq, tipo=str(tipo), resultado="rejeitado")
        rel.itens.append(item)

        if not isinstance(id_cliente, str) or not 8 <= len(id_cliente) <= 36:
            item.motivo = "identificador inválido"
            continue
        ancora = verificar_ancora(aluno.id, ev.get("ancora"))
        criado = _data(ev.get("criado_em"))
        if ancora is None:
            item.motivo = "âncora de tempo inválida"
            continue
        if criado is None or criado < ancora - TOLERANCIA_RELOGIO or criado > agora + TOLERANCIA_RELOGIO:
            item.motivo = "horário inconsistente com a âncora do servidor"
            continue
        if criado < inicio - TOLERANCIA_RELOGIO or criado > fim + TOLERANCIA_RELOGIO:
            item.motivo = "feito fora do horário da prova"
            continue

        if tipo == "infracao":
            if db.scalar(select(Infracao.id).where(Infracao.id_cliente == id_cliente)):
                item.resultado = "duplicado"
                continue
            try:
                tipo_inf = TipoInfracao(ev.get("infracao"))
            except ValueError:
                item.motivo = "tipo de infração desconhecido"
                continue
            detalhes = f"[{origem.value}] {str(ev.get('detalhes') or '')}"[:500]
            db.add(
                Infracao(aluno_id=aluno.id, tipo=tipo_inf, detalhes=detalhes, id_cliente=id_cliente, criado_em=criado)
            )
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                item.resultado = "duplicado"
                continue
            item.resultado = "aceito"
            continue

        if tipo != "envio":
            item.motivo = "tipo de evento desconhecido"
            continue
        if db.scalar(select(Submissao.id).where(Submissao.id_cliente == id_cliente)):
            item.resultado = "duplicado"
            continue
        sq = questoes.get(ev.get("questao_id"))  # type: ignore[arg-type]
        codigo = ev.get("codigo")
        if sq is None:
            item.motivo = "questão não pertence a esta sala"
            continue
        item.questao_numero = sq.numero
        if not isinstance(codigo, str) or not codigo.strip() or len(codigo) > MAX_CODIGO:
            item.motivo = "código vazio ou grande demais"
            continue

        filtro = (Submissao.aluno_id == aluno.id, Submissao.questao_id == sq.questao_id)
        if ev.get("detalhes") == MARCA_ENVIO_FINAL:
            # Envio final automático feito no computador do aluno (fim do tempo sem internet):
            # não gasta tentativa com editor vazio nem repete o código já julgado.
            if not tem_codigo(codigo):
                item.motivo = "envio final sem código"
                continue
            ultimo = db.scalar(
                select(Submissao.codigo).where(*filtro).order_by(Submissao.criado_em.desc(), Submissao.id.desc())
            )
            if ultimo is not None and ultimo.strip() == codigo.strip():
                item.resultado = "duplicado"
                item.motivo = "envio final igual ao último envio"
                continue
        usadas = db.scalar(select(func.count()).select_from(Submissao).where(*filtro)) or 0
        ja_aceita = db.scalar(
            select(func.count()).select_from(Submissao).where(*filtro, Submissao.status == StatusSubmissao.ACCEPTED)
        )
        if ja_aceita:
            item.motivo = "questão já aceita"
            continue
        if usadas >= sala.max_tentativas or vaga_livre(db, aluno.id, sq.questao_id, sala.max_tentativas) is None:
            item.motivo = "limite de tentativas atingido"
            continue

        q = sq.questao
        casos = [(c.entrada, c.saida_esperada) for c in q.casos]
        tempo_ms, memoria_mb = q.limite_tempo_ms, q.limite_memoria_mb
        # Libera a conexão do pool ENQUANTO o container roda (pode levar segundos). Antes, cada
        # sincronização segurava uma conexão durante o julgamento e ~16 simultâneas derrubavam a
        # API inteira (achado do teste de segurança).
        db.commit()
        try:
            r = judge.avaliar(codigo, casos, tempo_ms, memoria_mb, [not c.eh_exemplo for c in q.casos])
        except SandboxError:
            item.motivo = "juiz indisponível"
            rel.interrompido = "O juiz ficou indisponível. Importe o arquivo de novo: o que já entrou não duplica."
            break

        proxima = vaga_livre(db, aluno.id, sq.questao_id, sala.max_tentativas)
        if proxima is None:  # um envio online ocupou a última vaga enquanto este era julgado
            item.motivo = "limite de tentativas atingido"
            continue
        db.add(
            Submissao(
                aluno_id=aluno.id,
                sala_id=sala.id,
                questao_id=sq.questao_id,
                tentativa=proxima,
                codigo=codigo,
                status=r.status,
                casos_aprovados=r.casos_aprovados,
                casos_total=r.casos_total,
                aproveitamento=r.aproveitamento,
                tempo_execucao_ms=r.tempo_max_ms,
                memoria_kb=r.memoria_max_kb,
                stderr=r.stderr_completo,
                segundos_desde_inicio=max(0, int((criado - inicio).total_seconds())),
                origem=origem,
                id_cliente=id_cliente,
                criado_no_cliente_em=criado,
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.scalar(select(Submissao.id).where(Submissao.id_cliente == id_cliente)):
                item.resultado = "duplicado"  # o mesmo pacote foi sincronizado/importado em paralelo
            else:  # corrida com um envio online pela mesma vaga
                item.motivo = "conflito com outro envio simultâneo; importe/sincronize de novo"
            continue
        item.resultado, item.status = "aceito", r.status

    # Concluiu tudo com os envios recuperados? A prova termina para ele (como no online).
    if aluno.finalizado_em is None:
        from app.api.routes.aluno import _concluiu_tudo, _progresso  # evita import circular

        if _concluiu_tudo(_progresso(db, aluno), sala.max_tentativas):
            aluno.finalizado_em = agora_utc()
            db.commit()
    return rel
