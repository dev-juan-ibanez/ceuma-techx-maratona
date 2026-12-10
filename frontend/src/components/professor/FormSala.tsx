"use client";

import { type FormEvent, type ReactNode, useState } from "react";

import { Alerta, Botao, Campo, Entrada } from "@/components/ui";
import CampoLocal, { localDaSala, localParaApi } from "@/components/professor/CampoLocal";
import SeletorResponsavel, { responsavelPadrao } from "@/components/professor/SeletorResponsavel";
import { api, ApiError } from "@/lib/api";
import { useEquipe } from "@/lib/equipe";
import { deInputLocal, paraInputLocal } from "@/lib/format";
import { TIPOS_SALA, type Sala, type TipoSala } from "@/lib/types";

const CURSOS_PADRAO = ["Análise e Desenvolvimento de Sistemas (ADS)", "Engenharia de Software", "Engenharia da Computação"];

interface Props {
  sala?: Sala; // ausente => criação
  /** Criação a partir de uma sala já feita: copia as regras e os cursos (o horário não). */
  modelo?: Sala;
  /** Criação: questões da prova (na ordem). Se vier, publicar exige ao menos uma. */
  questaoIds?: number[];
  /** Conteúdo extra antes dos botões (ex.: a escolha das questões na página "Nova sala"). */
  antesDosBotoes?: ReactNode;
  onSalvo: (s: Sala) => void;
  onCancelar?: () => void;
}

export default function FormSala({ sala, modelo, questaoIds, antesDosBotoes, onSalvo, onCancelar }: Props) {
  const base = sala ?? modelo;
  const [f, setF] = useState(() => ({
    nome: sala?.nome ?? (modelo ? `${modelo.nome} (cópia)`.slice(0, 120) : ""),
    inicio_em: paraInputLocal(sala?.inicio_em ?? new Date(Date.now() + 10 * 60_000).toISOString()),
    duracao_minutos: String(base?.duracao_minutos ?? 120),
    max_tentativas: String(base?.max_tentativas ?? 3),
    max_infracoes: base?.max_infracoes ? String(base.max_infracoes) : "",
    exigir_liberacao_professor: base?.exigir_liberacao_professor ?? false,
    embaralhar_questoes: base?.embaralhar_questoes ?? true,
    primeira_aquecimento: base?.primeira_aquecimento ?? true,
    ativa: sala?.ativa ?? true,
    cursos: base?.cursos ?? [...CURSOS_PADRAO],
    tipo: (base?.tipo ?? "individual") as TipoSala,
    equipe_min: String(base?.equipe_min ?? 2),
    equipe_max: String(base?.equipe_max ?? 3),
  }));
  const classe = f.tipo === "classe";
  const tipoTravado = !!sala && sala.total_alunos > 0;
  const [local, setLocal] = useState(() => localDaSala(base));
  const [novoCurso, setNovoCurso] = useState("");
  const eu = useEquipe();
  const [responsavel, setResponsavel] = useState<number | null>(() => responsavelPadrao(eu));

  function adicionarCurso() {
    const c = novoCurso.trim().replace(/\s+/g, " ");
    if (f.cursos.some((x) => x.toLowerCase() === c.toLowerCase())) {
      setErro(`O curso "${c}" já está na lista.`);
      return;
    }
    if (c.length >= 2) setF({ ...f, cursos: [...f.cursos, c] });
    setErro(null);
    setNovoCurso("");
  }
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);

  async function salvar(e: FormEvent, rascunho = false) {
    e.preventDefault();
    if (!sala && questaoIds && !rascunho && questaoIds.length === 0) {
      setErro("Escolha ao menos uma questão para publicar, ou salve como rascunho.");
      return;
    }
    const geo = localParaApi(local);
    if (typeof geo === "string") {
      setErro(geo);
      return;
    }
    if (f.tipo === "equipe" && Number(f.equipe_min) > Number(f.equipe_max)) {
      setErro("O mínimo de membros da equipe não pode passar do máximo.");
      return;
    }
    setSalvando(true);
    setErro(null);
    const corpo = {
      ...geo,
      nome: f.nome,
      inicio_em: deInputLocal(f.inicio_em),
      duracao_minutos: Number(f.duracao_minutos),
      max_tentativas: Number(f.max_tentativas),
      max_infracoes: f.max_infracoes ? Number(f.max_infracoes) : null,
      exigir_liberacao_professor: f.exigir_liberacao_professor,
      embaralhar_questoes: f.embaralhar_questoes,
      primeira_aquecimento: f.primeira_aquecimento,
      ativa: f.ativa,
      cursos: f.cursos,
      tipo: f.tipo,
      ...(f.tipo === "equipe" ? { equipe_min: Number(f.equipe_min), equipe_max: Number(f.equipe_max) } : {}),
      ...(sala ? {} : { rascunho, professor_id: responsavel, questao_ids: questaoIds ?? [] }),
    };
    try {
      const s = sala
        ? await api<Sala>("professor", `/professor/salas/${sala.id}`, { method: "PATCH", body: corpo })
        : await api<Sala>("professor", "/professor/salas", { body: corpo });
      onSalvo(s);
    } catch (err) {
      setErro(err instanceof ApiError ? err.message : "Erro ao salvar");
    } finally {
      setSalvando(false);
    }
  }

  return (
    <form onSubmit={salvar} className="space-y-4">
      {erro && <Alerta>{erro}</Alerta>}
      {!sala && <SeletorResponsavel valor={responsavel} onChange={setResponsavel} />}
      <fieldset>
        <legend className="mb-1 text-sm font-medium text-slate-700">Tipo</legend>
        <div className="grid gap-2 sm:grid-cols-3" role="radiogroup" aria-label="Tipo da sala">
          {TIPOS_SALA.map((t) => {
            const ativo = f.tipo === t.valor;
            return (
              <button
                key={t.valor}
                type="button"
                role="radio"
                aria-checked={ativo}
                disabled={tipoTravado && !ativo}
                onClick={() => setF({ ...f, tipo: t.valor })}
                className={`cursor-pointer rounded-lg border p-3 text-left text-sm transition disabled:cursor-not-allowed disabled:opacity-50 ${
                  ativo ? "border-sky-600 bg-sky-50 ring-2 ring-sky-600/30" : "border-slate-200 hover:border-slate-300"
                }`}
              >
                <span className="block font-semibold text-slate-800">
                  {t.icone} {t.rotulo}
                </span>
                <span className="mt-0.5 block text-xs text-slate-500">{t.descricao}</span>
              </button>
            );
          })}
        </div>
        {tipoTravado && <p className="mt-1 text-xs text-slate-500">O tipo não pode mudar: alunos já entraram.</p>}
        {f.tipo === "equipe" && (
          <div className="mt-3 grid max-w-md grid-cols-2 gap-4">
            <Campo rotulo="Mínimo de membros" dica="Contando quem cadastra a equipe.">
              <Entrada
                type="number"
                min={1}
                max={10}
                required
                value={f.equipe_min}
                onChange={(e) => setF({ ...f, equipe_min: e.target.value })}
              />
            </Campo>
            <Campo rotulo="Máximo de membros">
              <Entrada
                type="number"
                min={1}
                max={10}
                required
                value={f.equipe_max}
                onChange={(e) => setF({ ...f, equipe_max: e.target.value })}
              />
            </Campo>
          </div>
        )}
      </fieldset>
      <Campo rotulo={classe ? "Nome da classe" : "Nome da maratona"}>
        <Entrada required maxLength={120} value={f.nome} onChange={(e) => setF({ ...f, nome: e.target.value })} />
      </Campo>
      <div className="grid gap-4 sm:grid-cols-3">
        <Campo rotulo="Data e hora de início" dica="Os alunos podem entrar 30 min antes.">
          <Entrada type="datetime-local" required value={f.inicio_em} onChange={(e) => setF({ ...f, inicio_em: e.target.value })} />
        </Campo>
        <Campo rotulo="Duração (min)">
          <Entrada
            type="number"
            min={1}
            max={1440}
            required
            value={f.duracao_minutos}
            onChange={(e) => setF({ ...f, duracao_minutos: e.target.value })}
          />
        </Campo>
        <Campo rotulo="Envios por questão">
          <Entrada
            type="number"
            min={1}
            max={10}
            required
            value={f.max_tentativas}
            onChange={(e) => setF({ ...f, max_tentativas: e.target.value })}
          />
        </Campo>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        {classe ? (
          <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-600">
            <strong>Classe:</strong> sem anti-cheat (o aluno não precisa ficar em tela cheia e pode consultar material),
            sem penalidade e sem classificação.
          </p>
        ) : (
          <Campo rotulo="Bloquear após N infrações" dica="Vazio = nunca bloquear automaticamente (só pausa).">
            <Entrada
              type="number"
              min={1}
              max={100}
              value={f.max_infracoes}
              onChange={(e) => setF({ ...f, max_infracoes: e.target.value })}
            />
          </Campo>
        )}
        <div className="space-y-2 pt-6">
          {!classe && (
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={f.exigir_liberacao_professor}
                onChange={(e) => setF({ ...f, exigir_liberacao_professor: e.target.checked })}
              />
              <span>
                <strong>Só o professor despausa</strong>
                <span className="block text-xs text-slate-500">Após uma infração, o aluno espera você liberar no painel.</span>
              </span>
            </label>
          )}
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={f.embaralhar_questoes}
              disabled={!!sala && sala.total_alunos > 0}
              onChange={(e) => setF({ ...f, embaralhar_questoes: e.target.checked })}
            />
            <span>
              <strong>Embaralhar as questões</strong>
              <span className="block text-xs text-slate-500">
                {sala && sala.total_alunos > 0
                  ? "Não dá para mudar: alunos já entraram (a ordem deles mudaria no meio da prova)."
                  : "Cada aluno vê as questões numa ordem diferente; a 1ª (aquecimento) fica sempre em primeiro."}
              </span>
            </span>
          </label>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={f.primeira_aquecimento}
              onChange={(e) => setF({ ...f, primeira_aquecimento: e.target.checked })}
            />
            <span>
              <strong>A 1ª questão é de aquecimento</strong>
              <span className="block text-xs text-slate-500">
                Serve para o aluno aprender a usar o sistema: não entra na nota nem nas questões resolvidas.
              </span>
            </span>
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={f.ativa} onChange={(e) => setF({ ...f, ativa: e.target.checked })} />
            <strong>Sala ativa</strong> (aceita alunos)
          </label>
        </div>
      </div>
      <fieldset>
        <legend className="mb-1 text-sm font-medium text-slate-700">Cursos que o aluno pode escolher</legend>
        <div className="flex flex-wrap gap-2">
          {f.cursos.map((c) => (
            <span key={c} className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-sm text-sky-900 ring-1 ring-sky-200">
              {c}
              <button
                type="button"
                aria-label={`Remover ${c}`}
                disabled={f.cursos.length <= 1}
                onClick={() => setF({ ...f, cursos: f.cursos.filter((x) => x !== c) })}
                className="text-sky-500 hover:text-red-600 disabled:opacity-30"
              >
                ✕
              </button>
            </span>
          ))}
        </div>
        <div className="mt-2 flex gap-2">
          <Entrada
            placeholder="Adicionar outro curso (ex.: Sistemas de Informação)"
            maxLength={120}
            value={novoCurso}
            onChange={(e) => setNovoCurso(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                adicionarCurso();
              }
            }}
          />
          <Botao type="button" variante="secundario" onClick={adicionarCurso} disabled={novoCurso.trim().length < 2}>
            Adicionar
          </Botao>
        </div>
      </fieldset>
      <CampoLocal valor={local} onChange={setLocal} />
      {antesDosBotoes}
      <div className="flex justify-end gap-2">
        {onCancelar && (
          <Botao type="button" variante="secundario" onClick={onCancelar}>
            Cancelar
          </Botao>
        )}
        {!sala && (
          <Botao
            type="button"
            variante="secundario"
            disabled={salvando}
            title="A sala fica invisível para os alunos (código e senha não funcionam) até você publicar"
            onClick={(e) => {
              const form = (e.currentTarget as HTMLButtonElement).form;
              if (form && !form.reportValidity()) return;
              void salvar(e as unknown as FormEvent, true);
            }}
          >
            Salvar rascunho
          </Botao>
        )}
        <Botao type="submit" carregando={salvando}>
          {sala ? "Salvar alterações" : "Criar e publicar"}
        </Botao>
      </div>
    </form>
  );
}
