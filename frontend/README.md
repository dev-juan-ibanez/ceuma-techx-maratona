# Frontend: Maratona Python

Next.js 16 (App Router). Veja o [README principal](../README.md).

```bash
npm install
npm run dev        # http://localhost:3000 — repassa /api/* para BACKEND_URL (padrão http://127.0.0.1:8000)
npm run build      # produção (output standalone, usado pelo Dockerfile)
```

- `/`: entrada do aluno (código da sala e cadastro)
- `/prova`: prova (Monaco, terminal, anti-cheat)
- `/professor/login` e `/professor`: painel do professor
