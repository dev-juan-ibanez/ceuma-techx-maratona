"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alerta, Botao, Campo, Entrada, EntradaSenha } from "@/components/ui";
import { api, ApiError, sessao } from "@/lib/api";

export default function LoginProfessor() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [senha, setSenha] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  async function entrar(e: FormEvent) {
    e.preventDefault();
    setEnviando(true);
    setErro(null);
    try {
      const r = await api<{ access_token: string }>(null, "/auth/login", { body: { email, senha } });
      sessao.set("professor", r.access_token);
      // O Next guarda páginas já visitadas (escondidas) na memória: não deixe a senha lá.
      setSenha("");
      setEmail("");
      router.replace("/professor");
    } catch (err) {
      setErro(err instanceof ApiError ? err.message : "Erro inesperado");
      setEnviando(false);
    }
  }

  return (
    <main className="flex flex-1 items-center justify-center bg-slate-900 p-4">
      <form onSubmit={entrar} className="w-full max-w-sm space-y-4 rounded-xl bg-white p-6 shadow-2xl">
        <div>
          <h1 className="text-xl font-bold">Área da equipe</h1>
          <p className="text-sm text-slate-500">Professores, monitores e administradores</p>
        </div>
        {erro && <Alerta>{erro}</Alerta>}
        <Campo rotulo="E-mail">
          <Entrada type="email" autoComplete="username" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />
        </Campo>
        <Campo rotulo="Senha">
          <EntradaSenha autoComplete="current-password" required value={senha} onChange={(e) => setSenha(e.target.value)} />
        </Campo>
        <Botao type="submit" carregando={enviando} className="w-full">
          Entrar
        </Botao>
        <Link href="/" className="block text-center text-sm text-slate-500 hover:text-slate-800">
          ← Entrar como aluno
        </Link>
        <p className="text-center text-[11px] text-slate-400">versão {process.env.NEXT_PUBLIC_VERSAO}</p>
      </form>
    </main>
  );
}
