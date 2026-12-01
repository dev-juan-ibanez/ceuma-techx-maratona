import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** react-markdown não renderiza HTML cru por padrão (proteção contra XSS no enunciado). */
export default function Markdown({ children }: { children: string }) {
  return (
    <div className="markdown">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ children, href }) => (
            // Links não abrem: sair da página durante a prova conta como infração.
            <span title={href} className="text-sky-700 underline">
              {children}
            </span>
          ),
          img: () => null,
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  );
}
