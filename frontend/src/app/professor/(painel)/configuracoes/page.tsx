"use client";

import { type FormEvent, useContext, useState } from "react";

import { Alerta, Botao, Campo, Cartao, Entrada } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { AtualizarEquipeContext, useEquipe, type UsuarioEquipe } from "@/lib/equipe";

type Msg = { tipo: "erro" | "sucesso"; texto: string } | null;
const erroDe = (err: unknown, padrao: string) => (err instanceof ApiError ? err.message : padrao);

export default function Configuracoes() {
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Configurações do perfil</h1>
        <p className="text-sm text-slate-500">Altere seu nome, seu e-mail de login e sua senha.</p>
      </div>
      <Dados />
      <Senha />
    </div>
  );
}

function Dados() {
  const eu = useEquipe();
  const atualizarEu = useContext(AtualizarEquipeContext);
  const [f, setF] = useState({ nome: eu.nome, email: eu.email, senha: "" });
  const [msg, setMsg] = useState<Msg>(null);
  const [salvando, setSalvando] = useState(false);
  const trocandoEmail = f.email.trim().toLowerCase() !== eu.email;
  const mudou = f.nome.trim() !== eu.nome || trocandoEmail;

  async function salvar(e: FormEvent) {
    e.preventDefault();
    setSalvando(true);
    setMsg(null);
    try {
      const novo = await api<UsuarioEquipe>("professor", "/auth/me", {
        method: "PATCH",
        body: { nome: f.nome, ...(trocandoEmail ? { email: f.email, senha_atual: f.senha } : {}) },
      });
      atualizarEu(novo);
      setF({ nome: novo.nome, email: novo.email, senha: "" });
      setMsg({ tipo: "sucesso", texto: trocandoEmail ? `Dados salvos. A partir de agora, entre com ${novo.email}.` : "Dados salvos." });
    } catch (err) {
      setMsg({ tipo: "erro", texto: erroDe(err, "Erro ao salvar") });
    } finally {
      setSalvando(false);
    }
  }

  return (
    <Cartao>
      <form onSubmit={salvar} className="space-y-3">
        <h2 className="font-semibold">Dados</h2>
        {msg && <Alerta tipo={msg.tipo}>{msg.texto}</Alerta>}
        <Campo rotulo="Nome">
          <Entrada required minLength={2} maxLength={120} value={f.nome} onChange={(e) => setF({ ...f, nome: e.target.value })} />
        </Campo>
        <Campo rotulo="E-mail" dica="É com ele que você entra no sistema.">
          <Entrada type="email" required autoComplete="username" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
        </Campo>
        {trocandoEmail && (
          <Campo rotulo="Senha atual" dica="Por segurança, trocar o e-mail exige a sua senha.">
            <Entrada type="password" required autoComplete="current-password" value={f.senha} onChange={(e) => setF({ ...f, senha: e.target.value })} />
          </Campo>
        )}
        <div className="flex justify-end">
          <Botao type="submit" carregando={salvando} disabled={!mudou}>
            Salvar dados
          </Botao>
        </div>
      </form>
    </Cartao>
  );
}

function Senha() {
  const [f, setF] = useState({ atual: "", nova: "", confirma: "" });
  const [msg, setMsg] = useState<Msg>(null);
  const [salvando, setSalvando] = useState(false);

  async function salvar(e: FormEvent) {
    e.preventDefault();
    if (f.nova !== f.confirma) return setMsg({ tipo: "erro", texto: "A confirmação não confere com a nova senha." });
    setSalvando(true);
    setMsg(null);
    try {
      await api("professor", "/auth/senha", { body: { senha_atual: f.atual, nova_senha: f.nova } });
      setF({ atual: "", nova: "", confirma: "" });
      setMsg({ tipo: "sucesso", texto: "Senha alterada. Use a nova senha no próximo login." });
    } catch (err) {
      setMsg({ tipo: "erro", texto: erroDe(err, "Erro ao alterar a senha") });
    } finally {
      setSalvando(false);
    }
  }

  return (
    <Cartao>
      <form onSubmit={salvar} className="space-y-3">
        <h2 className="font-semibold">Senha</h2>
        {msg && <Alerta tipo={msg.tipo}>{msg.texto}</Alerta>}
        <Campo rotulo="Senha atual">
          <Entrada type="password" autoComplete="current-password" required value={f.atual} onChange={(e) => setF({ ...f, atual: e.target.value })} />
        </Campo>
        <div className="grid gap-3 sm:grid-cols-2">
          <Campo rotulo="Nova senha" dica="Mínimo de 12 caracteres.">
            <Entrada type="password" autoComplete="new-password" required minLength={12} value={f.nova} onChange={(e) => setF({ ...f, nova: e.target.value })} />
          </Campo>
          <Campo rotulo="Confirme a nova senha">
            <Entrada type="password" autoComplete="new-password" required minLength={12} value={f.confirma} onChange={(e) => setF({ ...f, confirma: e.target.value })} />
          </Campo>
        </div>
        <div className="flex justify-end">
          <Botao type="submit" carregando={salvando}>
            Alterar senha
          </Botao>
        </div>
      </form>
    </Cartao>
  );
}
