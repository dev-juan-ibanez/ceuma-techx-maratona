// Copia para public/ os motores que o navegador precisa, servidos pelo PRÓPRIO servidor (sem CDN):
//  - Monaco (editor)                      -> public/monaco/<versão>/vs
//  - Pyodide (Python no navegador, usado SÓ quando o aluno fica offline) -> public/pyodide/<versão>
// A versão no caminho permite cache "imutável" de 1 ano sem risco de servir arquivo velho.
import { createHash } from "node:crypto";
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";

const versao = (pkg) => JSON.parse(readFileSync(`node_modules/${pkg}/package.json`, "utf8")).version;

function copiar(origem, destinoBase, ver, arquivos) {
  if (!existsSync(origem)) {
    console.error(`${origem} não encontrado (npm install)`);
    process.exit(1);
  }
  rmSync(destinoBase, { recursive: true, force: true }); // remove versões antigas
  const destino = `${destinoBase}/${ver}`;
  mkdirSync(destino, { recursive: true });
  if (arquivos) for (const a of arquivos) cpSync(`${origem}/${a}`, `${destino}/${a}`);
  else cpSync(origem, `${destino}/vs`, { recursive: true });
  console.log("copiado:", destino);
}

copiar("node_modules/monaco-editor/min/vs", "public/monaco", versao("monaco-editor"));
writeFileSync(
  "src/lib/versoesMotores.ts",
  `// GERADO por scripts/copiar-monaco.mjs — não edite.\nexport const VERSAO_MONACO = "${versao("monaco-editor")}";\nexport const VERSAO_PYODIDE = "${versao("pyodide")}";\n` +
    // hash do worker: a URL muda quando o arquivo muda (cache "imutável" sem servir versão velha)
    `export const VERSAO_WORKER_PYTHON = "${createHash("sha256").update(readFileSync("public/python-local-worker.js")).digest("hex").slice(0, 12)}";\n`,
);
copiar("node_modules/pyodide", "public/pyodide", versao("pyodide"), [
  "pyodide.js",
  "pyodide.asm.js",
  "pyodide.asm.wasm",
  "python_stdlib.zip",
  "pyodide-lock.json",
]);
