# Changelog

As versões seguem o [versionamento semântico](https://semver.org/lang/pt-BR/). A versão fica em `frontend/package.json` e em `backend/app/core/versao.py`.

## 1.1.0 (10/12/2026)

### Novidades
- **Nota do professor:** professor ou monitor lança a nota (0 a 10) e uma observação na janela de envios do aluno. O painel ganhou a coluna **Nota prof.** ao lado da **Nota auto.**
- **Envios pelo nome do aluno:** no Ao vivo, clicar no nome abre os envios, cada tentativa com o código, e a avaliação.
- **Encerrar prova com justificativa:** encerrar a prova de um aluno, como já acontecia ao bloquear, exige um motivo. O aluno vê esse motivo.
- **Zerar a nota por falta grave:** opção na janela de justificativa ao bloquear ou encerrar.
- **Planilha personalizada:** é possível escolher as colunas e a ordem da exportação, com atalhos como "nome, RA e nota do professor".
- **Local da prova:** a sala pode exigir que o aluno esteja dentro de um raio (padrão 100 m) de um ponto. A conferência é feita no servidor na entrada e na reentrada.
- **Tela final do aluno:** mostra as questões que ele acertou em vez da nota, com o aviso de que o professor fará a revisão e a pontuação manual.
- **Versão visível** no menu do usuário, no login da equipe e em `/api/health`.

### Correções
- Com a maratona encerrada, quem não entregou não aparece mais como "Fazendo a prova". A situação passa a ser "Encerrada no fim do tempo", "Bloqueado até o fim" ou "Encerrada pela equipe", no painel, no CSV e no PDF.

### Mudanças
- O CSV de notas finais tem as colunas "Nota automática", "Nota do professor", "Observação do professor", "Penalidade" e "Situação". O PDF mostra a nota do professor.
- `POST /professor/salas/{id}/alunos/{aluno}/encerrar` agora exige `{"motivo": "..."}` e aceita `"zerar": true`. `bloquear` também aceita `zerar`.
- `Permissions-Policy` libera `geolocation=(self)`.
- Migração `c4d2e8f1b6a3`: colunas de nota do professor, motivo e zerado em `alunos`, e de local da prova em `salas`. Ela roda sozinha ao subir a API.

## 1.0.0

Primeira versão usada em sala: maratona com entrada por código e senha, juiz em containers Docker, anti-cheat, modo offline, papéis (admin, professor, monitor), auditoria, banco de questões públicas e privadas, relatórios CSV e PDF.
