"use client";

import Editor, { loader, type OnMount } from "@monaco-editor/react";
import { useEffect, useRef } from "react";

import { VERSAO_MONACO } from "@/lib/versoesMotores";

interface Props {
  valor: string;
  onChange: (v: string) => void;
  /** Chamado quando o aluno cola um trecho grande que NÃO foi copiado de dentro do próprio editor. */
  onColagemExterna?: (tamanho: number) => void;
  altura?: string;
  somenteLeitura?: boolean;
}

// Editor servido pelo próprio servidor (public/monaco, copiado no build), não por CDN.
loader.config({ paths: { vs: `/monaco/${VERSAO_MONACO}/vs` } });

const LIMITE_COLAGEM = 40; // caracteres; colagens curtas (ex.: um nome de variável) são ignoradas

// O que o aluno copiou DENTRO da prova, valendo para todas as questões (cada questão tem o seu
// editor; antes a lembrança se perdia ao trocar de questão e colar o próprio código virava infração).
const normalizar = (s: string) => s.replace(/\s+/g, "");
const copiasInternas: string[] = [];
function lembrarCopia(texto: string) {
  const t = normalizar(texto);
  if (!t) return;
  copiasInternas.push(t);
  if (copiasInternas.length > 30) copiasInternas.shift();
}
/** Colou algo que saiu da própria prova (inteiro ou um trecho do que foi copiado)? */
const veioDaProva = (texto: string) => {
  const t = normalizar(texto);
  return copiasInternas.some((c) => c === t || c.includes(t));
};

export default function EditorCodigo({ valor, onChange, onColagemExterna, altura = "100%", somenteLeitura }: Props) {
  const callbackColagem = useRef(onColagemExterna);
  useEffect(() => {
    callbackColagem.current = onColagemExterna;
  }, [onColagemExterna]);

  const aoMontar: OnMount = (editor, monaco) => {
    const registrarCopia = () => {
      const sel = editor.getSelection();
      const modelo = editor.getModel();
      if (sel && modelo) {
        // Sem seleção, o Monaco copia a linha inteira.
        lembrarCopia(sel.isEmpty() ? modelo.getLineContent(sel.startLineNumber) : modelo.getValueInRange(sel));
      }
    };
    editor.onKeyDown((e) => {
      const mod = e.ctrlKey || e.metaKey;
      if (mod && (e.keyCode === monaco.KeyCode.KeyC || e.keyCode === monaco.KeyCode.KeyX)) registrarCopia();
    });
    editor.onDidPaste((e) => {
      const texto = editor.getModel()?.getValueInRange(e.range) ?? "";
      if (texto.trim().length >= LIMITE_COLAGEM && !veioDaProva(texto)) {
        callbackColagem.current?.(texto.length);
      }
    });
    editor.focus();
  };

  return (
    <Editor
      height={altura}
      language="python"
      theme="vs-dark"
      value={valor}
      onChange={(v) => onChange(v ?? "")}
      onMount={aoMontar}
      loading={<div className="p-4 text-sm text-slate-400">Carregando editor...</div>}
      options={{
        readOnly: somenteLeitura,
        fontSize: 14,
        minimap: { enabled: false },
        scrollBeyondLastLine: false,
        tabSize: 4,
        insertSpaces: true,
        detectIndentation: false,
        automaticLayout: true,
        wordWrap: "off",
        renderWhitespace: "selection",
        // Sem sugestões "inteligentes" de outras palavras do documento: menos ajuda indevida.
        quickSuggestions: false,
        wordBasedSuggestions: "off",
        contextmenu: false,
      }}
    />
  );
}
