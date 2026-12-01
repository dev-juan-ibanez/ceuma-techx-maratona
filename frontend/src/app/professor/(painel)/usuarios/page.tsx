"use client";

import { type FormEvent, useState } from "react";

import { useConfirmar } from "@/components/Modal";
import Paginacao, { recortar } from "@/components/Paginacao";
import { Alerta, Botao, Campo, Cartao, Carregando, Entrada } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { PAPEL, type Papel, useEquipe } from "@/lib/equipe";
import { dataHora, plural } from "@/lib/format";
import { useDados } from "@/lib/useDados";

interface Usuario {
  id: number;
  nome: string;
  email: string;
  papel: Papel;
  ativo: boolean;
  professores: { id: number; nome: string }[];
  total_salas: number;
  total_questoes: number;
  criado_em: string;
}

const PAPEIS: Papel[] = ["professor", "monitor", "admin"];
const DESCRICAO: Record<Papel, string> = {
  admin: "Tudo, em todas as salas e questões, e gerencia os usuários.",
  professor: "Cria e conduz as próprias maratonas e questões.",
  monitor: "Ajuda os professores vinculados: acompanha, atende alunos, cria questões e salas. Não exclui nada.",
};

const POR_PAGINA = 15;
type OrdemUsuarios = "papel" | "nome_asc" | "nome_desc" | "criacao_desc" | "criacao_asc";
const ORDENS_USUARIOS: [OrdemUsuarios, string][] = [
  ["papel", "Papel (admin, professor, monitor)"],
  ["nome_asc", "Nome: A → Z"],
  ["nome_desc", "Nome: Z → A"],
  ["criacao_desc", "Criação: mais recentes"],
  ["criacao_asc", "Criação: mais antigos"],
];
const ORDEM_PAPEL: Record<Papel, number> = { admin: 0, professor: 1, monitor: 2 };
const porNome = (a: Usuario, b: Usuario) => a.nome.localeCompare(b.nome, "pt-BR", { sensitivity: "base" });
const ORDENADORES: Record<OrdemUsuarios, (a: Usuario, b: Usuario) => number> = {
  papel: (a, b) => ORDEM_PAPEL[a.papel] - ORDEM_PAPEL[b.papel] || Number(b.ativo) - Number(a.ativo) || porNome(a, b),
  nome_asc: porNome,
  nome_desc: (a, b) => porNome(b, a),
  criacao_desc: (a, b) => Date.parse(b.criado_em) - Date.parse(a.criado_em),
  criacao_asc: (a, b) => Date.parse(a.criado_em) - Date.parse(b.criado_em),
};

function chip(ativo: boolean, rotulo: string, n: number, onClick: () => void, chave?: string) {
  return (
    <button
      key={chave ?? rotulo}
      type="button"
      aria-pressed={ativo}
      onClick={onClick}
      className={`rounded-full px-3 py-1 text-sm font-medium ring-1 transition ${
        ativo ? "bg-sky-700 text-white ring-sky-700" : "bg-white text-slate-700 ring-slate-300 hover:bg-slate-50"
      }`}
    >
      {rotulo} <span className={ativo ? "text-sky-100" : "text-slate-400"}>{n}</span>
    </button>
  );
}

export default function Usuarios() {
  const eu = useEquipe();
  const { dados: usuarios, erro, recarregar } = useDados<Usuario[]>(eu.papel === "admin" ? "/admin/usuarios" : null);
  const [msg, setMsg] = useState<{ tipo: "erro" | "sucesso"; texto: string } | null>(null);
  const [senhaMostrada, setSenhaMostrada] = useState<{ quem: string; senha: string } | null>(null);
  const [vinculando, setVinculando] = useState<Usuario | null>(null);
  // Monitor recém-criado: a janela de vínculos abre DEPOIS que o admin fecha a da senha.
  const [vincularDepois, setVincularDepois] = useState<Usuario | null>(null);
  const [novo, setNovo] = useState({ nome: "", email: "", papel: "professor" as Papel });
  const [criando, setCriando] = useState(false);
  const { confirmar, modalConfirmacao } = useConfirmar();
  // Filtros, ordenação, páginas e seleção (para excluir em massa).
  const [busca, setBusca] = useState("");
  const [filtroPapel, setFiltroPapel] = useState<Papel | "todos">("todos");
  const [filtroSituacao, setFiltroSituacao] = useState<"todas" | "ativos" | "desativados">("todas");
  const [ordem, setOrdem] = useState<OrdemUsuarios>("papel");
  const [pagina, setPagina] = useState(1);
  const [selecionando, setSelecionando] = useState(false);
  const [selecionados, setSelecionados] = useState<Set<number>>(new Set());

  if (eu.papel !== "admin") return <Alerta>Apenas administradores podem gerenciar usuários.</Alerta>;
  if (!usuarios) return erro ? <Alerta>{erro}</Alerta> : <Carregando />;
  const professores = usuarios.filter((u) => u.papel === "professor");

  const termo = busca.trim().toLowerCase();
  const porBusca = usuarios.filter(
    (u) => !termo || u.nome.toLowerCase().includes(termo) || u.email.toLowerCase().includes(termo),
  );
  const contaPapel = (p: Papel) =>
    porBusca.filter((u) => u.papel === p && (filtroSituacao === "todas" || u.ativo === (filtroSituacao === "ativos"))).length;
  const contaSituacao = (ativo: boolean) =>
    porBusca.filter((u) => u.ativo === ativo && (filtroPapel === "todos" || u.papel === filtroPapel)).length;
  const lista = porBusca
    .filter((u) => filtroPapel === "todos" || u.papel === filtroPapel)
    .filter((u) => filtroSituacao === "todas" || u.ativo === (filtroSituacao === "ativos"))
    .sort(ORDENADORES[ordem]);
  const { atual: paginaAtual, visiveis } = recortar(lista, pagina, POR_PAGINA);
  const filtrando = !!termo || filtroPapel !== "todos" || filtroSituacao !== "todas" || ordem !== "papel";
  const podeExcluir = (u: Usuario) => u.id !== eu.id && u.total_salas === 0 && u.total_questoes === 0;
  const comPagina1 = <T,>(f: (v: T) => void) => (v: T) => {
    f(v);
    setPagina(1);
  };
  function limparFiltros() {
    setBusca("");
    setFiltroPapel("todos");
    setFiltroSituacao("todas");
    setOrdem("papel");
    setPagina(1);
  }
  const alternar = (id: number) =>
    setSelecionados((atual) => {
      const novo = new Set(atual);
      if (novo.has(id)) novo.delete(id);
      else novo.add(id);
      return novo;
    });

  async function excluirSelecionados() {
    const alvo = usuarios!.filter((u) => selecionados.has(u.id) && podeExcluir(u));
    if (!alvo.length) return;
    const ok = await confirmar({
      titulo: `Excluir ${plural(alvo.length, "usuário", "usuários")}?`,
      mensagem: (
        <>
          {alvo.length <= 8 ? (
            <>Serão excluídos: {alvo.map((u) => u.nome).join(", ")}.</>
          ) : (
            <>Serão excluídos {alvo.length} usuários.</>
          )}{" "}
          <b>Isso não pode ser desfeito.</b> O que essas pessoas fizeram continua na auditoria.
        </>
      ),
      confirmar: `Excluir ${plural(alvo.length, "usuário", "usuários")}`,
      perigo: true,
    });
    if (!ok) return;
    let feitos = 0;
    const falhas: string[] = [];
    for (const u of alvo) {
      try {
        await api("professor", `/admin/usuarios/${u.id}`, { method: "DELETE" });
        feitos += 1;
      } catch (err) {
        falhas.push(`${u.nome}: ${err instanceof ApiError ? err.message : "erro"}`);
      }
    }
    setSelecionados(new Set());
    if (!falhas.length) setSelecionando(false);
    setMsg(
      falhas.length
        ? { tipo: "erro", texto: `${plural(feitos, "usuário excluído", "usuários excluídos")}. Falhou: ${falhas.join("; ")}` }
        : { tipo: "sucesso", texto: `${plural(feitos, "usuário excluído", "usuários excluídos")}.` },
    );
    await recarregar();
  }

  async function executar(acao: () => Promise<unknown>, sucesso: string) {
    setMsg(null);
    try {
      await acao();
      setMsg({ tipo: "sucesso", texto: sucesso });
      await recarregar();
    } catch (err) {
      setMsg({ tipo: "erro", texto: err instanceof ApiError ? err.message : "Erro" });
    }
  }

  async function criar(e: FormEvent) {
    e.preventDefault();
    setCriando(true);
    setMsg(null);
    try {
      const r = await api<{ usuario: Usuario; senha_temporaria: string | null }>("professor", "/admin/usuarios", { body: novo });
      if (r.senha_temporaria) setSenhaMostrada({ quem: r.usuario.nome, senha: r.senha_temporaria });
      setNovo({ nome: "", email: "", papel: "professor" });
      if (r.usuario.papel === "monitor") {
        if (r.senha_temporaria) setVincularDepois(r.usuario);
        else setVinculando(r.usuario);
      }
      await recarregar();
    } catch (err) {
      setMsg({ tipo: "erro", texto: err instanceof ApiError ? err.message : "Erro" });
    } finally {
      setCriando(false);
    }
  }

  const patch = (u: Usuario, corpo: Partial<Pick<Usuario, "papel" | "ativo">>, texto: string) =>
    executar(() => api("professor", `/admin/usuarios/${u.id}`, { method: "PATCH", body: corpo }), texto);

  async function mudarPapel(u: Usuario, papel: Papel) {
    const ok = await confirmar({
      titulo: `Mudar o papel de ${u.nome}?`,
      mensagem: (
        <>
          De <b>{PAPEL[u.papel].rotulo}</b> para <b>{PAPEL[papel].rotulo}</b>. {DESCRICAO[papel]} Vale na hora, mesmo com o login aberto.
        </>
      ),
      confirmar: `Tornar ${PAPEL[papel].rotulo}`,
      perigo: papel === "admin",
    });
    if (ok) await patch(u, { papel }, `${u.nome} agora é ${PAPEL[papel].rotulo}.`);
  }

  async function alternarAtivo(u: Usuario) {
    if (u.ativo) {
      const ok = await confirmar({
        titulo: `Desativar ${u.nome}?`,
        mensagem: "A pessoa perde o acesso na hora, mesmo com o login aberto. As salas e questões dela continuam. Dá para reativar depois.",
        confirmar: "Desativar",
        perigo: true,
      });
      if (!ok) return;
    }
    await patch(u, { ativo: !u.ativo }, `${u.nome} ${u.ativo ? "desativado" : "reativado"}.`);
  }

  async function excluir(u: Usuario) {
    const ok = await confirmar({
      titulo: `Excluir ${u.nome}?`,
      mensagem: (
        <>
          A conta <b>{u.email}</b> será excluída. <b>Isso não pode ser desfeito.</b> O que essa pessoa fez continua na auditoria.
        </>
      ),
      confirmar: "Excluir usuário",
      perigo: true,
    });
    if (ok) await executar(() => api("professor", `/admin/usuarios/${u.id}`, { method: "DELETE" }), `${u.nome} foi excluído.`);
  }

  async function redefinir(u: Usuario) {
    const ok = await confirmar({
      titulo: `Redefinir a senha de ${u.nome}?`,
      mensagem: "O sistema gera uma senha temporária. A senha atual deixa de funcionar na hora e não pode ser recuperada.",
      confirmar: "Redefinir senha",
      perigo: true,
    });
    if (!ok) return;
    try {
      const r = await api<{ senha_temporaria: string }>("professor", `/admin/usuarios/${u.id}/redefinir-senha`, { method: "POST" });
      setSenhaMostrada({ quem: u.nome, senha: r.senha_temporaria });
    } catch (err) {
      setMsg({ tipo: "erro", texto: err instanceof ApiError ? err.message : "Erro" });
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Usuários da equipe</h1>
        <p className="text-sm text-slate-500">Alunos não têm conta: entram com o código e a senha da sala.</p>
      </div>

      <Cartao>
        <h2 className="mb-3 font-semibold">Novo usuário</h2>
        <form onSubmit={criar} className="grid gap-3 md:grid-cols-[1fr_1fr_auto_auto] md:items-end">
          <Campo rotulo="Nome">
            <Entrada required minLength={2} maxLength={120} value={novo.nome} onChange={(e) => setNovo({ ...novo, nome: e.target.value })} />
          </Campo>
          <Campo rotulo="E-mail">
            <Entrada type="email" required value={novo.email} onChange={(e) => setNovo({ ...novo, email: e.target.value })} />
          </Campo>
          <Campo rotulo="Papel">
            <select
              aria-label="Papel do novo usuário"
              value={novo.papel}
              onChange={(e) => setNovo({ ...novo, papel: e.target.value as Papel })}
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {PAPEIS.map((p) => (
                <option key={p} value={p}>
                  {PAPEL[p].rotulo}
                </option>
              ))}
            </select>
          </Campo>
          <Botao type="submit" carregando={criando}>
            Criar
          </Botao>
        </form>
        <p className="mt-2 text-xs text-slate-500">
          {DESCRICAO[novo.papel]} O sistema gera uma senha temporária; a pessoa troca em “Configurações” (menu com o nome dela).
        </p>
      </Cartao>

      {msg && <Alerta tipo={msg.tipo}>{msg.texto}</Alerta>}

      <div className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
        <div className="grid gap-3 md:grid-cols-[1fr_auto_auto]">
          <Entrada
            placeholder="Buscar por nome ou e-mail"
            aria-label="Buscar usuário"
            value={busca}
            onChange={(e) => comPagina1(setBusca)(e.target.value)}
          />
          <select
            aria-label="Ordenar usuários"
            value={ordem}
            onChange={(e) => comPagina1(setOrdem)(e.target.value as OrdemUsuarios)}
            className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            {ORDENS_USUARIOS.map(([v, r]) => (
              <option key={v} value={v}>
                Ordenar: {r}
              </option>
            ))}
          </select>
          <Botao
            variante="secundario"
            onClick={() => {
              setSelecionando(!selecionando);
              setSelecionados(new Set());
            }}
          >
            {selecionando ? "Cancelar seleção" : "Selecionar para excluir"}
          </Botao>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap gap-2" role="group" aria-label="Filtrar por papel">
            {chip(filtroPapel === "todos", "Todos os papéis", porBusca.filter((u) => filtroSituacao === "todas" || u.ativo === (filtroSituacao === "ativos")).length, () => comPagina1(setFiltroPapel)("todos"))}
            {PAPEIS.map((p) => chip(filtroPapel === p, PAPEL[p].rotulo, contaPapel(p), () => comPagina1(setFiltroPapel)(p), p))}
          </div>
          <span className="mx-1 h-5 w-px bg-slate-200" />
          <div className="flex flex-wrap gap-2" role="group" aria-label="Filtrar por situação">
            {chip(filtroSituacao === "todas", "Todas as situações", porBusca.filter((u) => filtroPapel === "todos" || u.papel === filtroPapel).length, () => comPagina1(setFiltroSituacao)("todas"))}
            {chip(filtroSituacao === "ativos", "Ativos", contaSituacao(true), () => comPagina1(setFiltroSituacao)("ativos"))}
            {chip(filtroSituacao === "desativados", "Desativados", contaSituacao(false), () => comPagina1(setFiltroSituacao)("desativados"))}
          </div>
          {filtrando && (
            <button type="button" onClick={limparFiltros} className="ml-auto rounded-md px-3 py-1 text-sm font-medium text-sky-700 hover:bg-sky-50">
              ✕ Limpar filtros
            </button>
          )}
        </div>
      </div>

      {selecionando && (
        <div className="sticky top-2 z-10 flex flex-wrap items-center gap-3 rounded-lg bg-slate-900 px-4 py-3 text-sm text-white shadow-lg">
          <span>
            <b>{selecionados.size}</b> selecionado(s)
          </span>
          <button type="button" className="text-sky-300 hover:underline" onClick={() => setSelecionados(new Set(lista.filter(podeExcluir).map((u) => u.id)))}>
            selecionar todos os {lista.filter(podeExcluir).length} que podem ser excluídos
          </button>
          {selecionados.size > 0 && (
            <button type="button" className="text-slate-300 hover:underline" onClick={() => setSelecionados(new Set())}>
              desmarcar
            </button>
          )}
          <span className="text-xs text-slate-400">Quem é responsável por salas ou questões só pode ser desativado.</span>
          <Botao variante="perigo" className="ml-auto" disabled={!selecionados.size} onClick={() => void excluirSelecionados()}>
            Excluir selecionados
          </Botao>
        </div>
      )}

      {lista.length === 0 && <p className="rounded-lg bg-white p-6 text-center text-slate-500">Nenhum usuário com esses filtros.</p>}
      <div className={`overflow-x-auto rounded-lg border border-slate-200 bg-white ${lista.length === 0 ? "hidden" : ""}`}>
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs font-semibold tracking-wide text-slate-500 uppercase">
            <tr>
              {selecionando && <th className="w-8 px-3 py-2" />}
              <th className="px-3 py-2">Nome</th>
              <th className="px-3 py-2">Papel</th>
              <th className="px-3 py-2">Auxilia / conteúdo</th>
              <th className="px-3 py-2">Situação</th>
              <th className="px-3 py-2">Ações</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {visiveis.map((u) => {
              const souEu = u.id === eu.id;
              return (
                <tr key={u.id} className={u.ativo ? "" : "bg-slate-50 text-slate-400"}>
                  {selecionando && (
                    <td className="px-3 py-2">
                      <input
                        type="checkbox"
                        aria-label={`Selecionar ${u.nome} (${u.email})`}
                        disabled={!podeExcluir(u)}
                        title={!podeExcluir(u) ? (souEu ? "Você não pode excluir a si mesmo" : "Responsável por salas ou questões: só pode ser desativado") : undefined}
                        checked={selecionados.has(u.id)}
                        onChange={() => alternar(u.id)}
                      />
                    </td>
                  )}
                  <td className="px-3 py-2">
                    <div className="font-medium">
                      {u.nome} {souEu && <span className="text-xs text-slate-400">(você)</span>}
                    </div>
                    <div className="text-xs text-slate-500">{u.email}</div>
                  </td>
                  <td className="px-3 py-2">
                    <select
                      aria-label={`Papel de ${u.nome}`}
                      value={u.papel}
                      disabled={souEu}
                      onChange={(e) => void mudarPapel(u, e.target.value as Papel)}
                      className="rounded border border-slate-300 bg-white px-2 py-1 text-xs disabled:opacity-60"
                    >
                      {PAPEIS.map((p) => (
                        <option key={p} value={p}>
                          {PAPEL[p].rotulo}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-3 py-2 text-xs">
                    {u.papel === "monitor" ? (
                      <div className="flex flex-wrap items-center gap-1">
                        {u.professores.length ? (
                          u.professores.map((p) => (
                            <span key={p.id} className="rounded bg-amber-50 px-2 py-0.5 text-amber-900 ring-1 ring-amber-200">
                              {p.nome}
                            </span>
                          ))
                        ) : (
                          <span className="text-red-600">sem professor vinculado</span>
                        )}
                        <button type="button" className="ml-1 text-sky-700 underline" onClick={() => setVinculando(u)}>
                          editar
                        </button>
                      </div>
                    ) : (
                      <span className="text-slate-500">
                        {plural(u.total_salas, "sala", "salas")} · {plural(u.total_questoes, "questão", "questões")}
                      </span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-xs">
                    {u.ativo ? "Ativo" : "Desativado"}
                    <div className="text-slate-400">desde {dataHora(u.criado_em)}</div>
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    <div className="flex gap-1">
                      <Botao variante="secundario" className="px-2 py-1 text-xs" onClick={() => redefinir(u)}>
                        Redefinir senha
                      </Botao>
                      {!souEu && (
                        <Botao
                          variante={u.ativo ? "perigo" : "sucesso"}
                          className="px-2 py-1 text-xs"
                          onClick={() => void alternarAtivo(u)}
                        >
                          {u.ativo ? "Desativar" : "Reativar"}
                        </Botao>
                      )}
                      {/* Só some quem não é dono de nada; quem tem salas/questões é desativado. */}
                      {!souEu && u.total_salas === 0 && u.total_questoes === 0 && (
                        <Botao variante="fantasma" className="px-2 py-1 text-xs text-red-600! hover:bg-red-50" onClick={() => void excluir(u)}>
                          Excluir
                        </Botao>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <Paginacao pagina={paginaAtual} total={lista.length} porPagina={POR_PAGINA} onPagina={setPagina} rotulo={["usuário", "usuários"]} />

      {senhaMostrada && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" role="dialog" aria-modal="true" aria-label="Senha temporária">
          <div className="w-full max-w-md rounded-xl bg-white p-6 text-center shadow-2xl">
            <h3 className="text-lg font-bold">Senha temporária de {senhaMostrada.quem}</h3>
            <p className="mt-1 text-sm text-slate-600">Entregue à pessoa. Ela não será mostrada de novo; peça para trocar em “Configurações”.</p>
            <div className="my-5 rounded-md bg-slate-100 px-3 py-3 font-mono text-xl font-bold break-all select-all">{senhaMostrada.senha}</div>
            <Botao
              onClick={() => {
                setSenhaMostrada(null);
                if (vincularDepois) {
                  setVinculando(vincularDepois);
                  setVincularDepois(null);
                }
              }}
            >
              Fechar
            </Botao>
          </div>
        </div>
      )}

      {modalConfirmacao}

      {vinculando && (
        <ModalVinculos
          monitor={vinculando}
          professores={professores}
          onFechar={() => setVinculando(null)}
          onSalvo={async (texto) => {
            setVinculando(null);
            setMsg({ tipo: "sucesso", texto });
            await recarregar();
          }}
        />
      )}
    </div>
  );
}

function ModalVinculos({
  monitor,
  professores,
  onFechar,
  onSalvo,
}: {
  monitor: Usuario;
  professores: Usuario[];
  onFechar: () => void;
  onSalvo: (texto: string) => void;
}) {
  const [marcados, setMarcados] = useState<number[]>(monitor.professores.map((p) => p.id));
  const [erro, setErro] = useState<string | null>(null);
  async function salvar() {
    try {
      await api("professor", `/admin/usuarios/${monitor.id}/professores`, { method: "PUT", body: { professor_ids: marcados } });
      onSalvo(`Vínculos de ${monitor.nome} atualizados.`);
    } catch (err) {
      setErro(err instanceof ApiError ? err.message : "Erro");
    }
  }
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" role="dialog" aria-modal="true" aria-label="Vínculos do monitor">
      <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-2xl">
        <h3 className="text-lg font-bold">Quem {monitor.nome} auxilia?</h3>
        <p className="mt-1 text-sm text-slate-600">O monitor vê e ajuda em todas as maratonas e no banco de questões destes professores.</p>
        {erro && (
          <div className="mt-3">
            <Alerta>{erro}</Alerta>
          </div>
        )}
        <div className="mt-4 max-h-72 space-y-2 overflow-y-auto">
          {professores.length === 0 && <p className="text-sm text-slate-500">Nenhum professor cadastrado.</p>}
          {professores.map((p) => (
            <label key={p.id} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={marcados.includes(p.id)}
                onChange={(e) => setMarcados(e.target.checked ? [...marcados, p.id] : marcados.filter((x) => x !== p.id))}
              />
              {p.nome} <span className="text-xs text-slate-400">{p.email}</span>
            </label>
          ))}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Botao variante="secundario" onClick={onFechar}>
            Cancelar
          </Botao>
          <Botao onClick={salvar}>Salvar vínculos</Botao>
        </div>
      </div>
    </div>
  );
}
