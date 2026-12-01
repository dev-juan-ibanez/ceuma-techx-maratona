/* Executa Python NO NAVEGADOR (Pyodide), usado SÓ quando o aluno está sem internet.
 * Roda num Web Worker: um loop infinito não trava a página — a página encerra o worker (TLE).
 * O resultado é só um teste local; o veredito oficial é sempre o do servidor.
 */
let pyodide = null;

const EXECUTOR = `
import sys, io, traceback

class _Limitado(io.StringIO):
    def __init__(self, limite):
        super().__init__()
        self._limite = limite
    def write(self, s):
        if self.tell() + len(s) > self._limite:
            raise OverflowError("__LIMITE_DE_SAIDA__")
        return super().write(s)

def _rodar(codigo, entrada, limite):
    out, err = _Limitado(limite), _Limitado(64 * 1024)
    antigos = sys.stdin, sys.stdout, sys.stderr
    sys.stdin, sys.stdout, sys.stderr = io.StringIO(entrada), out, err
    status = "ok"
    try:
        exec(compile(codigo, "main.py", "exec"), {"__name__": "__main__"})
    except SystemExit as e:
        if e.code not in (None, 0):
            status = "re"
    except SyntaxError:
        traceback.print_exc(limit=0)
        status = "ce"
    except OverflowError as e:
        if "__LIMITE_DE_SAIDA__" in str(e):
            status = "ole"
        else:
            traceback.print_exc()
            status = "re"
    except MemoryError:
        status = "mle"
    except BaseException:
        try:
            traceback.print_exc()
        except Exception:
            pass
        status = "re"
    finally:
        sys.stdin, sys.stdout, sys.stderr = antigos
    return status, out.getvalue(), err.getvalue()
`;

self.onmessage = async ({ data }) => {
  try {
    if (data.tipo === "iniciar") {
      if (!pyodide) {
        importScripts(`/pyodide/${data.versao}/pyodide.js`);
        pyodide = await self.loadPyodide({ indexURL: `/pyodide/${data.versao}/` });
        pyodide.runPython(EXECUTOR);
      }
      self.postMessage({ tipo: "pronto" });
      return;
    }
    if (data.tipo === "executar") {
      const rodar = pyodide.globals.get("_rodar");
      for (let i = 0; i < data.entradas.length; i++) {
        const inicio = performance.now();
        const r = rodar(data.codigo, data.entradas[i], data.limiteSaida);
        const [status, stdout, stderr] = r.toJs();
        r.destroy();
        self.postMessage({ tipo: "caso", indice: i, status, stdout, stderr, tempo_ms: Math.round(performance.now() - inicio) });
      }
      rodar.destroy();
      self.postMessage({ tipo: "fim" });
    }
  } catch (erro) {
    self.postMessage({ tipo: "erro", mensagem: String(erro && erro.message ? erro.message : erro) });
  }
};
