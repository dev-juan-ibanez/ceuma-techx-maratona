"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect } from "react";

import MenuUsuario from "@/components/professor/MenuUsuario";
import { Carregando } from "@/components/ui";
import { sessao } from "@/lib/api";
import { AtualizarEquipeContext, EquipeContext, type UsuarioEquipe } from "@/lib/equipe";
import { useDados } from "@/lib/useDados";

export default function LayoutPainel({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { dados: eu, setDados: setEu } = useDados<UsuarioEquipe>("/auth/me");

  useEffect(() => {
    if (!sessao.get("professor")) router.replace("/professor/login");
  }, [router]);

  function sair() {
    sessao.limpar("professor");
    router.replace("/professor/login");
  }

  return (
    <div className="flex min-h-screen flex-col">
      <header className="bg-slate-900 text-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
          <Link href="/professor" className="font-bold">
            Maratona <span className="text-sky-400">Python</span>
          </Link>
          {/* usePathname() é dado da requisição: com Cache Components precisa de Suspense. */}
          <Suspense fallback={<nav className={CLASSE_NAV} />}>
            <Navegacao admin={eu?.papel === "admin"} />
          </Suspense>
          <div className="flex-1" />
          {eu && <MenuUsuario eu={eu} onSair={sair} />}
        </div>
      </header>
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6">
        {eu ? (
          <EquipeContext.Provider value={eu}>
            <AtualizarEquipeContext.Provider value={setEu}>{children}</AtualizarEquipeContext.Provider>
          </EquipeContext.Provider>
        ) : (
          <Carregando />
        )}
      </main>
    </div>
  );
}

// No celular o menu vai para uma segunda linha (com rolagem lateral); no desktop fica ao lado da marca.
const CLASSE_NAV = "order-last flex w-full gap-1 overflow-x-auto md:order-none md:w-auto";

function Navegacao({ admin }: { admin: boolean }) {
  const caminho = usePathname();
  const link = (href: string, rotulo: string) => {
    const ativo = href === "/professor" ? caminho === href || caminho.startsWith("/professor/salas") : caminho.startsWith(href);
    return (
      <Link
        href={href}
        className={`rounded px-3 py-1.5 text-sm font-medium whitespace-nowrap ${ativo ? "bg-slate-700 text-white" : "text-slate-300 hover:text-white"}`}
      >
        {rotulo}
      </Link>
    );
  };
  return (
    <nav className={CLASSE_NAV}>
      {link("/professor", "Salas")}
      {link("/professor/questoes", "Banco de questões")}
      {admin && link("/professor/usuarios", "Usuários")}
      {admin && link("/professor/auditoria", "Auditoria")}
      {admin && link("/professor/logs", "Logs")}
    </nav>
  );
}
