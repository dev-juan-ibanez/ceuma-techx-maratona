"""Rotas do professor: banco de questões, salas, acompanhamento ao vivo, placar e relatórios.

Todas exigem JWT de professor, e todo recurso é filtrado por `professor_id`: um professor
nunca enxerga nem altera questões/salas de outro (proteção contra IDOR).
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.api.deps import DB, Judge, ProfessorAtual
from app.api.routes.aluno import relatorio_out
from app.core.nota import calcular_nota, melhor_por_questao, percentual
from app.core.offline import PacoteInvalido
from app.core.permissoes import dono_para_criar, eh_dono, exigir_pode_excluir, filtro_dono, filtro_questao_visivel
from app.core.security import gerar_codigo_sala, hash_token
from app.judge import SandboxError
from app.models import (
    Aluno,
    CasoTeste,
    Infracao,
    OrigemEnvio,
    Papel,
    Professor,
    Questao,
    RascunhoCodigo,
    Sala,
    SalaQuestao,
    SituacaoSala,
    StatusSubmissao,
    Submissao,
)
from app.models.base import agora_utc, como_utc
from app.reports import (
    COLUNAS_EXPORTACAO,
    gerar_csv_exportacao,
    gerar_csv_infracoes,
    gerar_csv_notas,
    gerar_csv_submissoes,
    gerar_pdf,
    montar_placar,
)
from app.schemas.aluno import RelatorioSincronizacaoOut
from app.schemas.professor import (
    MAX_DURACAO_MARATONA,
    MSG_DURACAO,
    AlunoPainelOut,
    BloquearAlunoIn,
    CasoTestadoOut,
    CasoTesteOut,
    DefinirQuestoesIn,
    EncerrarAlunoIn,
    InfracaoOut,
    MembroOut,
    NotaProfessorIn,
    PlacarLinhaOut,
    QuestaoIn,
    QuestaoOut,
    QuestaoResumoOut,
    SalaIn,
    SalaOut,
    SalaPatch,
    SalaQuestaoOut,
    SubmissaoProfOut,
    TestarSolucaoIn,
    TestarSolucaoOut,
)
from app.services.auditoria import registrar
from app.services.envio_final import enviar_do_aluno
from app.services.sincronizacao import processar_pacote

router = APIRouter(prefix="/api/professor", tags=["professor"])


# ================================================================== helpers
def _questao_do_prof(db: DB, prof: Professor, questao_id: int, *, so_dono: bool = False) -> Questao:
    """Questão que o usuário enxerga (as dele + as públicas). `so_dono`: exige ser dono (excluir)."""
    filtro = filtro_dono(Questao.professor_id, prof) if so_dono else filtro_questao_visivel(prof)
    q = db.scalar(select(Questao).where(Questao.id == questao_id, filtro).options(selectinload(Questao.casos)))
    if q is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Questão não encontrada")
    return q


def _sala_do_prof(db: DB, prof: Professor, sala_id: int) -> Sala:
    s = db.scalar(
        select(Sala)
        .where(Sala.id == sala_id, filtro_dono(Sala.professor_id, prof))
        .options(selectinload(Sala.questoes).selectinload(SalaQuestao.questao))
    )
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sala não encontrada")
    return s


def _exigir_sala_nao_encerrada(s: Sala) -> None:
    """Depois que a maratona acaba, as ações sobre os alunos ficam bloqueadas (reabrir libera de novo)."""
    if s.situacao() is SituacaoSala.ENCERRADA:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A maratona já foi encerrada: as ações sobre os alunos estão bloqueadas"
        )


def _aluno_da_sala(db: DB, sala: Sala, aluno_id: int) -> Aluno:
    a = db.scalar(select(Aluno).where(Aluno.id == aluno_id, Aluno.sala_id == sala.id))
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aluno não encontrado nesta sala")
    return a


def _questao_out(q: Questao, prof: Professor) -> QuestaoOut:
    return QuestaoOut(
        id=q.id,
        titulo=q.titulo,
        descricao=q.descricao,
        formato_entrada=q.formato_entrada,
        formato_saida=q.formato_saida,
        limite_tempo_ms=q.limite_tempo_ms,
        limite_memoria_mb=q.limite_memoria_mb,
        rascunho=q.rascunho,
        professor_id=q.professor_id,
        professor_nome=q.professor.nome,
        criado_em=como_utc(q.criado_em),
        nivel=q.nivel,
        temas=q.temas or [],
        privada=q.privada,
        minha=eh_dono(prof, q.professor_id),
        casos=[
            CasoTesteOut(
                id=c.id, ordem=c.ordem, entrada=c.entrada, saida_esperada=c.saida_esperada, eh_exemplo=c.eh_exemplo
            )
            for c in q.casos
        ],
    )


def _sala_out(db: DB, s: Sala) -> SalaOut:
    total = db.scalar(select(func.count()).select_from(Aluno).where(Aluno.sala_id == s.id)) or 0
    return SalaOut(
        id=s.id,
        codigo=s.codigo,
        senha=s.senha,
        nome=s.nome,
        inicio_em=como_utc(s.inicio_em),
        abre_em=s.abre_em,
        fim_em=s.fim_em,
        duracao_minutos=s.duracao_minutos,
        ativa=s.ativa,
        situacao=s.situacao(),
        max_tentativas=s.max_tentativas,
        max_infracoes=s.max_infracoes,
        exigir_liberacao_professor=s.exigir_liberacao_professor,
        embaralhar_questoes=s.embaralhar_questoes,
        primeira_aquecimento=s.primeira_aquecimento,
        encerrada_em=como_utc(s.encerrada_em) if s.encerrada_em else None,
        cursos=s.cursos,
        rascunho=s.rascunho,
        tipo=s.tipo,
        equipe_min=s.equipe_min,
        equipe_max=s.equipe_max,
        geo_lat=s.geo_lat,
        geo_lng=s.geo_lng,
        geo_raio_m=s.geo_raio_m,
        geo_descricao=s.geo_descricao,
        professor_id=s.professor_id,
        professor_nome=s.professor.nome,
        criado_em=como_utc(s.criado_em) if s.criado_em else None,
        total_alunos=total,
        questoes=[
            SalaQuestaoOut(questao_id=sq.questao_id, numero=sq.numero, titulo=sq.questao.titulo) for sq in s.questoes
        ],
    )


def _ts(dt: datetime | None) -> datetime | None:
    return como_utc(dt) if dt else None


# ================================================================== questões
@router.get("/questoes", response_model=list[QuestaoResumoOut])
def listar_questoes(prof: ProfessorAtual, db: DB) -> list[QuestaoResumoOut]:
    qs = db.scalars(
        select(Questao)
        .where(filtro_questao_visivel(prof))
        .order_by(Questao.id.desc())
        .options(selectinload(Questao.casos))
    )
    return [
        QuestaoResumoOut(
            id=q.id,
            titulo=q.titulo,
            limite_tempo_ms=q.limite_tempo_ms,
            limite_memoria_mb=q.limite_memoria_mb,
            total_casos=len(q.casos),
            total_exemplos=sum(1 for c in q.casos if c.eh_exemplo),
            rascunho=q.rascunho,
            professor_nome=q.professor.nome,
            criado_em=como_utc(q.criado_em),
            nivel=q.nivel,
            temas=q.temas or [],
            privada=q.privada,
            minha=eh_dono(prof, q.professor_id),
        )
        for q in qs
    ]


def _aplicar_questao(q: Questao, dados: QuestaoIn, *, pode_privacidade: bool = True) -> None:
    q.titulo = dados.titulo
    q.descricao = dados.descricao
    q.formato_entrada = dados.formato_entrada
    q.formato_saida = dados.formato_saida
    q.limite_tempo_ms = dados.limite_tempo_ms
    q.limite_memoria_mb = dados.limite_memoria_mb
    q.rascunho = dados.rascunho
    q.nivel = dados.nivel
    q.temas = list(dados.temas)
    if pode_privacidade:  # quem não é dono edita uma questão pública, mas não a torna privada
        q.privada = dados.privada
    q.casos = [
        CasoTeste(entrada=c.entrada, saida_esperada=c.saida_esperada, eh_exemplo=c.eh_exemplo, ordem=i)
        for i, c in enumerate(dados.casos)
    ]


@router.post("/questoes", response_model=QuestaoOut, status_code=status.HTTP_201_CREATED)
def criar_questao(dados: QuestaoIn, prof: ProfessorAtual, db: DB) -> QuestaoOut:
    q = Questao(professor_id=dono_para_criar(db, prof, dados.professor_id))
    _aplicar_questao(q, dados)
    db.add(q)
    db.commit()
    registrar(
        db,
        prof,
        "questao.criar",
        f'Criou a questão "{q.titulo}"' + (" (rascunho)" if q.rascunho else ""),
        alvo_tipo="questao",
        alvo_id=q.id,
    )
    return _questao_out(q, prof)


@router.get("/questoes/{questao_id}", response_model=QuestaoOut)
def obter_questao(questao_id: int, prof: ProfessorAtual, db: DB) -> QuestaoOut:
    return _questao_out(_questao_do_prof(db, prof, questao_id), prof)


@router.put("/questoes/{questao_id}", response_model=QuestaoOut)
def atualizar_questao(questao_id: int, dados: QuestaoIn, prof: ProfessorAtual, db: DB) -> QuestaoOut:
    q = _questao_do_prof(db, prof, questao_id)
    if dados.rascunho and not q.rascunho:
        em_uso = db.scalar(select(func.count()).select_from(SalaQuestao).where(SalaQuestao.questao_id == q.id))
        if em_uso:
            raise HTTPException(status.HTTP_409_CONFLICT, "Esta questão está numa sala: não pode voltar a ser rascunho")
    era_rascunho, era_privada = q.rascunho, q.privada
    dono = eh_dono(prof, q.professor_id)
    _aplicar_questao(q, dados, pode_privacidade=dono)
    db.commit()
    acao, verbo = ("questao.publicar", "Publicou") if era_rascunho and not q.rascunho else ("questao.editar", "Editou")
    extra = ""
    if q.privada != era_privada:
        extra = " e a tornou privada" if q.privada else " e a tornou pública"
    if not dono:
        extra += f" (questão pública de {q.professor.nome})"
    registrar(db, prof, acao, f'{verbo} a questão "{q.titulo}"{extra}', alvo_tipo="questao", alvo_id=q.id)
    return _questao_out(q, prof)


@router.delete("/questoes/{questao_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_questao(questao_id: int, prof: ProfessorAtual, db: DB) -> Response:
    exigir_pode_excluir(prof)
    q = _questao_do_prof(db, prof, questao_id, so_dono=True)
    em_uso = db.scalar(select(func.count()).select_from(SalaQuestao).where(SalaQuestao.questao_id == q.id))
    com_envios = db.scalar(select(func.count()).select_from(Submissao).where(Submissao.questao_id == q.id))
    if em_uso or com_envios:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Questão em uso por uma sala ou com envios; não pode ser excluída"
        )
    titulo, qid = q.titulo, q.id
    db.delete(q)
    db.commit()
    registrar(db, prof, "questao.excluir", f'Excluiu a questão "{titulo}"', alvo_tipo="questao", alvo_id=qid)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/questoes/{questao_id}/testar", response_model=TestarSolucaoOut)
def testar_solucao(
    questao_id: int, dados: TestarSolucaoIn, prof: ProfessorAtual, db: DB, judge: Judge
) -> TestarSolucaoOut:
    """Roda a solução de referência do professor em todos os casos (valida o gabarito)."""
    q = _questao_do_prof(db, prof, questao_id)
    casos = [(c.entrada, c.saida_esperada) for c in q.casos]
    exemplos = [c.eh_exemplo for c in q.casos]
    if not casos:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Adicione e salve casos de teste antes de testar")
    tempo, mem = q.limite_tempo_ms, q.limite_memoria_mb
    db.rollback()
    try:
        # Roda TODOS os casos (o "Enviar" do aluno para no primeiro erro; aqui o professor quer ver
        # exatamente quais casos do gabarito não batem).
        resultados = judge.executar(dados.codigo, casos, tempo, mem)
    except SandboxError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Juiz indisponível") from exc
    corta = lambda t, n=2000: (t or "")[:n]  # noqa: E731
    por_caso = [
        CasoTestadoOut(
            numero=i + 1,
            exemplo=exemplos[i],
            status=r.status or StatusSubmissao.RUNTIME_ERROR,
            entrada=corta(r.entrada),
            esperada=corta(r.saida_esperada),
            obtida=corta(r.stdout),
            tempo_ms=r.tempo_ms,
            stderr=corta(r.stderr, 4000) or None,
        )
        for i, r in enumerate(resultados)
    ]
    aprovados = sum(1 for c in por_caso if c.status is StatusSubmissao.ACCEPTED)
    primeiro_erro = next((c for c in por_caso if c.status is not StatusSubmissao.ACCEPTED), None)
    return TestarSolucaoOut(
        status=primeiro_erro.status if primeiro_erro else StatusSubmissao.ACCEPTED,
        casos_aprovados=aprovados,
        casos_total=len(casos),
        tempo_max_ms=max((c.tempo_ms for c in por_caso), default=0),
        stderr=primeiro_erro.stderr if primeiro_erro else None,
        casos=por_caso,
    )


# ================================================================== salas
@router.get("/salas", response_model=list[SalaOut])
def listar_salas(prof: ProfessorAtual, db: DB) -> list[SalaOut]:
    salas = db.scalars(
        select(Sala)
        .where(filtro_dono(Sala.professor_id, prof))
        .order_by(Sala.inicio_em.desc())
        .options(selectinload(Sala.questoes).selectinload(SalaQuestao.questao))
    )
    return [_sala_out(db, s) for s in salas]


@router.post("/salas", response_model=SalaOut, status_code=status.HTTP_201_CREATED)
def criar_sala(dados: SalaIn, prof: ProfessorAtual, db: DB) -> SalaOut:
    dono = dono_para_criar(db, prof, dados.professor_id)
    if len(set(dados.questao_ids)) != len(dados.questao_ids):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Questão repetida na prova")
    _validar_questoes_para_sala(db, prof, dados.questao_ids)
    for _ in range(10):  # colisão é raríssima (31^6 códigos), mas tratada
        sala = Sala(
            professor_id=dono,
            codigo=gerar_codigo_sala(),
            senha=gerar_codigo_sala(),
            **dados.model_dump(exclude={"professor_id", "questao_ids"}),
            questoes=[SalaQuestao(questao_id=qid, ordem=i) for i, qid in enumerate(dados.questao_ids)],
        )
        _regras_do_tipo(sala)
        db.add(sala)
        try:
            db.commit()
            registrar(
                db,
                prof,
                "sala.criar",
                f'Criou a sala "{sala.nome}" ({sala.codigo})'
                + (f" com {len(dados.questao_ids)} questão(ões)" if dados.questao_ids else "")
                + (" como rascunho" if sala.rascunho else "")
                + (f" ({_ROTULO_TIPO[sala.tipo]})" if sala.tipo != "individual" else ""),
                sala_id=sala.id,
            )
            return _sala_out(db, _sala_do_prof(db, prof, sala.id))
        except IntegrityError:
            db.rollback()
    raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Não foi possível gerar um código único")


@router.get("/salas/{sala_id}", response_model=SalaOut)
def obter_sala(sala_id: int, prof: ProfessorAtual, db: DB) -> SalaOut:
    return _sala_out(db, _sala_do_prof(db, prof, sala_id))


@router.patch("/salas/{sala_id}", response_model=SalaOut)
def atualizar_sala(sala_id: int, dados: SalaPatch, prof: ProfessorAtual, db: DB) -> SalaOut:
    s = _sala_do_prof(db, prof, sala_id)
    campos = dados.model_dump(exclude_unset=True)
    if campos.get("rascunho") is True and not s.rascunho:
        if db.scalar(select(func.count()).select_from(Aluno).where(Aluno.sala_id == s.id)):
            raise HTTPException(status.HTTP_409_CONFLICT, "A sala já tem alunos: não pode voltar a ser rascunho")
    if campos.get("rascunho") is False and s.rascunho:
        _validar_publicacao(s)
    if "embaralhar_questoes" in campos and campos["embaralhar_questoes"] is not None:
        if campos["embaralhar_questoes"] != s.embaralhar_questoes and db.scalar(
            select(func.count()).select_from(Aluno).where(Aluno.sala_id == s.id)
        ):
            raise HTTPException(
                status.HTTP_409_CONFLICT, "A ordem das questões não pode mudar depois que alunos entraram na sala"
            )
    if campos.get("tipo") not in (None, s.tipo) and db.scalar(
        select(func.count()).select_from(Aluno).where(Aluno.sala_id == s.id)
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "O tipo da sala não pode mudar depois que alunos entraram")
    # Local da prova: os três campos juntos (valores para ligar, null para desligar).
    if any(c in campos for c in _GEO):
        trio = [campos.get(c) for c in _GEO]
        if not (all(v is not None for v in trio) or all(v is None for v in trio)) or not all(c in campos for c in _GEO):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "Para limitar pelo local, informe latitude, longitude e raio"
            )
    # max_infracoes e o local podem ser enviados como null para desligar.
    mudancas: dict = {}
    for campo, valor in campos.items():
        if valor is None and campo not in _PODEM_SER_NULOS:
            continue
        antes = getattr(s, campo)
        if antes != valor and not (
            isinstance(antes, datetime) and isinstance(valor, datetime) and como_utc(antes) == como_utc(valor)
        ):
            mudancas[campo] = {"de": _valor_log(antes), "para": _valor_log(valor)}
        setattr(s, campo, valor)
    if s.em_equipe:
        s.equipe_min = s.equipe_min or 2
        s.equipe_max = s.equipe_max or max(3, s.equipe_min)
        if s.equipe_min > s.equipe_max:
            db.rollback()
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, "O mínimo de membros da equipe não pode passar do máximo"
            )
    if not s.classe and s.duracao_minutos > MAX_DURACAO_MARATONA:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, MSG_DURACAO)
    _regras_do_tipo(s)
    db.commit()
    if mudancas:
        nomes = ", ".join(dict.fromkeys(_ROTULOS_SALA.get(c, c) for c in mudancas))
        registrar(db, prof, "sala.editar", f"Alterou: {nomes}", sala_id=s.id, detalhes=mudancas)
    return _sala_out(db, s)


_ROTULOS_SALA = {
    "nome": "nome",
    "inicio_em": "início",
    "duracao_minutos": "duração",
    "ativa": "ativa",
    "rascunho": "rascunho",
    "max_tentativas": "máx. de envios",
    "max_infracoes": "máx. de infrações",
    "exigir_liberacao_professor": "liberação pelo professor",
    "embaralhar_questoes": "embaralhar questões",
    "primeira_aquecimento": "1ª questão de aquecimento",
    "cursos": "cursos",
    "tipo": "tipo",
    "equipe_min": "tamanho da equipe",
    "equipe_max": "tamanho da equipe",
    "geo_lat": "local da prova",
    "geo_lng": "local da prova",
    "geo_raio_m": "raio do local",
    "geo_descricao": "descrição do local",
}
_GEO = ("geo_lat", "geo_lng", "geo_raio_m")
_ROTULO_TIPO = {"individual": "maratona individual", "equipe": "maratona em equipe", "classe": "classe"}


def _regras_do_tipo(s: Sala) -> None:
    """Classe não tem anti-cheat (nem limite de infrações); só a equipe tem tamanho de equipe."""
    if s.classe:
        s.max_infracoes = None
        s.exigir_liberacao_professor = False
    if not s.em_equipe:
        s.equipe_min = s.equipe_max = None


_PODEM_SER_NULOS = {"max_infracoes", *_GEO, "geo_descricao"}


def _valor_log(v: object) -> object:
    if isinstance(v, datetime):
        return como_utc(v).isoformat()
    if isinstance(v, list | tuple):
        return list(v)
    return v


@router.post("/salas/{sala_id}/duplicar", response_model=SalaOut, status_code=status.HTTP_201_CREATED)
def duplicar_sala(sala_id: int, prof: ProfessorAtual, db: DB) -> SalaOut:
    """Mesma prova (questões, regras, cursos) para outra turma: novo código e nova senha.
    A cópia nasce como RASCUNHO, agendada para amanhã no mesmo horário; ajuste e publique."""
    s = _sala_do_prof(db, prof, sala_id)
    inicio = como_utc(s.inicio_em)
    amanha = agora_utc() + timedelta(days=1)
    for _ in range(10):
        copia = Sala(
            professor_id=s.professor_id,  # a cópia continua do mesmo professor responsável
            codigo=gerar_codigo_sala(),
            senha=gerar_codigo_sala(),
            nome=f"{s.nome} (cópia)"[:120],
            inicio_em=amanha.replace(hour=inicio.hour, minute=inicio.minute, second=0, microsecond=0),
            duracao_minutos=s.duracao_minutos,
            ativa=True,
            rascunho=True,
            max_tentativas=s.max_tentativas,
            max_infracoes=s.max_infracoes,
            exigir_liberacao_professor=s.exigir_liberacao_professor,
            embaralhar_questoes=s.embaralhar_questoes,
            primeira_aquecimento=s.primeira_aquecimento,
            cursos=list(s.cursos),
            tipo=s.tipo,
            equipe_min=s.equipe_min,
            equipe_max=s.equipe_max,
            geo_lat=s.geo_lat,
            geo_lng=s.geo_lng,
            geo_raio_m=s.geo_raio_m,
            geo_descricao=s.geo_descricao,
            questoes=[SalaQuestao(questao_id=sq.questao_id, ordem=sq.ordem) for sq in s.questoes],
        )
        db.add(copia)
        try:
            db.commit()
            registrar(
                db,
                prof,
                "sala.duplicar",
                f'Duplicou a sala "{s.nome}" ({s.codigo})',
                sala_id=s.id,
                alvo_tipo="sala",
                alvo_id=copia.id,
            )
            registrar(db, prof, "sala.criar", f'Criada como cópia de "{s.nome}" ({s.codigo})', sala_id=copia.id)
            return _sala_out(db, _sala_do_prof(db, prof, copia.id))
        except IntegrityError:
            db.rollback()
    raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Não foi possível gerar um código único")


@router.post("/salas/{sala_id}/nova-senha", response_model=SalaOut)
def nova_senha(sala_id: int, prof: ProfessorAtual, db: DB) -> SalaOut:
    """Gera outra senha (ex.: vazou). Quem já entrou continua na sala."""
    s = _sala_do_prof(db, prof, sala_id)
    s.senha = gerar_codigo_sala()
    db.commit()
    registrar(db, prof, "sala.nova_senha", "Gerou uma nova senha da sala", sala_id=s.id)
    return _sala_out(db, s)


def _validar_publicacao(s: Sala) -> None:
    if not s.questoes:
        raise HTTPException(status.HTTP_409_CONFLICT, "Adicione ao menos uma questão antes de publicar")
    rascunhos = [sq.questao.titulo for sq in s.questoes if sq.questao.rascunho]
    if rascunhos:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Publique antes as questões em rascunho: {', '.join(rascunhos)}")


@router.post("/salas/{sala_id}/publicar", response_model=SalaOut)
def publicar_sala(sala_id: int, prof: ProfessorAtual, db: DB) -> SalaOut:
    """Tira a sala do rascunho: a partir de agora o código e a senha funcionam (no horário)."""
    s = _sala_do_prof(db, prof, sala_id)
    _validar_publicacao(s)
    s.rascunho = False
    s.ativa = True
    db.commit()
    registrar(db, prof, "sala.publicar", "Publicou a sala", sala_id=s.id)
    return _sala_out(db, s)


@router.post("/salas/{sala_id}/iniciar", response_model=SalaOut)
def iniciar_sala(sala_id: int, prof: ProfessorAtual, db: DB) -> SalaOut:
    s = _sala_do_prof(db, prof, sala_id)
    _validar_publicacao(s)
    reabrindo = s.encerrada_em is not None
    s.rascunho = False  # iniciar publica
    s.inicio_em = agora_utc()
    s.ativa = True
    s.encerrada_em = None
    s.envio_final_em = None  # no novo fim, o envio final automático roda de novo
    db.commit()
    if reabrindo:
        registrar(db, prof, "sala.reabrir", "Reabriu a sala (o tempo recomeçou agora)", sala_id=s.id)
    else:
        registrar(db, prof, "sala.iniciar", "Iniciou a sala agora", sala_id=s.id)
    return _sala_out(db, s)


@router.post("/salas/{sala_id}/encerrar", response_model=SalaOut)
def encerrar_sala(sala_id: int, prof: ProfessorAtual, db: DB) -> SalaOut:
    s = _sala_do_prof(db, prof, sala_id)
    s.encerrada_em = agora_utc()
    db.commit()
    registrar(db, prof, "sala.encerrar", "Encerrou a sala", sala_id=s.id)
    return _sala_out(db, s)


def _validar_questoes_para_sala(
    db: DB, prof: Professor, questao_ids: list[int], ja_na_sala: frozenset[int] = frozenset()
) -> None:
    """Todas existem, o usuário tem acesso e nenhuma está em rascunho.

    As que JÁ estão na sala continuam valendo mesmo que o dono as tenha tornado privadas depois."""
    if not questao_ids:
        return
    validas = set(db.scalars(select(Questao.id).where(Questao.id.in_(questao_ids), filtro_questao_visivel(prof)))) | (
        set(questao_ids) & ja_na_sala
    )
    if validas != set(questao_ids):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Questão inexistente ou sem acesso")
    rascunhos = list(db.scalars(select(Questao.titulo).where(Questao.id.in_(questao_ids), Questao.rascunho.is_(True))))
    if rascunhos:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Publique antes de usar numa sala (rascunho): {', '.join(rascunhos)}"
        )


@router.put("/salas/{sala_id}/questoes", response_model=SalaOut)
def definir_questoes(sala_id: int, dados: DefinirQuestoesIn, prof: ProfessorAtual, db: DB) -> SalaOut:
    s = _sala_do_prof(db, prof, sala_id)
    antes = [sq.questao_id for sq in s.questoes]
    _validar_questoes_para_sala(db, prof, dados.questao_ids, frozenset(antes))
    s.questoes.clear()
    db.flush()  # remove antes de inserir, para não violar UNIQUE(sala, ordem)
    s.questoes.extend(SalaQuestao(questao_id=qid, ordem=i) for i, qid in enumerate(dados.questao_ids))
    db.commit()
    if antes != list(dados.questao_ids):
        n = len(dados.questao_ids)
        rotulo = "1 questão" if n == 1 else f"{n} questões"
        registrar(
            db,
            prof,
            "sala.questoes",
            f"Definiu as questões da sala ({rotulo})",
            sala_id=sala_id,
            detalhes={"antes": antes, "depois": list(dados.questao_ids)},
        )
    db.expire(s)
    return _sala_out(db, _sala_do_prof(db, prof, sala_id))


@router.delete("/salas/{sala_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_sala(sala_id: int, prof: ProfessorAtual, db: DB) -> Response:
    """Quem pode excluir:
    - admin: qualquer sala, mesmo com alunos (apaga junto alunos, envios, infrações e rascunhos);
    - professor: só a sala em RASCUNHO (que nunca recebeu alunos);
    - monitor: nenhuma.
    A auditoria guarda o registro da exclusão (com as quantidades apagadas)."""
    exigir_pode_excluir(prof)
    s = _sala_do_prof(db, prof, sala_id)
    if prof.papel is not Papel.ADMIN and not s.rascunho:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Professores só excluem salas em rascunho. Para excluir esta, peça a um administrador.",
        )
    ids_alunos = list(db.scalars(select(Aluno.id).where(Aluno.sala_id == s.id)))
    n_envios = db.scalar(select(func.count()).select_from(Submissao).where(Submissao.sala_id == s.id)) or 0
    nome, codigo, sid = s.nome, s.codigo, s.id
    if ids_alunos:  # apaga explicitamente (não depende do ON DELETE CASCADE do banco)
        db.execute(delete(RascunhoCodigo).where(RascunhoCodigo.aluno_id.in_(ids_alunos)))
        db.execute(delete(Infracao).where(Infracao.aluno_id.in_(ids_alunos)))
        db.execute(delete(Submissao).where(Submissao.sala_id == s.id))
        db.execute(delete(Aluno).where(Aluno.sala_id == s.id))
    db.delete(s)
    db.commit()
    extra = f" com {len(ids_alunos)} aluno(s) e {n_envios} envio(s)" if ids_alunos else ""
    registrar(
        db,
        prof,
        "sala.excluir",
        f'Excluiu a sala "{nome}" ({codigo}){extra}',
        alvo_tipo="sala",
        alvo_id=sid,
        detalhes={"alunos": len(ids_alunos), "envios": n_envios} if ids_alunos else None,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ================================================================== acompanhamento
@router.get("/salas/{sala_id}/alunos", response_model=list[AlunoPainelOut])
def listar_alunos(sala_id: int, prof: ProfessorAtual, db: DB) -> list[AlunoPainelOut]:
    s = _sala_do_prof(db, prof, sala_id)
    alunos = db.scalars(
        select(Aluno).where(Aluno.sala_id == s.id).order_by(Aluno.nome_completo).options(selectinload(Aluno.membros))
    ).all()
    infr = dict(
        db.execute(
            select(Infracao.aluno_id, func.count()).join(Aluno).where(Aluno.sala_id == s.id).group_by(Infracao.aluno_id)
        ).all()
    )
    tent = dict(
        db.execute(
            select(Submissao.aluno_id, func.count()).where(Submissao.sala_id == s.id).group_by(Submissao.aluno_id)
        ).all()
    )
    filtro_vale = [Submissao.questao_id != s.id_aquecimento] if s.id_aquecimento is not None else []
    # Melhor aproveitamento por (aluno, questão): acerto parcial conta como acertada, com o percentual.
    melhor = melhor_por_questao(
        ((aid, qid), v)
        for aid, qid, v in db.execute(
            select(Submissao.aluno_id, Submissao.questao_id, Submissao.aproveitamento).where(
                Submissao.sala_id == s.id, Submissao.aproveitamento > 0, *filtro_vale
            )
        ).all()
    )
    resolv: dict[int, int] = {}
    pontos: dict[int, float] = {}
    for (aid, _), v in melhor.items():
        resolv[aid] = resolv.get(aid, 0) + 1
        pontos[aid] = pontos.get(aid, 0.0) + percentual(v) / 100
    agora = agora_utc()
    return [
        AlunoPainelOut(
            id=a.id,
            nome_completo=a.nome_completo,
            ra=a.ra,
            curso=a.curso,
            periodo=a.periodo,
            faixa=a.faixa,
            faixa_preta=a.faixa_preta,
            pausado=a.pausado,
            bloqueado=a.bloqueado,
            motivo_bloqueio=a.motivo_bloqueio if a.bloqueado else None,
            encerrado_pela_equipe=a.encerrado_pela_equipe,
            motivo_encerramento=a.motivo_encerramento,
            zerado=a.zerado,
            nota_professor=a.nota_professor,
            nota_professor_obs=a.nota_professor_obs,
            nota_professor_por=a.nota_professor_por,
            nota_professor_em=_ts(a.nota_professor_em),
            reentrada_liberada=bool(
                a.reentrada_liberada and a.reentrada_expira_em and como_utc(a.reentrada_expira_em) > agora
            ),
            total_infracoes=infr.get(a.id, 0),
            resolvidas=resolv.get(a.id, 0),
            nota=calcular_nota(pontos.get(a.id, 0.0), s.total_que_vale),
            tentativas=tent.get(a.id, 0),
            ultimo_acesso_em=_ts(a.ultimo_acesso_em),
            finalizado_em=_ts(a.finalizado_em),
            online=bool(a.ultimo_acesso_em and agora - como_utc(a.ultimo_acesso_em) < timedelta(seconds=20)),
            criado_em=como_utc(a.criado_em),
            membros=[_membro_out(m) for m in a.membros],
        )
        for a in alunos
    ]


def _membro_out(m) -> MembroOut:
    return MembroOut(nome_completo=m.nome_completo, ra=m.ra, curso=m.curso, periodo=m.periodo)


def _acao_aluno(
    sala_id: int, aluno_id: int, prof: Professor, db: DB, acao: str, verbo: str, complemento: str = "", **campos
) -> dict:
    s = _sala_do_prof(db, prof, sala_id)
    _exigir_sala_nao_encerrada(s)
    a = _aluno_da_sala(db, s, aluno_id)
    for k, v in campos.items():
        setattr(a, k, v)
    db.commit()
    registrar(
        db,
        prof,
        acao,
        f"{verbo} o aluno {a.nome_completo} (RA {a.ra}){complemento}",
        sala_id=s.id,
        alvo_tipo="aluno",
        alvo_id=a.id,
    )
    return {
        "pausado": a.pausado,
        "bloqueado": a.bloqueado,
        "motivo_bloqueio": a.motivo_bloqueio,
        "reentrada_liberada": a.reentrada_liberada,
    }


@router.post("/salas/{sala_id}/alunos/{aluno_id}/liberar")
def liberar_aluno(sala_id: int, aluno_id: int, prof: ProfessorAtual, db: DB) -> dict:
    """Despausa (após infração)."""
    return _acao_aluno(sala_id, aluno_id, prof, db, "aluno.liberar", "Liberou", pausado=False)


@router.post("/salas/{sala_id}/alunos/{aluno_id}/bloquear")
def bloquear_aluno(sala_id: int, aluno_id: int, dados: BloquearAlunoIn, prof: ProfessorAtual, db: DB) -> dict:
    """Bloqueio manual: a justificativa é obrigatória e aparece para o aluno. `zerar`: falta grave."""
    motivo = f"Bloqueado por {prof.nome}: {dados.motivo}"
    extras = _campos_zerar(prof, dados.motivo) if dados.zerar else {}
    return _acao_aluno(
        sala_id,
        aluno_id,
        prof,
        db,
        "aluno.bloquear",
        "Bloqueou",
        f". Justificativa: {dados.motivo}" + (" — NOTA ZERADA" if dados.zerar else ""),
        bloqueado=True,
        motivo_bloqueio=motivo,
        **extras,
    )


def _campos_zerar(prof: Professor, motivo: str) -> dict:
    """Falta grave: a nota do professor vira 0, com a justificativa como observação."""
    return {
        "zerado": True,
        "nota_professor": 0.0,
        "nota_professor_obs": f"Zerado: {motivo}"[:1000],
        "nota_professor_por": prof.nome,
        "nota_professor_em": agora_utc(),
    }


@router.post("/salas/{sala_id}/alunos/{aluno_id}/desbloquear")
def desbloquear_aluno(sala_id: int, aluno_id: int, prof: ProfessorAtual, db: DB) -> dict:
    return _acao_aluno(
        sala_id,
        aluno_id,
        prof,
        db,
        "aluno.desbloquear",
        "Desbloqueou",
        bloqueado=False,
        pausado=False,
        motivo_bloqueio=None,
    )


@router.post("/salas/{sala_id}/alunos/{aluno_id}/encerrar")
def encerrar_prova_do_aluno(
    sala_id: int, aluno_id: int, dados: EncerrarAlunoIn, prof: ProfessorAtual, db: DB, judge: Judge
) -> dict:
    """Termina a prova de UM aluno agora (ex.: bloqueado por infrações e o professor decidiu fechar).

    O último código salvo de cada questão não resolvida é enviado na hora, como no fim do tempo.
    O aluno sai do bloqueio e vê a tela de resultado. Não dá para desfazer (reabrir só a sala toda)."""
    s = _sala_do_prof(db, prof, sala_id)
    _exigir_sala_nao_encerrada(s)
    a = _aluno_da_sala(db, s, aluno_id)
    if a.finalizado_em is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "A prova deste aluno já terminou")
    try:
        enviados = enviar_do_aluno(db, judge, s, a)
    except SandboxError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Juiz indisponível: tente de novo") from exc
    a.finalizado_em = agora_utc()
    a.encerrado_pela_equipe = True
    a.motivo_encerramento = f"Encerrada por {prof.nome}: {dados.motivo}"[:500]
    a.bloqueado = False
    a.motivo_bloqueio = None
    a.pausado = False
    if dados.zerar:
        for campo, valor in _campos_zerar(prof, dados.motivo).items():
            setattr(a, campo, valor)
    db.commit()
    registrar(
        db,
        prof,
        "aluno.encerrar",
        f"Encerrou a prova de {a.nome_completo} (RA {a.ra}); {enviados} código(s) enviado(s) automaticamente."
        f" Justificativa: {dados.motivo}" + (" — NOTA ZERADA" if dados.zerar else ""),
        sala_id=s.id,
        alvo_tipo="aluno",
        alvo_id=a.id,
    )
    return {"enviados": enviados, "aluno": a.nome_completo}


@router.put("/salas/{sala_id}/alunos/{aluno_id}/nota")
def avaliar_aluno(sala_id: int, aluno_id: int, dados: NotaProfessorIn, prof: ProfessorAtual, db: DB) -> dict:
    """Nota da equipe depois de revisar os envios (professor ou monitor). Vale também depois do fim:
    a revisão normalmente acontece depois da maratona. Dar uma nota diferente de 0 desfaz o "zerado"."""
    s = _sala_do_prof(db, prof, sala_id)
    a = _aluno_da_sala(db, s, aluno_id)
    antes = a.nota_professor
    a.nota_professor = dados.nota
    a.nota_professor_obs = dados.observacao.strip() or None
    a.nota_professor_por = prof.nome if dados.nota is not None else None
    a.nota_professor_em = agora_utc() if dados.nota is not None else None
    if dados.nota is None or dados.nota > 0:
        a.zerado = False
    db.commit()

    def fmt(v: float | None) -> str:
        return "sem nota" if v is None else f"{v:g}".replace(".", ",")

    registrar(
        db,
        prof,
        "aluno.avaliar",
        f"Nota de {a.nome_completo} (RA {a.ra}): {fmt(antes)} → {fmt(dados.nota)}",
        sala_id=s.id,
        alvo_tipo="aluno",
        alvo_id=a.id,
        detalhes={"de": antes, "para": dados.nota, "observacao": a.nota_professor_obs},
    )
    return {
        "nota_professor": a.nota_professor,
        "nota_professor_obs": a.nota_professor_obs,
        "nota_professor_por": a.nota_professor_por,
        "nota_professor_em": _ts(a.nota_professor_em),
        "zerado": a.zerado,
    }


@router.post("/salas/{sala_id}/alunos/{aluno_id}/reentrada")
def liberar_reentrada(sala_id: int, aluno_id: int, prof: ProfessorAtual, db: DB) -> dict:
    """Gera um código de reentrada de USO ÚNICO (15 min) para o aluno que trocou de computador.

    O professor entrega o código pessoalmente: quem souber só o RA do colega não entra.
    Ao ser usado, o token antigo (do outro computador) deixa de valer.
    """
    s = _sala_do_prof(db, prof, sala_id)
    _exigir_sala_nao_encerrada(s)
    a = _aluno_da_sala(db, s, aluno_id)
    codigo = gerar_codigo_sala()
    a.reentrada_liberada = True
    a.reentrada_codigo_hash = hash_token(codigo)
    a.reentrada_expira_em = agora_utc() + timedelta(minutes=15)
    db.commit()
    registrar(
        db,
        prof,
        "aluno.reentrada",
        f"Gerou código de reentrada para {a.nome_completo} (RA {a.ra})",
        sala_id=s.id,
        alvo_tipo="aluno",
        alvo_id=a.id,
    )
    return {
        "codigo_reentrada": codigo,
        "expira_em": como_utc(a.reentrada_expira_em).isoformat(),
        "aluno": a.nome_completo,
    }


@router.get("/salas/{sala_id}/infracoes", response_model=list[InfracaoOut])
def listar_infracoes(sala_id: int, prof: ProfessorAtual, db: DB) -> list[InfracaoOut]:
    s = _sala_do_prof(db, prof, sala_id)
    linhas = db.execute(
        select(Infracao, Aluno).join(Aluno).where(Aluno.sala_id == s.id).order_by(Infracao.criado_em.desc()).limit(1000)
    ).all()
    return [
        InfracaoOut(
            id=i.id,
            aluno_id=a.id,
            aluno_nome=a.nome_completo,
            aluno_ra=a.ra,
            tipo=i.tipo,
            detalhes=i.detalhes,
            criado_em=como_utc(i.criado_em),
        )
        for i, a in linhas
    ]


@router.get("/salas/{sala_id}/submissoes", response_model=list[SubmissaoProfOut])
def listar_submissoes(
    sala_id: int, prof: ProfessorAtual, db: DB, aluno_id: int | None = None
) -> list[SubmissaoProfOut]:
    s = _sala_do_prof(db, prof, sala_id)
    numeros = {sq.questao_id: (sq.numero, sq.questao.titulo) for sq in s.questoes}
    q = select(Submissao, Aluno).join(Aluno).where(Submissao.sala_id == s.id)
    if aluno_id is not None:
        q = q.where(Submissao.aluno_id == aluno_id)
    linhas = db.execute(q.order_by(Submissao.id.desc()).limit(2000).options(selectinload(Submissao.questao))).all()
    saida = []
    for sub, a in linhas:
        numero, titulo = numeros.get(sub.questao_id, (0, sub.questao.titulo))
        saida.append(_submissao_out(sub, a, numero, titulo))
    return saida


def _submissao_out(sub: Submissao, a: Aluno, numero: int, titulo: str) -> SubmissaoProfOut:
    return SubmissaoProfOut(
        id=sub.id,
        aluno_id=a.id,
        aluno_nome=a.nome_completo,
        questao_numero=numero,
        questao_titulo=titulo,
        tentativa=sub.tentativa,
        status=sub.status,
        casos_aprovados=sub.casos_aprovados,
        casos_total=sub.casos_total,
        percentual=percentual(sub.aproveitamento or 0),
        tempo_execucao_ms=sub.tempo_execucao_ms,
        segundos_desde_inicio=sub.segundos_desde_inicio,
        criado_em=como_utc(sub.criado_em),
        codigo=sub.codigo,
        stderr=sub.stderr,
        origem=sub.origem,
    )


@router.post("/salas/{sala_id}/importar", response_model=RelatorioSincronizacaoOut)
def importar_pendrive(
    sala_id: int, pacote: dict, prof: ProfessorAtual, db: DB, judge: Judge
) -> RelatorioSincronizacaoOut:
    """Importa o arquivo gerado no computador do aluno que ficou sem internet (pendrive).

    O arquivo é assinado com a chave do aluno e encadeado por hash: adulterado = rejeitado.
    Pode importar o mesmo arquivo mais de uma vez: nada é duplicado."""
    s = _sala_do_prof(db, prof, sala_id)
    aluno_id = pacote.get("aluno_id")
    # bool é subclasse de int em Python; e ids fora do INTEGER do Postgres davam HTTP 500.
    if not isinstance(aluno_id, int) or isinstance(aluno_id, bool) or not 1 <= aluno_id < 2**31:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Arquivo inválido")
    aluno = db.scalar(select(Aluno).where(Aluno.id == aluno_id, Aluno.sala_id == s.id))
    if aluno is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "O aluno deste arquivo não pertence a esta sala")
    try:
        rel = processar_pacote(db, judge, aluno, pacote, OrigemEnvio.PENDRIVE)
    except PacoteInvalido as exc:
        registrar(
            db,
            prof,
            "pendrive.rejeitado",
            f"Arquivo do pendrive de {aluno.nome_completo} rejeitado: {exc}",
            sala_id=s.id,
            alvo_tipo="aluno",
            alvo_id=aluno.id,
        )
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    registrar(
        db,
        prof,
        "pendrive.importar",
        f"Importou o arquivo do pendrive de {aluno.nome_completo} (RA {aluno.ra})",
        sala_id=s.id,
        alvo_tipo="aluno",
        alvo_id=aluno.id,
        detalhes=relatorio_out(rel).model_dump(mode="json"),
    )
    return relatorio_out(rel)


@router.get("/salas/{sala_id}/placar", response_model=list[PlacarLinhaOut])
def placar(sala_id: int, prof: ProfessorAtual, db: DB) -> list[PlacarLinhaOut]:
    return montar_placar(db, _sala_do_prof(db, prof, sala_id))


# ================================================================== relatórios
def _arquivo(conteudo: bytes, nome: str, tipo: str) -> Response:
    return Response(
        content=conteudo,
        media_type=tipo,
        headers={"Content-Disposition": f'attachment; filename="{nome}"'},
    )


@router.get("/salas/{sala_id}/relatorio.csv")
def relatorio_csv(sala_id: int, prof: ProfessorAtual, db: DB) -> Response:
    s = _sala_do_prof(db, prof, sala_id)
    registrar(
        db,
        prof,
        "relatorio.baixar",
        "Baixou relatório de envios (CSV)",
        sala_id=s.id,
        detalhes={"arquivo": "relatorio.csv"},
    )
    return _arquivo(gerar_csv_submissoes(db, s), f"relatorio-{s.codigo}.csv", "text/csv; charset=utf-8")


@router.get("/salas/{sala_id}/notas.csv")
def notas_csv(sala_id: int, prof: ProfessorAtual, db: DB) -> Response:
    s = _sala_do_prof(db, prof, sala_id)
    registrar(db, prof, "relatorio.baixar", "Baixou notas (CSV)", sala_id=s.id, detalhes={"arquivo": "notas.csv"})
    return _arquivo(gerar_csv_notas(db, s), f"notas-{s.codigo}.csv", "text/csv; charset=utf-8")


@router.get("/relatorios/colunas")
def colunas_exportacao(prof: ProfessorAtual) -> list[dict]:
    """Colunas que podem ser escolhidas na exportação personalizada (na ordem do arquivo)."""
    return [{"chave": k, "rotulo": v} for k, v in COLUNAS_EXPORTACAO.items()]


@router.get("/salas/{sala_id}/exportar.csv")
def exportar_csv(
    sala_id: int, prof: ProfessorAtual, db: DB, colunas: str = "", ordem: str = "classificacao"
) -> Response:
    """Uma linha por aluno, só com as colunas escolhidas (ex.: ?colunas=nome,ra,nota_professor&ordem=nome)."""
    s = _sala_do_prof(db, prof, sala_id)
    escolhidas = [c for c in colunas.split(",") if c in COLUNAS_EXPORTACAO]
    if colunas and not escolhidas:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Escolha ao menos uma coluna válida")
    if ordem not in ("classificacao", "nome"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Ordem inválida (classificacao ou nome)")
    registrar(
        db,
        prof,
        "relatorio.baixar",
        "Exportou planilha personalizada (CSV)",
        sala_id=s.id,
        detalhes={"arquivo": "exportar.csv", "colunas": escolhidas or list(COLUNAS_EXPORTACAO), "ordem": ordem},
    )
    return _arquivo(gerar_csv_exportacao(db, s, escolhidas, ordem), f"alunos-{s.codigo}.csv", "text/csv; charset=utf-8")


@router.get("/salas/{sala_id}/infracoes.csv")
def infracoes_csv(sala_id: int, prof: ProfessorAtual, db: DB) -> Response:
    s = _sala_do_prof(db, prof, sala_id)
    registrar(
        db, prof, "relatorio.baixar", "Baixou infrações (CSV)", sala_id=s.id, detalhes={"arquivo": "infracoes.csv"}
    )
    return _arquivo(gerar_csv_infracoes(db, s), f"infracoes-{s.codigo}.csv", "text/csv; charset=utf-8")


@router.get("/salas/{sala_id}/relatorio.pdf")
def relatorio_pdf(sala_id: int, prof: ProfessorAtual, db: DB) -> Response:
    s = _sala_do_prof(db, prof, sala_id)
    registrar(
        db, prof, "relatorio.baixar", "Baixou relatório (PDF)", sala_id=s.id, detalhes={"arquivo": "relatorio.pdf"}
    )
    return _arquivo(gerar_pdf(db, s), f"relatorio-{s.codigo}.pdf", "application/pdf")
