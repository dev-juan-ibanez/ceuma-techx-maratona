"""Rotas do aluno: entrar na sala, ver a prova, Executar, Enviar e anti-cheat."""

import logging
import re
import secrets
import threading
import time
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.api.deps import DB, AlunoAtual, AlunoMesmoBloqueado, Judge
from app.core.config import get_settings
from app.core.geo import conferir_local
from app.core.nota import calcular_nota, melhor_por_questao, percentual
from app.core.offline import PacoteInvalido, assinar_ancora
from app.core.ratelimit import exigir_dentro_do_limite, falhas_entrar_ip, falhas_reentrada, ip_do_cliente
from app.core.security import gerar_token_aluno, hash_token, iguais
from app.judge import SandboxError, SandboxIndisponivel, SandboxOcupado
from app.judge.service import _nome_excecao
from app.models import (
    Aluno,
    Infracao,
    MembroEquipe,
    OrigemEnvio,
    Questao,
    RascunhoCodigo,
    Sala,
    SalaQuestao,
    SituacaoSala,
    StatusSubmissao,
    Submissao,
)
from app.models.base import agora_utc, como_utc
from app.models.sala import ordem_do_aluno
from app.reports import INFRACAO_PT
from app.schemas.aluno import (
    AncoraOut,
    CredenciaisSalaIn,
    EntrarSalaIn,
    EntrarSalaOut,
    EnviarIn,
    EstadoAlunoOut,
    EstadoAntiCheatOut,
    ExecutarIn,
    ExecutarOut,
    ExemploOut,
    FinalizarOut,
    InfracaoIn,
    ProgressoQuestaoOut,
    ProvaOut,
    QuestaoProvaOut,
    RascunhoOut,
    RascunhosFinaisIn,
    RelatorioSincronizacaoOut,
    ResultadoCasoOut,
    SalaPublicaOut,
    SalaResumo,
    SalvarRascunhoIn,
    SessaoAlunoOut,
    SubmissaoOut,
)
from app.services.auditoria import registrar
from app.services.sincronizacao import processar_pacote
from app.services.tentativas import vaga_livre

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["aluno"])


# ---------------------------------------------------------------- helpers
def _resumo(sala: Sala) -> SalaResumo:
    return SalaResumo(
        id=sala.id,
        nome=sala.nome,
        inicio_em=como_utc(sala.inicio_em),
        fim_em=sala.fim_em,
        situacao=sala.situacao(),
        max_tentativas=sala.max_tentativas,
        exigir_liberacao_professor=sala.exigir_liberacao_professor,
        encerrada_pelo_professor=sala.encerrada_em is not None
        and como_utc(sala.encerrada_em) < como_utc(sala.inicio_em) + timedelta(minutes=sala.duracao_minutos),
        tipo=sala.tipo,
    )


def _exigir_prova_em_andamento(aluno: Aluno) -> Sala:
    sala = aluno.sala
    if sala.situacao() is not SituacaoSala.EM_ANDAMENTO:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "A prova não está em andamento")
    if aluno.finalizado_em is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Você já finalizou a prova")
    if aluno.pausado:
        raise HTTPException(status.HTTP_423_LOCKED, "Prova pausada por infração. Volte à tela cheia.")
    return sala


def _progresso(db: DB, aluno: Aluno) -> list[ProgressoQuestaoOut]:
    """Situação do aluno em cada questão da sala (na ordem da prova)."""
    uso = dict(
        db.execute(
            select(Submissao.questao_id, func.count())
            .where(Submissao.aluno_id == aluno.id)
            .group_by(Submissao.questao_id)
        ).all()
    )
    melhor = melhor_por_questao(
        db.execute(select(Submissao.questao_id, Submissao.aproveitamento).where(Submissao.aluno_id == aluno.id)).all()
    )
    associacoes = db.scalars(
        select(SalaQuestao)
        .where(SalaQuestao.sala_id == aluno.sala_id)
        .order_by(SalaQuestao.ordem)
        .options(selectinload(SalaQuestao.questao))
    ).all()
    aquecimento = aluno.sala.id_aquecimento
    # Numeração do ALUNO (1, 2, 3... na ordem dele; pode ser embaralhada).
    return [
        ProgressoQuestaoOut(
            questao_id=sq.questao_id,
            numero=i,
            titulo=sq.questao.titulo,
            tentativas_usadas=uso.get(sq.questao_id, 0),
            aceita=melhor.get(sq.questao_id, 0.0) >= 1.0,
            percentual=percentual(melhor.get(sq.questao_id, 0.0)),
            aquecimento=sq.questao_id == aquecimento,
        )
        for i, sq in enumerate(ordem_do_aluno(aluno.sala, aluno.id, associacoes), start=1)
    ]


def _concluiu_tudo(progresso: list[ProgressoQuestaoOut], max_tentativas: int) -> bool:
    """Não há mais nada a fazer: cada questão que VALE NOTA foi aceita OU esgotou as tentativas.
    (A de aquecimento não segura a prova aberta.)"""
    valem = [p for p in progresso if not p.aquecimento]
    return bool(valem) and all(p.aceita or p.tentativas_usadas >= max_tentativas for p in valem)


def _questao_da_sala(db: DB, sala_id: int, questao_id: int) -> Questao:
    questao = db.scalar(
        select(Questao)
        .join(SalaQuestao, SalaQuestao.questao_id == Questao.id)
        .where(SalaQuestao.sala_id == sala_id, Questao.id == questao_id)
        .options(selectinload(Questao.casos))
    )
    if questao is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Questão não encontrada nesta sala")
    return questao


_ultimo_executar: dict[int, float] = {}
_ultimo_lock = threading.Lock()


def _rate_limit_executar(aluno_id: int) -> None:
    """Limite simples em memória (1 processo). Em produção com vários workers, use Redis."""
    intervalo = get_settings().executar_intervalo_min_s
    agora = time.monotonic()
    with _ultimo_lock:
        if agora - _ultimo_executar.get(aluno_id, 0.0) < intervalo:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Aguarde 2 segundos antes de executar novamente")
        _ultimo_executar[aluno_id] = agora


def _erro_sandbox(exc: SandboxError) -> HTTPException:
    if isinstance(exc, SandboxOcupado | SandboxIndisponivel):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Juiz ocupado. Tente novamente em instantes.")
    log.error("Falha no sandbox: %s", exc)
    return HTTPException(
        status.HTTP_500_INTERNAL_SERVER_ERROR, "Falha temporária no juiz. Tente de novo (a tentativa não foi gasta)."
    )


# ---------------------------------------------------------------- entrada
def _ancora(aluno: Aluno) -> AncoraOut:
    return AncoraOut(**assinar_ancora(aluno.id, agora_utc()))


def _entrou(aluno: Aluno, token: str, sala: Sala) -> EntrarSalaOut:
    return EntrarSalaOut(
        token=token, aluno_id=aluno.id, sala=_resumo(sala), chave_offline=aluno.chave_offline, ancora=_ancora(aluno)
    )


def _validar_reentrada(db: DB, aluno: Aluno, codigo: str | None, ip: str) -> None:
    expira = aluno.reentrada_expira_em
    liberada = (
        aluno.reentrada_liberada
        and aluno.reentrada_codigo_hash is not None
        and expira is not None
        and como_utc(expira) > agora_utc()
    )
    if not liberada or not codigo:
        raise HTTPException(status.HTTP_409_CONFLICT, MSG_RA_JA_CADASTRADO)
    chave = f"aluno:{aluno.id}"
    exigir_dentro_do_limite(falhas_reentrada, chave)
    if not iguais(hash_token(codigo), aluno.reentrada_codigo_hash or ""):
        falhas_reentrada.registrar(chave)
        falhas_entrar_ip.registrar(ip)
        if falhas_reentrada.excedido(chave):  # tentativa de adivinhar: invalida o código
            aluno.reentrada_liberada = False
            aluno.reentrada_codigo_hash = None
            db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "Código de reentrada inválido. Confira com o professor.")
    falhas_reentrada.limpar(chave)


_CREDENCIAIS_INVALIDAS = "Código ou senha da sala inválidos"
# Por segurança, o RA sozinho não "recupera" a sessão (qualquer um que soubesse o RA de um
# colega poderia assumir a prova dele). No mesmo navegador a sessão é retomada automaticamente.
MSG_RA_JA_CADASTRADO = (
    "Este RA já está cadastrado nesta sala. Se você saiu sem querer, abra a prova no MESMO navegador "
    "que usou antes: ela continua de onde parou. Se trocou de computador ou de navegador, peça ao "
    "professor um código de reentrada."
)


def _sala_por_credenciais(db: DB, codigo: str, senha: str, ip: str) -> Sala:
    """Valida código + senha. Falhas contam no rate limit por IP e têm SEMPRE a mesma mensagem
    (não revela se o código existe, se a senha está errada ou se a sala está fechada)."""
    exigir_dentro_do_limite(falhas_entrar_ip, ip)
    sala = db.scalar(select(Sala).where(Sala.codigo == codigo))
    senha_ok = iguais(senha, sala.senha if sala else "------")
    fechada = (SituacaoSala.RASCUNHO, SituacaoSala.INATIVA, SituacaoSala.ENCERRADA)
    if sala is None or not senha_ok or sala.situacao() in fechada:
        falhas_entrar_ip.registrar(ip)
        raise HTTPException(status.HTTP_404_NOT_FOUND, _CREDENCIAIS_INVALIDAS)
    return sala


def _exigir_questoes_se_em_andamento(db: DB, sala: Sala) -> None:
    """Prova já começou e o professor não colocou questões: não deixa o aluno entrar num vazio."""
    if sala.situacao() is SituacaoSala.EM_ANDAMENTO and not db.scalar(
        select(func.count()).select_from(SalaQuestao).where(SalaQuestao.sala_id == sala.id)
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta sala ainda não tem questões. Avise o professor.")


@router.post("/salas/verificar", response_model=SalaPublicaOut)
def verificar_sala(dados: CredenciaisSalaIn, request: Request, db: DB) -> SalaPublicaOut:
    """1º passo do aluno: confere código + senha e devolve o horário e os cursos para o cadastro."""
    sala = _sala_por_credenciais(db, dados.codigo, dados.senha, ip_do_cliente(request))
    _exigir_questoes_se_em_andamento(db, sala)
    return SalaPublicaOut(
        nome=sala.nome,
        situacao=sala.situacao(),
        inicio_em=como_utc(sala.inicio_em),
        fim_em=sala.fim_em,
        abre_em=sala.abre_em,
        aceita_entrada=sala.aceita_entrada(),
        cursos=sala.cursos,
        exige_localizacao=sala.exige_localizacao,
        geo_raio_m=sala.geo_raio_m if sala.exige_localizacao else None,
        geo_descricao=sala.geo_descricao if sala.exige_localizacao else None,
        tipo=sala.tipo,
        equipe_min=sala.equipe_min,
        equipe_max=sala.equipe_max,
    )


def _exigir_local_da_prova(sala: Sala, dados: EntrarSalaIn) -> None:
    """Sala com local definido: só entra (ou reentra) quem mandou uma posição dentro da área."""
    if not sala.exige_localizacao:
        return
    loc = dados.localizacao
    if loc is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Esta maratona exige a sua localização. Permita o acesso à localização no navegador e tente de novo.",
        )
    erro = conferir_local(sala.geo_lat, sala.geo_lng, sala.geo_raio_m, loc.lat, loc.lng, loc.precisao_m)
    if erro:
        log.info("Entrada recusada pelo local na sala %s (RA %s)", sala.id, dados.ra)
        raise HTTPException(status.HTTP_403_FORBIDDEN, erro)


def _validar_equipe(db: DB, sala: Sala, dados: EntrarSalaIn) -> list[MembroEquipe]:
    """Maratona em equipe: nome, tamanho, cursos e RAs (sem repetir dentro da equipe).
    Devolve os membros a criar (o 1º é quem cadastrou). RA já usado em outra equipe é tratado
    depois, como reentrada."""
    eq = dados.equipe
    if eq is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Informe o nome da equipe e os membros")
    total = 1 + len(eq.membros)
    minimo, maximo = sala.equipe_min or 1, sala.equipe_max or 10
    if not minimo <= total <= maximo:
        faixa = f"{minimo}" if minimo == maximo else f"de {minimo} a {maximo}"
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"A equipe deve ter {faixa} membros (contando você)")
    membros = [
        MembroEquipe(
            sala_id=sala.id,
            ordem=0,
            nome_completo=dados.nome_completo,
            ra=dados.ra.upper(),
            curso=dados.curso,
            periodo=dados.periodo,
        )
    ]
    for i, m in enumerate(eq.membros, start=1):
        if m.curso not in sala.cursos:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Membro {i + 1}: escolha um dos cursos da lista")
        membros.append(
            MembroEquipe(
                sala_id=sala.id,
                ordem=i,
                nome_completo=m.nome_completo,
                ra=m.ra.upper(),
                curso=m.curso,
                periodo=m.periodo,
            )
        )
    ras = [m.ra for m in membros]
    if len(set(ras)) != len(ras):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Há RA repetido entre os membros da equipe")
    outros = db.scalars(
        select(MembroEquipe.ra).where(MembroEquipe.sala_id == sala.id, MembroEquipe.ra.in_(ras[1:]))
    ).all()
    if outros:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"O RA {outros[0]} já está em outra equipe desta sala. Cada aluno participa de uma equipe só.",
        )
    if db.scalar(select(Aluno.id).where(Aluno.sala_id == sala.id, func.lower(Aluno.nome_completo) == eq.nome.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Já existe uma equipe com esse nome nesta sala. Escolha outro.")
    return membros


_UA_MOVEL = re.compile(r"Mobi|Android|iPhone|iPad|iPod|Windows Phone|webOS|BlackBerry|Opera Mini", re.I)
MSG_SO_COMPUTADOR = (
    "A maratona só pode ser feita em computador ou notebook. Celular e tablet não são aceitos. "
    "Use um computador do laboratório ou o seu notebook."
)


def _exigir_computador(sala: Sala, dados: EntrarSalaIn, request: Request) -> None:
    """Maratona (individual ou em equipe): só computador/notebook. A classe aceita qualquer aparelho.
    Confere o que o navegador informou E o User-Agent (o "modo computador" do celular troca o
    User-Agent, mas a página ainda percebe a tela de toque sem mouse)."""
    if sala.classe:
        return
    if dados.dispositivo_movel or _UA_MOVEL.search(request.headers.get("user-agent", "")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, MSG_SO_COMPUTADOR)


@router.post("/salas/entrar", response_model=EntrarSalaOut, status_code=status.HTTP_201_CREATED)
def entrar_na_sala(dados: EntrarSalaIn, request: Request, db: DB) -> EntrarSalaOut:
    ip = ip_do_cliente(request)
    sala = _sala_por_credenciais(db, dados.codigo, dados.senha, ip)
    if not sala.aceita_entrada():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "A entrada nesta maratona ainda não foi liberada")
    _exigir_questoes_se_em_andamento(db, sala)
    if dados.curso not in sala.cursos:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Escolha um dos cursos da lista")
    _exigir_computador(sala, dados, request)
    _exigir_local_da_prova(sala, dados)

    token, token_hash = gerar_token_aluno()
    ra = dados.ra.upper()
    existente = db.scalar(select(Aluno).where(Aluno.sala_id == sala.id, Aluno.ra == ra))
    if existente is None and sala.em_equipe:
        # Na equipe, qualquer membro pode reabrir a prova da equipe (com o código de reentrada).
        existente = db.scalar(
            select(Aluno).join(MembroEquipe).where(MembroEquipe.sala_id == sala.id, MembroEquipe.ra == ra)
        )
    if existente is not None:
        # RA já cadastrado: ninguém "assume" a prova de um colega só sabendo o RA dele.
        # Única exceção: código de reentrada de uso único, gerado pelo professor (15 min).
        _validar_reentrada(db, existente, dados.codigo_reentrada, ip)
        existente.token_hash = token_hash  # o token antigo (outro computador) deixa de valer
        existente.reentrada_liberada = False
        existente.reentrada_codigo_hash = None
        existente.reentrada_expira_em = None
        existente.ultimo_acesso_em = agora_utc()
        db.commit()
        return _entrou(existente, token, sala)

    membros = _validar_equipe(db, sala, dados) if sala.em_equipe else []
    aluno = Aluno(
        sala_id=sala.id,
        nome_completo=dados.equipe.nome if membros and dados.equipe else dados.nome_completo,
        ra=ra,
        curso=dados.curso,
        periodo=dados.periodo,
        faixa=dados.faixa,
        faixa_preta=dados.faixa_preta,
        token_hash=token_hash,
        ultimo_acesso_em=agora_utc(),
        chave_offline=secrets.token_hex(32),
        membros=membros,
    )
    db.add(aluno)
    try:
        db.commit()
    except IntegrityError:  # corrida: mesmo RA entrando duas vezes ao mesmo tempo
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, MSG_RA_JA_CADASTRADO) from None
    return _entrou(aluno, token, sala)


# ---------------------------------------------------------------- prova
@router.get("/aluno/prova", response_model=ProvaOut)
def obter_prova(aluno: AlunoMesmoBloqueado, db: DB) -> ProvaOut:
    sala = aluno.sala
    # Bloqueado com a prova ainda valendo: nada de enunciados. Depois que a prova dele acabou
    # (sala encerrada ou professor encerrou a prova dele), vê o resultado como todo mundo.
    if aluno.bloqueado and aluno.finalizado_em is None and sala.situacao() is SituacaoSala.EM_ANDAMENTO:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Você foi bloqueado nesta prova. Procure o professor.")
    aluno.ultimo_acesso_em = agora_utc()
    db.commit()

    situacao = sala.situacao()
    progresso = _progresso(db, aluno) if situacao in (SituacaoSala.EM_ANDAMENTO, SituacaoSala.ENCERRADA) else []
    questoes: list[QuestaoProvaOut] = []
    # Enunciados só são revelados durante a prova (e enquanto o aluno não finalizou).
    if situacao is SituacaoSala.EM_ANDAMENTO and aluno.finalizado_em is None:
        por_id = {p.questao_id: p for p in progresso}
        rascunhos = {
            r.questao_id: r for r in db.scalars(select(RascunhoCodigo).where(RascunhoCodigo.aluno_id == aluno.id))
        }
        associacoes = db.scalars(
            select(SalaQuestao)
            .where(SalaQuestao.sala_id == sala.id)
            .order_by(SalaQuestao.ordem)
            .options(selectinload(SalaQuestao.questao).selectinload(Questao.casos))
        ).all()
        for numero, sq in enumerate(ordem_do_aluno(sala, aluno.id, associacoes), start=1):
            q = sq.questao
            questoes.append(
                QuestaoProvaOut(
                    id=q.id,
                    numero=numero,
                    aquecimento=q.id == sala.id_aquecimento,
                    titulo=q.titulo,
                    descricao=q.descricao,
                    formato_entrada=q.formato_entrada,
                    formato_saida=q.formato_saida,
                    limite_tempo_ms=q.limite_tempo_ms,
                    limite_memoria_mb=q.limite_memoria_mb,
                    # NUNCA enviar casos ocultos ao navegador.
                    exemplos=[ExemploOut(entrada=c.entrada, saida=c.saida_esperada) for c in q.casos if c.eh_exemplo],
                    tentativas_usadas=por_id[q.id].tentativas_usadas,
                    aceita=por_id[q.id].aceita,
                    percentual=por_id[q.id].percentual,
                    rascunho_servidor=(
                        RascunhoOut(codigo=r.codigo, atualizado_em=como_utc(r.atualizado_em))
                        if (r := rascunhos.get(q.id))
                        else None
                    ),
                )
            )
    return ProvaOut(
        sala=_resumo(sala),
        pausado=aluno.pausado,
        agora=agora_utc(),
        questoes=questoes,
        aluno_id=aluno.id,
        nome_aluno=aluno.nome_completo,
        ra=aluno.ra,
        finalizado_em=como_utc(aluno.finalizado_em) if aluno.finalizado_em else None,
        encerrado_pela_equipe=aluno.encerrado_pela_equipe,
        motivo_encerramento=aluno.motivo_encerramento if aluno.encerrado_pela_equipe else None,
        progresso=progresso,
        nota=calcular_nota(
            sum(p.percentual for p in progresso if not p.aquecimento) / 100, sum(not p.aquecimento for p in progresso)
        ),
        chave_offline=aluno.chave_offline,
        ancora=_ancora(aluno),
    )


@router.get("/aluno/sessao", response_model=SessaoAlunoOut)
def sessao(aluno: AlunoAtual) -> SessaoAlunoOut:
    """A sessão continua válida? Usado pela home: quem saiu da prova sem querer volta sem novo cadastro."""
    return SessaoAlunoOut(
        aluno_id=aluno.id,
        nome_completo=aluno.nome_completo,
        ra=aluno.ra,
        sala_nome=aluno.sala.nome,
        situacao=aluno.sala.situacao(),
        finalizado=aluno.finalizado_em is not None,
    )


@router.post("/aluno/finalizar", response_model=FinalizarOut)
def finalizar(aluno: AlunoAtual, db: DB) -> FinalizarOut:
    """Entrega antecipada: o aluno encerra a prova para si. Irreversível."""
    if aluno.finalizado_em is None and aluno.sala.situacao() is SituacaoSala.EM_ANDAMENTO:
        aluno.finalizado_em = agora_utc()
        aluno.pausado = False
        db.commit()
    fim = aluno.finalizado_em or aluno.sala.fim_em
    return FinalizarOut(finalizado_em=como_utc(fim))


@router.post("/aluno/questoes/{questao_id}/executar", response_model=ExecutarOut)
def executar(questao_id: int, dados: ExecutarIn, aluno: AlunoAtual, db: DB, judge: Judge) -> ExecutarOut:
    sala = _exigir_prova_em_andamento(aluno)
    questao = _questao_da_sala(db, sala.id, questao_id)
    _rate_limit_executar(aluno.id)

    if dados.entrada is not None:
        casos: list[tuple[str, str | None]] = [(dados.entrada, None)]
    else:
        casos = [(c.entrada, c.saida_esperada) for c in questao.casos if c.eh_exemplo]
        if not casos:
            casos = [("", None)]
    tempo_ms, memoria_mb = questao.limite_tempo_ms, questao.limite_memoria_mb
    db.rollback()  # libera a conexão do pool enquanto o container roda

    try:
        resultados = judge.executar(dados.codigo, casos, tempo_ms, memoria_mb)
    except SandboxError as exc:
        raise _erro_sandbox(exc) from exc

    return ExecutarOut(
        resultados=[
            ResultadoCasoOut(
                entrada=r.entrada,
                stdout=r.stdout,
                stderr=r.stderr,
                tempo_ms=r.tempo_ms,
                status=r.status,
                saida_esperada=r.saida_esperada,
            )
            for r in resultados
        ]
    )


@router.post("/aluno/questoes/{questao_id}/enviar", response_model=SubmissaoOut)
def enviar(questao_id: int, dados: EnviarIn, aluno: AlunoAtual, db: DB, judge: Judge) -> SubmissaoOut:
    # Mesmo clique repetido (reenvio automático, rede instável): devolve o envio já feito.
    if dados.id_envio:
        anterior = db.scalar(
            select(Submissao).where(Submissao.id_cliente == dados.id_envio, Submissao.aluno_id == aluno.id)
        )
        if anterior is not None:
            if anterior.status is StatusSubmissao.PENDENTE:
                raise HTTPException(status.HTTP_409_CONFLICT, "Envio já em processamento")
            return _submissao_ja_feita(db, aluno, anterior)

    sala = _exigir_prova_em_andamento(aluno)
    questao = _questao_da_sala(db, sala.id, questao_id)

    filtro = (Submissao.aluno_id == aluno.id, Submissao.questao_id == questao.id)
    usadas = db.scalar(select(func.count()).select_from(Submissao).where(*filtro)) or 0
    if db.scalar(
        select(func.count()).select_from(Submissao).where(*filtro, Submissao.status == StatusSubmissao.ACCEPTED)
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Questão já aceita")
    proxima = vaga_livre(db, aluno.id, questao.id, sala.max_tentativas)
    if proxima is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Limite de tentativas atingido")

    # 1) Reserva a tentativa ANTES de executar. A UNIQUE impede corrida entre envios simultâneos.
    agora = agora_utc()
    sub = Submissao(
        aluno_id=aluno.id,
        sala_id=sala.id,
        questao_id=questao.id,
        tentativa=proxima,
        codigo=dados.codigo,
        status=StatusSubmissao.PENDENTE,
        segundos_desde_inicio=int((agora - como_utc(sala.inicio_em)).total_seconds()),
        id_cliente=dados.id_envio,
    )
    casos = [(c.entrada, c.saida_esperada) for c in questao.casos]
    ocultos = [not c.eh_exemplo for c in questao.casos]
    tempo_ms, memoria_mb, max_tent = questao.limite_tempo_ms, questao.limite_memoria_mb, sala.max_tentativas
    db.add(sub)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Envio já em processamento") from None

    # 2) Executa. Falha de infraestrutura => a tentativa é devolvida ao aluno.
    try:
        r = judge.avaliar(dados.codigo, casos, tempo_ms, memoria_mb, ocultos)
    except (SandboxError, ValueError) as exc:
        try:
            db.delete(sub)
            db.commit()
        except Exception:  # noqa: BLE001 — se até isso falhar, a limpeza periódica devolve a tentativa
            db.rollback()
            log.exception("Falha ao devolver a tentativa %s", sub.id)
        if isinstance(exc, SandboxError):
            raise _erro_sandbox(exc) from exc
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Questão mal configurada") from exc

    # 3) Grava o veredito.
    sub.status = r.status
    sub.casos_aprovados = r.casos_aprovados
    sub.casos_total = r.casos_total
    sub.aproveitamento = r.aproveitamento
    sub.tempo_execucao_ms = r.tempo_max_ms
    sub.memoria_kb = r.memoria_max_kb
    sub.stderr = r.stderr_completo
    try:
        db.commit()
    except Exception as exc:  # noqa: BLE001 — banco sobrecarregado: a limpeza periódica devolve a tentativa
        db.rollback()
        log.exception("Falha ao gravar o veredito do envio %s", sub.id)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado ao gravar o resultado. Tente de novo."
        ) from exc

    # 4) Acabou para este aluno? (todas aceitas ou sem tentativas restantes)
    progresso = _progresso(db, aluno)
    concluida = _concluiu_tudo(progresso, max_tent)
    if concluida and aluno.finalizado_em is None:
        aluno.finalizado_em = agora_utc()
        db.commit()

    return SubmissaoOut(
        id=sub.id,
        tentativa=sub.tentativa,
        tentativas_restantes=max(0, max_tent - (usadas + 1)),
        status=r.status,
        casos_aprovados=r.casos_aprovados,
        casos_total=r.casos_total,
        tempo_execucao_ms=r.tempo_max_ms,
        mensagem=r.mensagem_publica,
        prova_concluida=concluida,
        percentual=percentual(r.aproveitamento),
        melhor_percentual=next((p.percentual for p in progresso if p.questao_id == questao.id), 0),
    )


def _submissao_ja_feita(db: DB, aluno: Aluno, sub: Submissao) -> SubmissaoOut:
    usadas = (
        db.scalar(
            select(func.count())
            .select_from(Submissao)
            .where(Submissao.aluno_id == aluno.id, Submissao.questao_id == sub.questao_id)
        )
        or 0
    )
    mensagem = None
    if sub.status is StatusSubmissao.COMPILATION_ERROR and sub.stderr:
        mensagem = sub.stderr[-2000:]
    elif sub.status is StatusSubmissao.RUNTIME_ERROR and sub.stderr:
        mensagem = _nome_excecao(sub.stderr)
    return SubmissaoOut(
        id=sub.id,
        tentativa=sub.tentativa,
        tentativas_restantes=max(0, aluno.sala.max_tentativas - usadas),
        status=sub.status,
        casos_aprovados=sub.casos_aprovados,
        casos_total=sub.casos_total,
        tempo_execucao_ms=sub.tempo_execucao_ms,
        mensagem=mensagem,
        prova_concluida=aluno.finalizado_em is not None,
        percentual=percentual(sub.aproveitamento),
        melhor_percentual=next((p.percentual for p in _progresso(db, aluno) if p.questao_id == sub.questao_id), 0),
    )


def limpar_pendentes_orfaos(db: DB, idade_s: int = 300) -> int:
    """Envios 'pending' há mais de 5 min nunca vão terminar (ex.: o banco caiu no meio): remove e
    assim devolve a tentativa ao aluno. Um envio legítimo leva no máximo ~2 min (fila + execução)."""
    limite = agora_utc() - timedelta(seconds=idade_s)
    orfaos = list(
        db.scalars(select(Submissao).where(Submissao.status == StatusSubmissao.PENDENTE, Submissao.criado_em < limite))
    )
    for sub in orfaos:
        db.delete(sub)
    db.commit()
    return len(orfaos)


# ---------------------------------------------------------------- anti-cheat
def _estado(db: DB, aluno: Aluno) -> EstadoAntiCheatOut:
    total = db.scalar(select(func.count()).select_from(Infracao).where(Infracao.aluno_id == aluno.id)) or 0
    return EstadoAntiCheatOut(
        pausado=aluno.pausado,
        bloqueado=aluno.bloqueado,
        motivo_bloqueio=aluno.motivo_bloqueio if aluno.bloqueado else None,
        total_infracoes=total,
    )


def motivo_bloqueio_automatico(db: DB, aluno: Aluno, limite: int) -> str:
    """Ex.: "Bloqueio automático: atingiu o limite de 3 infrações (2× Saiu da tela cheia, 1× Captura de tela)."."""
    contagem = db.execute(
        select(Infracao.tipo, func.count()).where(Infracao.aluno_id == aluno.id).group_by(Infracao.tipo)
    ).all()
    partes = ", ".join(
        f"{n}× {INFRACAO_PT.get(tipo, str(tipo))}" for tipo, n in sorted(contagem, key=lambda t: (-t[1], str(t[0])))
    )
    plural = "infração" if limite == 1 else "infrações"
    return f"Bloqueio automático: atingiu o limite de {limite} {plural} ({partes})."


@router.post("/aluno/infracoes", response_model=EstadoAntiCheatOut)
def registrar_infracao(dados: InfracaoIn, aluno: AlunoAtual, db: DB) -> EstadoAntiCheatOut:
    # Fora da prova (tempo esgotado, entregue) sair da tela cheia é o esperado: não é infração.
    if aluno.finalizado_em is not None or aluno.sala.situacao() is not SituacaoSala.EM_ANDAMENTO:
        return _estado(db, aluno)
    # Classe (aula) não tem anti-cheat: nada é registrado nem pausa.
    if aluno.sala.classe:
        return _estado(db, aluno)
    db.add(Infracao(aluno_id=aluno.id, tipo=dados.tipo, detalhes=dados.detalhes))
    aluno.pausado = True
    db.flush()
    estado = _estado(db, aluno)
    limite = aluno.sala.max_infracoes
    bloqueou_agora = bool(limite and estado.total_infracoes >= limite and not aluno.bloqueado)
    if bloqueou_agora:
        aluno.bloqueado = True
        aluno.motivo_bloqueio = motivo_bloqueio_automatico(db, aluno, limite)
    db.commit()
    if bloqueou_agora:
        registrar(
            db,
            None,
            "aluno.bloquear",
            f"Bloqueou automaticamente o aluno {aluno.nome_completo} (RA {aluno.ra}). {aluno.motivo_bloqueio}",
            sala_id=aluno.sala_id,
            alvo_tipo="aluno",
            alvo_id=aluno.id,
            nome_sem_usuario="Sistema",
        )
    return _estado(db, aluno)


@router.post("/aluno/retomar", response_model=EstadoAntiCheatOut)
def retomar(aluno: AlunoAtual, db: DB) -> EstadoAntiCheatOut:
    """Chamado pelo front quando o aluno volta à tela cheia. Bloqueados não chegam aqui (403).

    O servidor não tem como saber se o navegador está mesmo em tela cheia. Por isso, se a sala
    exige liberação do professor, a retomada pelo aluno é recusada e só o painel despausa.
    """
    if aluno.pausado and aluno.sala.exigir_liberacao_professor:
        raise HTTPException(status.HTTP_423_LOCKED, "Aguardando liberação do professor")
    aluno.pausado = False
    db.commit()
    return _estado(db, aluno)


@router.get("/aluno/estado", response_model=EstadoAlunoOut)
def estado(aluno: AlunoMesmoBloqueado, db: DB) -> EstadoAlunoOut:
    """Consulta leve para polling (pausa/liberação, fim da prova, sincronizar relógio).

    Chamada a cada 5 s por aluno: só ESCREVE o "último acesso" a cada 15 s (o painel considera
    online quem acessou nos últimos 20 s). Antes, toda consulta fazia um commit."""
    sala = aluno.sala
    agora = agora_utc()
    if aluno.ultimo_acesso_em is None or agora - como_utc(aluno.ultimo_acesso_em) > timedelta(seconds=15):
        aluno.ultimo_acesso_em = agora
        db.commit()
    ids = db.scalars(select(SalaQuestao.questao_id).where(SalaQuestao.sala_id == sala.id).order_by(SalaQuestao.ordem))
    return EstadoAlunoOut(
        versao_questoes=",".join(map(str, ids)),
        **_estado(db, aluno).model_dump(),
        situacao=sala.situacao(),
        agora=agora_utc(),
        fim_em=sala.fim_em,
        exigir_liberacao_professor=sala.exigir_liberacao_professor,
        finalizado=aluno.finalizado_em is not None,
        ancora=_ancora(aluno),
    )


# ---------------------------------------------------------------- modo offline
def relatorio_out(rel) -> RelatorioSincronizacaoOut:
    return RelatorioSincronizacaoOut(
        aluno_id=rel.aluno_id,
        aluno_nome=rel.aluno_nome,
        aceitos=rel.aceitos,
        interrompido=rel.interrompido,
        itens=[i.__dict__ for i in rel.itens],
    )


# Sincronizações são pesadas (julgam vários envios): no máximo 1 por aluno e 4 no servidor ao mesmo
# tempo. O excedente recebe 503 e o navegador tenta de novo no próximo ciclo (a cada 5 s).
_sincronizando: set[int] = set()
_vagas_sincronizacao = threading.BoundedSemaphore(4)


@router.post("/aluno/sincronizar", response_model=RelatorioSincronizacaoOut)
def sincronizar(pacote: dict, aluno: AlunoAtual, db: DB, judge: Judge) -> RelatorioSincronizacaoOut:
    """A internet voltou: o navegador envia os envios feitos offline (assinados e encadeados).

    Vale mesmo depois do fim da prova, mas só são aceitos envios FEITOS antes do fim."""
    with _ultimo_lock:
        if aluno.id in _sincronizando:
            raise HTTPException(status.HTTP_409_CONFLICT, "Sincronização já em andamento")
        _sincronizando.add(aluno.id)
    try:
        if not _vagas_sincronizacao.acquire(blocking=False):
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Muitas sincronizações agora; tentando de novo")
        try:
            rel = processar_pacote(db, judge, aluno, pacote, OrigemEnvio.OFFLINE)
        except PacoteInvalido as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
        finally:
            _vagas_sincronizacao.release()
    finally:
        with _ultimo_lock:
            _sincronizando.discard(aluno.id)
    return relatorio_out(rel)


# ---------------------------------------------------------------- rascunho de código no servidor
_ultimo_rascunho: dict[int, float] = {}


@router.put("/aluno/questoes/{questao_id}/rascunho", response_model=RascunhoOut)
def salvar_rascunho(questao_id: int, dados: SalvarRascunhoIn, aluno: AlunoAtual, db: DB) -> RascunhoOut:
    """Guarda o código (sem enviar) no servidor: se o aluno trocar de computador, ele volta.
    Não conta como tentativa e não vale nota."""
    sala = aluno.sala
    if sala.situacao() is not SituacaoSala.EM_ANDAMENTO or aluno.finalizado_em is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "A prova não está em andamento")
    agora_mono = time.monotonic()
    with _ultimo_lock:  # no máximo 1 salvamento por segundo por aluno
        if agora_mono - _ultimo_rascunho.get(aluno.id, 0.0) < 1.0:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Aguarde um instante para salvar de novo")
        _ultimo_rascunho[aluno.id] = agora_mono
    questao = _questao_da_sala(db, sala.id, questao_id)
    r = db.get(RascunhoCodigo, (aluno.id, questao.id))
    agora = agora_utc()
    if r is None:
        r = RascunhoCodigo(aluno_id=aluno.id, questao_id=questao.id, codigo=dados.codigo, atualizado_em=agora)
        db.add(r)
    else:
        r.codigo, r.atualizado_em = dados.codigo, agora
    try:
        db.commit()
    except IntegrityError:  # dois salvamentos simultâneos da mesma questão: vale o que entrou
        db.rollback()
    return RascunhoOut(codigo=dados.codigo, atualizado_em=agora)


# Tolerância para o salvamento final chegar (o relógio do aluno e a rede atrasam alguns segundos).
TOLERANCIA_SALVAMENTO_FINAL = timedelta(seconds=60)


@router.put("/aluno/rascunhos/final", status_code=status.HTTP_204_NO_CONTENT)
def salvar_rascunhos_finais(dados: RascunhosFinaisIn, aluno: AlunoAtual, db: DB) -> Response:
    """Chamado quando o tempo acaba: guarda o código de TODAS as questões de uma vez.

    Aceito até 60 s depois do fim. É deste código que sai o envio final automático de quem não
    entregou a prova (app/services/envio_final.py)."""
    sala = aluno.sala
    agora = agora_utc()
    fim = como_utc(sala.fim_em)
    if aluno.finalizado_em is not None or agora < como_utc(sala.inicio_em) or agora > fim + TOLERANCIA_SALVAMENTO_FINAL:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Fora do horário da prova")
    validas = set(db.scalars(select(SalaQuestao.questao_id).where(SalaQuestao.sala_id == sala.id)))
    momento = min(agora, fim)
    for item in dados.rascunhos:
        if item.questao_id not in validas:
            continue
        r = db.get(RascunhoCodigo, (aluno.id, item.questao_id))
        if r is None:
            db.add(
                RascunhoCodigo(aluno_id=aluno.id, questao_id=item.questao_id, codigo=item.codigo, atualizado_em=momento)
            )
        else:
            r.codigo, r.atualizado_em = item.codigo, momento
    aluno.ultimo_acesso_em = agora  # estava conectado no fim
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
