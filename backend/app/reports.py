"""Placar (estilo ICPC) e relatórios CSV/PDF de uma sala."""

import csv
import io
from collections import defaultdict
from datetime import UTC

from fpdf import FPDF
from fpdf.enums import XPos, YPos
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.nota import calcular_nota, percentual
from app.models import Aluno, Infracao, Sala, StatusSubmissao, Submissao
from app.models.base import como_utc
from app.models.enums import OrigemEnvio, TipoInfracao, rotulo_faixa
from app.schemas.professor import MembroOut, PlacarLinhaOut, PlacarQuestaoOut

PENALIDADE_ERRO_S = 20 * 60  # ICPC: 20 min por envio errado antes do Accepted
STATUS_PT = {
    StatusSubmissao.PENDENTE: "Pendente",
    StatusSubmissao.ACCEPTED: "Accepted",
    StatusSubmissao.WRONG_ANSWER: "Wrong Answer",
    StatusSubmissao.PRESENTATION_ERROR: "Presentation Error",
    StatusSubmissao.COMPILATION_ERROR: "Compilation Error",
    StatusSubmissao.RUNTIME_ERROR: "Runtime Error",
    StatusSubmissao.TIME_LIMIT_EXCEEDED: "Time Limit Exceeded",
    StatusSubmissao.MEMORY_LIMIT_EXCEEDED: "Memory Limit Exceeded",
    StatusSubmissao.OUTPUT_LIMIT_EXCEEDED: "Output Limit Exceeded",
}


def duracao_legivel(minutos: int) -> str:
    """120 -> "120 min"; 10080 -> "7 dias"; 1500 -> "1 dia e 1 h"."""
    if minutos < 24 * 60:
        return f"{minutos} min"
    dias, resto = divmod(minutos, 24 * 60)
    texto = f"{dias} dia" + ("s" if dias > 1 else "")
    horas = resto // 60
    return texto + (f" e {horas} h" if horas else "")


def hms(segundos: int | None) -> str:
    if segundos is None:
        return ""
    s = max(0, int(segundos))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _dados(db: Session, sala: Sala) -> tuple[list[Aluno], list[Submissao]]:
    alunos = list(
        db.scalars(
            select(Aluno)
            .where(Aluno.sala_id == sala.id)
            .order_by(Aluno.nome_completo)
            .options(selectinload(Aluno.membros))
        )
    )
    subs = list(
        db.scalars(
            select(Submissao)
            .where(Submissao.sala_id == sala.id)
            .order_by(Submissao.aluno_id, Submissao.questao_id, Submissao.tentativa)
        )
    )
    return alunos, subs


def montar_placar(db: Session, sala: Sala) -> list[PlacarLinhaOut]:
    alunos, subs = _dados(db, sala)
    por_aluno_questao: dict[tuple[int, int], list[Submissao]] = defaultdict(list)
    for s in subs:
        if s.status is not StatusSubmissao.PENDENTE:
            por_aluno_questao[(s.aluno_id, s.questao_id)].append(s)

    linhas = []
    for a in alunos:
        resolvidas, pontos, penalidade, colunas = 0, 0.0, 0, []
        aquecimento = sala.id_aquecimento
        for sq in sala.questoes:
            envios = por_aluno_questao.get((a.id, sq.questao_id), [])
            # Vale o MELHOR envio (acerto parcial conta, com o percentual); no empate, o mais antigo.
            melhor = max(envios, key=lambda s: (s.aproveitamento or 0.0, -s.tentativa), default=None)
            if melhor is not None and not (melhor.aproveitamento or 0) > 0:
                melhor = None
            pct = percentual(melhor.aproveitamento) if melhor else 0
            if melhor:
                # Erro de compilação não penaliza (regra ICPC).
                erros = sum(
                    1
                    for s in envios
                    if s.tentativa < melhor.tentativa and s.status is not StatusSubmissao.COMPILATION_ERROR
                )
                if sq.questao_id != aquecimento:  # a de aquecimento não conta nem penaliza
                    resolvidas += 1
                    pontos += pct / 100
                    if not sala.classe:  # classe (aula) não tem penalidade
                        penalidade += melhor.segundos_desde_inicio + erros * PENALIDADE_ERRO_S
            colunas.append(
                PlacarQuestaoOut(
                    numero=sq.numero,
                    aquecimento=sq.questao_id == aquecimento,
                    aceita=pct >= 100,
                    percentual=pct,
                    tentativas=len(envios),
                    segundos=melhor.segundos_desde_inicio if melhor else None,
                )
            )
        linhas.append((resolvidas, penalidade, a, colunas, pontos))

    # Classificação: mais pontos (soma dos percentuais), depois menos penalidade.
    linhas.sort(key=lambda t: (-round(t[4], 6), t[1], t[2].nome_completo))
    return [
        PlacarLinhaOut(
            posicao=i + 1,
            aluno_id=a.id,
            nome_completo=a.nome_completo,
            ra=a.ra,
            faixa=a.faixa,
            faixa_preta=a.faixa_preta,
            resolvidas=r,
            nota=calcular_nota(pts, sala.total_que_vale),
            pontos=round(pts, 2),
            nota_professor=a.nota_professor,
            zerado=a.zerado,
            penalidade_s=p,
            questoes=cols,
            membros=[
                MembroOut(nome_completo=m.nome_completo, ra=m.ra, curso=m.curso, periodo=m.periodo) for m in a.membros
            ],
        )
        for i, (r, p, a, cols, pts) in enumerate(linhas)
    ]


# ------------------------------------------------------------------ CSV
def _celula_segura(valor: object) -> str:
    """Evita CSV/Formula Injection: o Excel executa células que começam com = + - @."""
    texto = "" if valor is None else str(valor)
    if texto and texto[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + texto
    return texto


def _csv(cabecalho: list[str], linhas: list[list[object]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_ALL)  # ";" abre direto no Excel pt-BR
    w.writerow(cabecalho)
    for linha in linhas:
        w.writerow([_celula_segura(v) for v in linha])
    return ("﻿" + buf.getvalue()).encode("utf-8")  # BOM: Excel reconhece UTF-8 (acentos)


csv_seguro = _csv  # usado por outras partes (ex.: exportação da auditoria)


INFRACAO_PT = {
    TipoInfracao.ABA_OCULTA: "Trocou de aba / minimizou",
    TipoInfracao.SAIU_TELA_CHEIA: "Saiu da tela cheia",
    TipoInfracao.PERDEU_FOCO: "Mudou para outra janela",
    TipoInfracao.COLAR_EXTERNO: "Colou conteúdo externo",
    TipoInfracao.ATALHO_BLOQUEADO: "Atalho bloqueado (DevTools etc.)",
    TipoInfracao.CAPTURA_TELA: "Captura de tela",
}

ORIGEM_PT = {
    OrigemEnvio.ONLINE: "Online",
    OrigemEnvio.OFFLINE: "Sem internet (sincronizado)",
    OrigemEnvio.PENDRIVE: "Sem internet (pendrive)",
    OrigemEnvio.AUTOMATICO: "Automático (fim do tempo)",
}


def gerar_csv_submissoes(db: Session, sala: Sala) -> bytes:
    alunos, subs = _dados(db, sala)
    por_id = {a.id: a for a in alunos}
    numeros = {sq.questao_id: (sq.numero, sq.questao.titulo) for sq in sala.questoes}
    linhas = []
    for s in subs:
        a = por_id[s.aluno_id]
        numero, titulo = numeros.get(s.questao_id, (0, s.questao.titulo))
        linhas.append(
            [
                a.nome_completo,
                a.ra,
                a.curso,
                a.periodo,
                rotulo_faixa(a.faixa, a.faixa_preta),
                numero,
                titulo,
                s.tentativa,
                ORIGEM_PT[s.origem],
                STATUS_PT[s.status],
                s.casos_aprovados,
                s.casos_total,
                f"{percentual(s.aproveitamento or 0)}%",
                hms(s.segundos_desde_inicio),
                s.tempo_execucao_ms,
                como_utc(s.criado_em).isoformat(),
                s.codigo,
            ]
        )
    return _csv(
        [
            "Nome",
            "RA",
            "Curso",
            "Período",
            "Faixa",
            "Questão",
            "Título",
            "Tentativa",
            "Origem",
            "Status",
            "Casos aprovados",
            "Casos total",
            "Aproveitamento",
            "Tempo gasto",
            "Tempo de execução (ms)",
            "Enviado em (UTC)",
            "Código",
        ],
        linhas,
    )


def _num(v: float | None) -> str:
    """Número com vírgula decimal (Excel pt-BR); vazio quando não há valor."""
    return "" if v is None else f"{v:.1f}".replace(".", ",")


def situacao_aluno(a: Aluno, sala: Sala) -> str:
    """Situação final/atual do aluno, em português (painel, CSV e PDF)."""
    from app.models.enums import SituacaoSala

    if a.encerrado_pela_equipe:
        return "Encerrada pela equipe"
    if a.finalizado_em:
        return "Finalizou"
    if sala.situacao() is SituacaoSala.ENCERRADA:
        return "Bloqueado até o fim" if a.bloqueado else "Encerrada no fim do tempo"
    if a.bloqueado:
        return "Bloqueado"
    if a.pausado:
        return "Pausado"
    return "Fazendo a prova"


# Colunas que o professor pode escolher na exportação (na ordem em que saem no arquivo).
COLUNAS_EXPORTACAO: dict[str, str] = {
    "posicao": "Posição",
    "nome": "Nome",
    "ra": "RA",
    "equipe": "Equipe",
    "curso": "Curso",
    "periodo": "Período",
    "faixa": "Faixa",
    "resolvidas": "Resolvidas",
    "total": "Total de questões",
    "nota_automatica": "Nota automática",
    "nota_professor": "Nota do professor",
    "observacao": "Observação do professor",
    "avaliado_por": "Avaliado por",
    "zerado": "Zerado",
    "situacao": "Situação",
    "motivo": "Motivo (bloqueio/encerramento)",
    "penalidade": "Penalidade",
    "infracoes": "Infrações",
    "envios": "Envios",
}


def _pessoas(a: Aluno) -> list[tuple[str, str, str, int]]:
    """(nome, RA, curso, período) de cada pessoa do participante: na equipe, cada membro
    (todos recebem a nota da equipe); no individual, o próprio aluno."""
    if a.membros:
        return [(m.nome_completo, m.ra, m.curso, m.periodo) for m in a.membros]
    return [(a.nome_completo, a.ra, a.curso, a.periodo)]


def gerar_csv_exportacao(db: Session, sala: Sala, colunas: list[str], ordem: str = "classificacao") -> bytes:
    """CSV com as colunas escolhidas: uma linha por aluno (na equipe, uma por membro, com a nota
    da equipe, para lançar a nota de cada RA). ordem: "classificacao" ou "nome"."""
    escolhidas = [c for c in COLUNAS_EXPORTACAO if c in colunas] or list(COLUNAS_EXPORTACAO)
    alunos = {
        a.id: a for a in db.scalars(select(Aluno).where(Aluno.sala_id == sala.id).options(selectinload(Aluno.membros)))
    }
    n_infracoes: dict[int, int] = defaultdict(int)
    for (aid,) in db.execute(select(Infracao.aluno_id).join(Aluno).where(Aluno.sala_id == sala.id)):
        n_infracoes[aid] += 1
    n_envios: dict[int, int] = defaultdict(int)
    for (aid,) in db.execute(select(Submissao.aluno_id).where(Submissao.sala_id == sala.id)):
        n_envios[aid] += 1
    placar = montar_placar(db, sala)
    linhas = []
    for linha in placar:
        a = alunos[linha.aluno_id]
        for nome, ra, curso, periodo in _pessoas(a):
            linhas.append((nome, _valores_exportacao(sala, linha, a, nome, ra, curso, periodo, n_infracoes, n_envios)))
    if ordem == "nome":
        linhas.sort(key=lambda t: t[0].lower())
    return _csv([COLUNAS_EXPORTACAO[c] for c in escolhidas], [[v[c] for c in escolhidas] for _, v in linhas])


def _valores_exportacao(sala, linha, a, nome, ra, curso, periodo, n_infracoes, n_envios) -> dict:
    return {
        "posicao": linha.posicao if not sala.classe else "",
        "nome": nome,
        "ra": ra,
        "equipe": a.nome_completo if a.membros else "",
        "curso": curso,
        "periodo": periodo,
        "faixa": rotulo_faixa(a.faixa, a.faixa_preta),
        "resolvidas": linha.resolvidas,
        "total": sala.total_que_vale,
        "nota_automatica": _num(linha.nota),
        "nota_professor": _num(a.nota_professor),
        "observacao": a.nota_professor_obs or "",
        "avaliado_por": a.nota_professor_por or "",
        "zerado": "Sim" if a.zerado else "Não",
        "situacao": situacao_aluno(a, sala),
        "motivo": a.motivo_encerramento or a.motivo_bloqueio or "",
        "penalidade": hms(linha.penalidade_s),
        "infracoes": n_infracoes[a.id],
        "envios": n_envios[a.id],
    }


def gerar_csv_notas(db: Session, sala: Sala) -> bytes:
    """Uma linha por aluno, na ordem da classificação, com a nota final (0 a 10, passos de 0,5)."""
    alunos = {
        a.id: a for a in db.scalars(select(Aluno).where(Aluno.sala_id == sala.id).options(selectinload(Aluno.membros)))
    }
    linhas = []
    for linha in montar_placar(db, sala):
        a = alunos[linha.aluno_id]
        for nome, ra, curso, periodo in _pessoas(a):
            linhas.append(
                [
                    linha.posicao if not sala.classe else "",
                    nome,
                    ra,
                    *([a.nome_completo] if sala.em_equipe else []),
                    curso,
                    periodo,
                    rotulo_faixa(a.faixa, a.faixa_preta),
                    linha.resolvidas,
                    sala.total_que_vale,
                    f"{linha.nota:.1f}".replace(".", ","),  # vírgula decimal: Excel pt-BR
                    _num(a.nota_professor),
                    a.nota_professor_obs or "",
                    hms(linha.penalidade_s),
                    situacao_aluno(a, sala),
                ]
            )
    return _csv(
        [
            "Posição",
            "Nome",
            "RA",
            *(["Equipe"] if sala.em_equipe else []),
            "Curso",
            "Período",
            "Faixa",
            "Resolvidas",
            "Total",
            "Nota automática",
            "Nota do professor",
            "Observação do professor",
            "Penalidade",
            "Situação",
        ],
        linhas,
    )


def gerar_csv_infracoes(db: Session, sala: Sala) -> bytes:
    linhas = db.execute(
        select(Infracao, Aluno).join(Aluno).where(Aluno.sala_id == sala.id).order_by(Infracao.criado_em)
    ).all()
    return _csv(
        ["Nome", "RA", "Tipo", "Detalhes", "Quando (UTC)"],
        [
            [a.nome_completo, a.ra, INFRACAO_PT[i.tipo], i.detalhes, como_utc(i.criado_em).isoformat()]
            for i, a in linhas
        ],
    )


# ------------------------------------------------------------------ PDF
def _latin1(texto: str) -> str:
    """As fontes padrão do PDF são Latin-1: acentos do português funcionam; o resto vira '?'."""
    return texto.replace("\t", "    ").encode("latin-1", "replace").decode("latin-1")


class _Relatorio(FPDF):
    titulo = ""

    def header(self) -> None:
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(110)
        self.cell(0, 6, _latin1(self.titulo), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(0)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(110)
        self.cell(0, 6, f"Página {self.page_no()}/{{nb}}", align="C")


def gerar_pdf(db: Session, sala: Sala) -> bytes:
    alunos, subs = _dados(db, sala)
    placar = montar_placar(db, sala)
    numeros = {sq.questao_id: (sq.numero, sq.questao.titulo) for sq in sala.questoes}
    infr = (
        db.execute(select(Infracao).join(Aluno).where(Aluno.sala_id == sala.id).order_by(Infracao.criado_em))
        .scalars()
        .all()
    )
    infr_por_aluno: dict[int, list[Infracao]] = defaultdict(list)
    for i in infr:
        infr_por_aluno[i.aluno_id].append(i)
    subs_por_aluno: dict[int, list[Submissao]] = defaultdict(list)
    for s in subs:
        subs_por_aluno[s.aluno_id].append(s)

    pdf = _Relatorio(orientation="P", unit="mm", format="A4")
    pdf.titulo = f"Maratona Python - {sala.nome} ({sala.codigo})"
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _latin1(sala.nome), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 10)
    inicio = como_utc(sala.inicio_em).astimezone(UTC).strftime("%d/%m/%Y %H:%M UTC")
    pdf.cell(
        0,
        6,
        _latin1(
            f"Código {sala.codigo}  |  Início {inicio}  |  Duração {duracao_legivel(sala.duracao_minutos)}  |  "
            f"{len(alunos)} participantes  |  {len(subs)} envios"
        ),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.ln(4)

    # Placar
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Resultado" if sala.classe else "Classificação", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "B", 8)
    larguras = [9, 56, 18, 14, 14, 16, 18, 45]
    cabecalho = ["#", "Nome", "RA", "Resolv.", "Nota", "N. prof.", "Penalid.", "Questões"]
    for w, t in zip(larguras, cabecalho, strict=False):
        pdf.cell(w, 6, t, border=1)
    pdf.ln()
    pdf.set_font("Helvetica", "", 8)
    for linha in placar:
        qs = " ".join(f"{q.numero}{'+' if q.aceita else ('-' if q.tentativas else '.')}" for q in linha.questoes)
        for w, t in zip(
            larguras,
            [
                "" if sala.classe else str(linha.posicao),
                linha.nome_completo[:34],
                linha.ra,
                str(linha.resolvidas),
                f"{linha.nota:.1f}".replace(".", ","),
                (_num(linha.nota_professor) or "-") + (" Z" if linha.zerado else ""),
                "-" if sala.classe else hms(linha.penalidade_s),
                qs,
            ],
            strict=False,
        ):
            pdf.cell(w, 5, _latin1(t), border=1)
        pdf.ln()

    # Histórico por aluno
    for a in alunos:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 7, _latin1(a.nome_completo), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(
            0,
            5,
            _latin1(
                f"RA {a.ra}  |  {a.curso}  |  {a.periodo}º período  |  Faixa {rotulo_faixa(a.faixa, a.faixa_preta)}"
                + (
                    f"  |  Finalizou em {hms((como_utc(a.finalizado_em) - como_utc(sala.inicio_em)).total_seconds())}"
                    if a.finalizado_em
                    else ""
                )
            ),
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        if a.membros:
            pdf.multi_cell(
                0,
                5,
                _latin1("Membros: " + "; ".join(f"{m.nome_completo} (RA {m.ra}, {m.curso})" for m in a.membros)),
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )
        pdf.cell(0, 5, _latin1(f"Situação: {situacao_aluno(a, sala)}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        motivo = a.motivo_encerramento or (a.motivo_bloqueio if a.bloqueado else None)
        if motivo:
            pdf.multi_cell(0, 5, _latin1(f"Motivo: {motivo}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        if a.nota_professor is not None:
            pdf.set_font("Helvetica", "B", 9)
            texto = f"Nota do professor: {_num(a.nota_professor)}" + (" (ZERADO)" if a.zerado else "")
            if a.nota_professor_por:
                texto += f"  |  por {a.nota_professor_por}"
            pdf.cell(0, 5, _latin1(texto), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.set_font("Helvetica", "", 9)
            if a.nota_professor_obs:
                pdf.multi_cell(
                    0, 5, _latin1(f"Observação: {a.nota_professor_obs}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT
                )
        if infr_por_aluno.get(a.id):
            resumo = ", ".join(
                f"{INFRACAO_PT[i.tipo]} ({como_utc(i.criado_em).strftime('%H:%M:%S')})" for i in infr_por_aluno[a.id]
            )
            pdf.set_text_color(170, 0, 0)
            pdf.multi_cell(
                0, 5, _latin1(f"Infrações ({len(infr_por_aluno[a.id])}): {resumo}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT
            )
            pdf.set_text_color(0)
        pdf.ln(2)
        envios = subs_por_aluno.get(a.id, [])
        if not envios:
            pdf.set_font("Helvetica", "I", 9)
            pdf.cell(0, 5, "Nenhum envio.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        for s in envios:
            numero, titulo = numeros.get(s.questao_id, (0, s.questao.titulo))
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(
                0,
                6,
                _latin1(
                    f"Questão {numero} - {titulo}  |  Tentativa {s.tentativa}  |  {STATUS_PT[s.status]}  |  "
                    f"{s.casos_aprovados}/{s.casos_total} casos  |  Tempo gasto {hms(s.segundos_desde_inicio)}  |  "
                    f"{s.tempo_execucao_ms or 0} ms"
                ),
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )
            pdf.set_font("Courier", "", 7.5)
            pdf.set_fill_color(245, 245, 245)
            pdf.multi_cell(
                0, 3.6, _latin1(s.codigo.rstrip() or "(vazio)"), fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT
            )
            pdf.ln(2)

    return bytes(pdf.output())
