"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";

import { useConfirmar } from "@/components/Modal";
import { Alerta, Botao, Campo, Entrada } from "@/components/ui";
import { api, ApiError, sessao } from "@/lib/api";
import { ehCelularOuTablet } from "@/lib/dispositivo";
import { FAIXA } from "@/lib/format";
import { esquecerAluno } from "@/lib/sessaoAluno";
import type { EntrarSalaOut, Faixa, Membro, SalaPublica, SessaoAluno } from "@/lib/types";

// Escolhe-se UMA destas; a preta é marcada à parte, junto com ela.
const FAIXAS: Faixa[] = ["branca", "amarela", "azul"];
const soAlfanumerico = (v: string) => v.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 6);

function dataLonga(iso: string) {
  return new Date(iso).toLocaleString("pt-BR", { weekday: "long", day: "2-digit", month: "long", hour: "2-digit", minute: "2-digit" });
}

type MembroForm = Omit<Membro, "periodo"> & { periodo: string };
const membroVazio = (): MembroForm => ({ nome_completo: "", ra: "", curso: "", periodo: "1" });
const CLASSE_SELECT =
  "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-sky-500 focus:ring-2 focus:ring-sky-200 focus:outline-none";

/** Outro integrante da equipe (o 1º é quem preenche o cadastro principal). */
function CampoMembro({
  n,
  valor,
  cursos,
  obrigatorio,
  onChange,
  onRemover,
}: {
  n: number;
  valor: MembroForm;
  cursos: string[];
  obrigatorio: boolean;
  onChange: (m: MembroForm) => void;
  onRemover?: () => void;
}) {
  return (
    <div className="space-y-2 rounded-lg border border-slate-200 p-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold tracking-wide text-slate-500 uppercase">Membro {n}</span>
        {onRemover && (
          <button type="button" onClick={onRemover} className="cursor-pointer text-xs text-red-700 hover:underline">
            remover
          </button>
        )}
      </div>
      <Entrada
        aria-label={`Nome do membro ${n}`}
        placeholder="Nome completo"
        required={obrigatorio}
        minLength={3}
        maxLength={150}
        value={valor.nome_completo}
        onChange={(e) => onChange({ ...valor, nome_completo: e.target.value })}
      />
      <div className="grid grid-cols-[1fr_1fr] gap-2">
        <Entrada
          aria-label={`RA do membro ${n}`}
          placeholder="RA (6 números)"
          required={obrigatorio}
          inputMode="numeric"
          autoComplete="off"
          pattern="[0-9]{6}"
          title="O RA tem exatamente 6 números"
          className="font-mono tracking-widest"
          value={valor.ra}
          onChange={(e) => onChange({ ...valor, ra: e.target.value.replace(/\D/g, "").slice(0, 6) })}
        />
        <select
          aria-label={`Período do membro ${n}`}
          value={valor.periodo}
          onChange={(e) => onChange({ ...valor, periodo: e.target.value })}
          className={CLASSE_SELECT}
        >
          {Array.from({ length: 10 }, (_, i) => String(i + 1)).map((p) => (
            <option key={p} value={p}>
              {p}º período
            </option>
          ))}
        </select>
      </div>
      <select
        aria-label={`Curso do membro ${n}`}
        required={obrigatorio}
        value={valor.curso}
        onChange={(e) => onChange({ ...valor, curso: e.target.value })}
        className={CLASSE_SELECT}
      >
        <option value="" disabled>
          Curso...
        </option>
        {cursos.map((c) => (
          <option key={c} value={c}>
            {c}
          </option>
        ))}
      </select>
    </div>
  );
}

function CampoCodigo({ rotulo, valor, onChange, autoFocus }: { rotulo: string; valor: string; onChange: (v: string) => void; autoFocus?: boolean }) {
  return (
    <label className="block">
      <span className="mb-1 block text-center text-xs font-semibold tracking-widest text-slate-500 uppercase">{rotulo}</span>
      <input
        aria-label={rotulo}
        autoFocus={autoFocus}
        autoComplete="off"
        spellCheck={false}
        maxLength={6}
        value={valor}
        onChange={(e) => onChange(soAlfanumerico(e.target.value))}
        placeholder="••••••"
        className="w-full rounded-lg border-2 border-slate-300 py-3 text-center font-mono text-2xl font-bold tracking-[0.15em] uppercase sm:text-3xl sm:tracking-[0.35em] placeholder:text-slate-300 focus:border-sky-600 focus:outline-none"
      />
    </label>
  );
}

function faixaMembros(s: SalaPublica) {
  const min = s.equipe_min ?? 1;
  const max = s.equipe_max ?? min;
  return min === max ? `${min} membros` : `${min} a ${max} membros`;
}

export default function EntrarNaSala() {
  const router = useRouter();
  const [etapa, setEtapa] = useState<"credenciais" | "cadastro">("credenciais");
  const [codigo, setCodigo] = useState("");
  const [senha, setSenha] = useState("");
  const [sala, setSala] = useState<SalaPublica | null>(null);
  const [form, setForm] = useState({ nome_completo: "", ra: "", curso: "", periodo: "1", faixa: "" as Faixa | "", faixa_preta: false });
  // Maratona em equipe: nome da equipe e os demais membros.
  const [nomeEquipe, setNomeEquipe] = useState("");
  const [membros, setMembros] = useState<MembroForm[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  // Sessão já existente neste navegador (o aluno saiu da prova sem querer)?
  const [sessaoAtual, setSessaoAtual] = useState<SessaoAluno | null>(null);
  const [verificandoSessao, setVerificandoSessao] = useState(true);
  const [bloqueado, setBloqueado] = useState(false);
  // RA já cadastrado: a única forma de entrar é o código de reentrada dado pelo professor.
  const [pedirReentrada, setPedirReentrada] = useState(false);
  const [codigoReentrada, setCodigoReentrada] = useState("");
  const { confirmar, modalConfirmacao } = useConfirmar();

  useEffect(() => {
    if (!sessao.get("aluno")) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setVerificandoSessao(false);
      return;
    }
    api<SessaoAluno>("aluno", "/aluno/sessao")
      .then(setSessaoAtual)
      .catch((err) => {
        // Token inválido (ex.: reentrada feita em outro computador): esquece a sessão local.
        if (err instanceof ApiError && err.status === 401) sessao.limpar("aluno");
        // Bloqueado: a sessão CONTINUA (o professor pode desbloquear).
        if (err instanceof ApiError && err.status === 403) setBloqueado(true);
      })
      .finally(() => setVerificandoSessao(false));
  }, []);

  /** Esquece a sessão só NESTE navegador; a prova do colega continua intacta no servidor. */
  async function naoSouEu() {
    const ok = await confirmar({
      titulo: "Não é você?",
      mensagem: (
        <>
          A prova salva neste computador será esquecida e você poderá entrar com outros dados.{" "}
          <b>Se for você, não confirme:</b> para voltar depois, só com um código de reentrada do professor.
        </>
      ),
      confirmar: "Não sou eu",
      cancelar: "Sou eu, voltar",
      perigo: true,
    });
    if (!ok) return;
    esquecerAluno(null);
    setSessaoAtual(null);
    setBloqueado(false);
  }

  const credenciaisOk = codigo.length === 6 && senha.length === 6;

  async function verificar(e: FormEvent) {
    e.preventDefault();
    if (!credenciaisOk) return;
    setEnviando(true);
    setErro(null);
    try {
      const s = await api<SalaPublica>(null, "/salas/verificar", { body: { codigo, senha } });
      setSala(s);
      // Maratona (individual ou em equipe) só em computador/notebook; a classe aceita celular.
      if (s.tipo !== "classe" && ehCelularOuTablet()) return;
      if (s.tipo === "equipe") {
        // já abre com os campos do mínimo de membros (além de quem cadastra)
        setMembros((atual) =>
          atual.length ? atual : Array.from({ length: Math.max(0, (s.equipe_min ?? 2) - 1) }, membroVazio),
        );
      }
      if (s.aceita_entrada) setEtapa("cadastro");
    } catch (err) {
      setErro(err instanceof ApiError ? err.message : "Erro inesperado");
    } finally {
      setEnviando(false);
    }
  }

  /** Posição do navegador (salas que exigem o local da prova). Erro = mensagem para o aluno. */
  function obterLocalizacao(): Promise<{ lat: number; lng: number; precisao_m: number }> {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error("Este navegador não informa a localização. Chame o professor."));
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (p) => resolve({ lat: p.coords.latitude, lng: p.coords.longitude, precisao_m: p.coords.accuracy }),
        (err) =>
          reject(
            new Error(
              err.code === err.PERMISSION_DENIED
                ? "Esta maratona só pode ser feita no local da prova: permita a localização (no cadeado ao lado do endereço) e clique em Entrar de novo."
                : "Não foi possível obter sua localização. Verifique se o Wi-Fi ou a localização do computador está ligado e tente de novo.",
            ),
          ),
        { enableHighAccuracy: true, timeout: 20_000, maximumAge: 0 },
      );
    });
  }

  async function entrar(e: FormEvent) {
    e.preventDefault();
    if (!/^\d{6}$/.test(form.ra)) return setErro("O RA deve ter exatamente 6 números.");
    if (!form.curso) return setErro("Escolha seu curso.");
    if (!form.faixa) return setErro("Escolha sua faixa: branca, amarela ou azul.");
    const emEquipe = sala?.tipo === "equipe";
    if (emEquipe && !pedirReentrada) {
      if (nomeEquipe.trim().length < 2) return setErro("Digite o nome da equipe.");
      const ruim = membros.findIndex((m) => !/^\d{6}$/.test(m.ra) || !m.curso || m.nome_completo.trim().length < 3);
      if (ruim >= 0) return setErro(`Complete o nome, o RA (6 números) e o curso do membro ${ruim + 2}.`);
    }
    setEnviando(true);
    setErro(null);
    let localizacao = null;
    if (sala?.exige_localizacao) {
      try {
        localizacao = await obterLocalizacao();
      } catch (err) {
        setErro((err as Error).message);
        setEnviando(false);
        return;
      }
    }
    try {
      const r = await api<EntrarSalaOut>(null, "/salas/entrar", {
        body: {
          codigo,
          senha,
          localizacao,
          ...form,
          periodo: Number(form.periodo),
          equipe: emEquipe
            ? { nome: nomeEquipe, membros: membros.map((m) => ({ ...m, periodo: Number(m.periodo) })) }
            : null,
          dispositivo_movel: ehCelularOuTablet(),
          codigo_reentrada: pedirReentrada && codigoReentrada.length === 6 ? codigoReentrada : null,
        },
      });
      sessao.set("aluno", r.token);
      router.push("/prova");
    } catch (err) {
      setErro(err instanceof ApiError ? err.message : "Erro inesperado");
      if (err instanceof ApiError && err.status === 404) setEtapa("credenciais");
      if (err instanceof ApiError && err.status === 409) setPedirReentrada(true); // RA já cadastrado
      setEnviando(false);
    }
  }

  return (
    <main className="flex flex-1 flex-col items-center justify-center bg-linear-to-br from-slate-900 via-sky-900 to-slate-900 p-4">
      <div className="mb-8 text-center">
        <h1 className="text-4xl font-black tracking-tight text-white">
          Maratona <span className="text-sky-400">Python</span>
        </h1>
        <p className="mt-2 text-sky-100/80">Digite o código e a senha da sala informados pelo professor</p>
      </div>

      <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-2xl">
        {erro && (
          <div className="mb-4">
            <Alerta>{erro}</Alerta>
          </div>
        )}

        {verificandoSessao && <p className="py-6 text-center text-sm text-slate-500">Verificando sua sessão...</p>}

        {!verificandoSessao && bloqueado && !sessaoAtual && (
          <div className="space-y-4 text-center">
            <div className="rounded-lg bg-red-50 p-4 text-red-900 ring-1 ring-red-200">
              <p className="font-bold">Sua prova está bloqueada pelo professor.</p>
              <p className="mt-1 text-sm">Fale com o professor. Quando ele desbloquear, clique em continuar.</p>
            </div>
            <Botao className="w-full py-3 text-base" onClick={() => router.push("/prova")}>
              Continuar
            </Botao>
            <button
              type="button"
              onClick={() => void naoSouEu()}
              className="text-sm text-slate-500 underline hover:text-slate-800"
            >
              Não sou eu — entrar com outros dados
            </button>
          </div>
        )}

        {!verificandoSessao && sessaoAtual && (
          <div className="space-y-4 text-center">
            <div className="rounded-lg bg-sky-50 p-4 ring-1 ring-sky-200">
              <p className="text-xs font-semibold tracking-wider text-sky-700 uppercase">
                {sessaoAtual.finalizado || sessaoAtual.situacao === "encerrada" ? "Prova finalizada" : "Você tem uma prova em andamento"}
              </p>
              <p className="mt-1 text-lg font-bold">{sessaoAtual.sala_nome}</p>
              <p className="text-sm text-slate-600">
                {sessaoAtual.nome_completo} · RA {sessaoAtual.ra}
              </p>
            </div>
            <Botao className="w-full py-3 text-base" onClick={() => router.push("/prova")}>
              {sessaoAtual.finalizado || sessaoAtual.situacao === "encerrada"
                ? "Ver meu resultado"
                : `Continuar como ${sessaoAtual.nome_completo.split(" ")[0]}`}
            </Botao>
            <button type="button" onClick={() => void naoSouEu()} className="text-sm text-slate-500 underline hover:text-slate-800">
              Não sou {sessaoAtual.nome_completo.split(" ")[0]} — entrar com outros dados
            </button>
          </div>
        )}

        {!verificandoSessao && !sessaoAtual && !bloqueado && etapa === "credenciais" && (
          <form onSubmit={verificar} className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <CampoCodigo rotulo="Código da sala" valor={codigo} onChange={setCodigo} autoFocus />
              <CampoCodigo rotulo="Senha" valor={senha} onChange={setSenha} />
            </div>
            {sala && sala.tipo !== "classe" && ehCelularOuTablet() && (
              <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900">
                <p className="font-bold">📵 {sala.nome}: só em computador ou notebook</p>
                <p className="mt-1">
                  A maratona não pode ser feita no celular nem no tablet. Use um computador do laboratório ou o seu
                  notebook, com o mesmo código e a mesma senha.
                </p>
              </div>
            )}
            {sala && !sala.aceita_entrada && !(sala.tipo !== "classe" && ehCelularOuTablet()) && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
                <p className="font-bold">{sala.nome}</p>
                <p className="mt-1">
                  Esta maratona está agendada para <strong>{dataLonga(sala.inicio_em)}</strong>.
                </p>
                <p className="mt-1">
                  A entrada abre às <strong>{new Date(sala.abre_em).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}</strong>{" "}
                  desse dia. Volte nesse horário.
                </p>
              </div>
            )}
            <Botao type="submit" disabled={!credenciaisOk} carregando={enviando} className="w-full py-3 text-base">
              Entrar
            </Botao>
          </form>
        )}

        {!verificandoSessao && !sessaoAtual && !bloqueado && etapa === "cadastro" && sala && (
          <form onSubmit={entrar} className="space-y-3">
            <div className="flex items-center justify-between rounded-md bg-slate-100 px-3 py-2 text-sm">
              <span>
                <strong>{sala.nome}</strong> · sala <span className="font-mono tracking-widest">{codigo}</span>
              </span>
              <button type="button" className="text-sky-700 hover:underline" onClick={() => setEtapa("credenciais")}>
                trocar
              </button>
            </div>
            {sala.exige_localizacao && (
              <div className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900 ring-1 ring-amber-200">
                📍 Esta maratona só pode ser feita no local da prova
                {sala.geo_descricao ? (
                  <>
                    {" "}
                    (<strong>{sala.geo_descricao}</strong>)
                  </>
                ) : null}
                . Ao clicar em Entrar, <strong>permita o acesso à sua localização</strong>.
              </div>
            )}
            {sala.tipo === "equipe" && (
              <>
                <Campo rotulo="Nome da equipe">
                  <Entrada
                    required={!pedirReentrada}
                    minLength={2}
                    maxLength={120}
                    autoFocus
                    value={nomeEquipe}
                    onChange={(e) => setNomeEquipe(e.target.value)}
                  />
                </Campo>
                <p className="rounded-md bg-sky-50 px-3 py-2 text-xs text-sky-900 ring-1 ring-sky-200">
                  👥 Maratona em equipe ({faixaMembros(sala)}): a equipe usa <strong>este computador</strong>. Preencha
                  primeiro os seus dados (membro 1) e depois os dos colegas.
                </p>
              </>
            )}
            <Campo rotulo={sala.tipo === "equipe" ? "Seu nome completo (membro 1)" : "Nome completo"}>
              <Entrada
                required
                minLength={3}
                maxLength={150}
                autoFocus={sala.tipo !== "equipe"}
                value={form.nome_completo}
                onChange={(e) => setForm({ ...form, nome_completo: e.target.value })}
              />
            </Campo>
            <div className="grid grid-cols-2 gap-3">
              <Campo rotulo="RA" dica="6 números">
                <Entrada
                  required
                  inputMode="numeric"
                  autoComplete="off"
                  minLength={6}
                  maxLength={6}
                  pattern="[0-9]{6}"
                  title="O RA tem exatamente 6 números"
                  placeholder="000000"
                  className="font-mono tracking-widest"
                  value={form.ra}
                  // só dígitos: letras, espaços e pontos são descartados enquanto digita (ou ao colar)
                  onChange={(e) => setForm({ ...form, ra: e.target.value.replace(/\D/g, "").slice(0, 6) })}
                />
              </Campo>
              <Campo rotulo="Período">
                <select
                  aria-label="Período"
                  required
                  value={form.periodo}
                  onChange={(e) => setForm({ ...form, periodo: e.target.value })}
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-sky-500 focus:ring-2 focus:ring-sky-200 focus:outline-none"
                >
                  {Array.from({ length: 10 }, (_, i) => String(i + 1)).map((n) => (
                    <option key={n} value={n}>
                      {n}º período
                    </option>
                  ))}
                </select>
              </Campo>
            </div>
            <Campo rotulo="Curso">
              <select
                aria-label="Curso"
                required
                value={form.curso}
                onChange={(e) => setForm({ ...form, curso: e.target.value })}
                className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-sky-500 focus:ring-2 focus:ring-sky-200 focus:outline-none"
              >
                <option value="" disabled>
                  Selecione...
                </option>
                {sala.cursos.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </Campo>
            <fieldset>
              <legend className="mb-1 text-sm font-medium text-slate-700">Faixa</legend>
              <p className="mb-2 text-xs text-slate-500">Escolha uma: branca, amarela ou azul. Se você também é faixa preta, marque abaixo.</p>
              <div className="grid grid-cols-3 gap-2">
                {FAIXAS.map((f) => (
                  <button
                    key={f}
                    type="button"
                    aria-pressed={form.faixa === f}
                    onClick={() => setForm({ ...form, faixa: f })}
                    className={`rounded-md py-2 text-sm font-semibold transition ${FAIXA[f].cor} ${
                      form.faixa === f ? "ring-4 ring-sky-500 ring-offset-1" : "opacity-70 hover:opacity-100"
                    }`}
                  >
                    {FAIXA[f].rotulo}
                  </button>
                ))}
              </div>
              <label
                className={`mt-2 flex items-center gap-3 rounded-md px-3 py-2 text-sm font-semibold transition ${
                  form.faixa_preta ? "bg-slate-900 text-white ring-4 ring-sky-500 ring-offset-1" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                <input
                  type="checkbox"
                  checked={form.faixa_preta}
                  onChange={(e) => setForm({ ...form, faixa_preta: e.target.checked })}
                  className="h-4 w-4 accent-slate-900"
                />
                Também sou faixa preta
              </label>
            </fieldset>
            {sala.tipo === "equipe" && (
              <div className="space-y-2">
                {membros.map((m, i) => (
                  <CampoMembro
                    key={i}
                    n={i + 2}
                    valor={m}
                    cursos={sala.cursos}
                    obrigatorio={!pedirReentrada}
                    onChange={(novo) => setMembros(membros.map((x, j) => (j === i ? novo : x)))}
                    onRemover={
                      i + 2 > (sala.equipe_min ?? 1) ? () => setMembros(membros.filter((_, j) => j !== i)) : undefined
                    }
                  />
                ))}
                {membros.length + 1 < (sala.equipe_max ?? 3) && (
                  <button
                    type="button"
                    onClick={() => setMembros([...membros, membroVazio()])}
                    className="w-full cursor-pointer rounded-lg border border-dashed border-slate-300 py-2 text-sm text-slate-600 hover:border-sky-500 hover:text-sky-700"
                  >
                    + Adicionar membro
                  </button>
                )}
              </div>
            )}
            {pedirReentrada && (
              <div className="rounded-lg border border-amber-300 bg-amber-50 p-3">
                <CampoCodigo rotulo="Código de reentrada (peça ao professor)" valor={codigoReentrada} onChange={setCodigoReentrada} />
                <p className="mt-2 text-xs text-amber-900">
                  Este RA já está na prova. Se é você e trocou de computador, o professor gera um código de uso único no painel.
                </p>
              </div>
            )}
            {sala.tipo === "classe" ? (
              <p className="text-xs text-slate-500">
                Esta é uma <strong>classe</strong>: resolva as atividades no seu ritmo até o horário de término.
              </p>
            ) : (
              <p className="text-xs text-slate-500">
                A prova é feita em tela cheia. Se você trocar de aba, minimizar a janela ou sair da tela cheia, a prova será
                pausada e o professor será avisado.
              </p>
            )}
            <Botao type="submit" carregando={enviando} className="w-full py-3 text-base">
              Entrar na prova
            </Botao>
          </form>
        )}
      </div>

      <Link href="/professor/login" className="mt-8 text-sm text-sky-200/70 hover:text-white">
        Sou da equipe (professor, monitor ou admin)
      </Link>
      {modalConfirmacao}
    </main>
  );
}
