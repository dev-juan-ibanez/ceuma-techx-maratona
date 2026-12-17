# Changelog

As versões seguem o [versionamento semântico](https://semver.org/lang/pt-BR/). A versão fica em `frontend/package.json` e em `backend/app/core/versao.py`.

## 1.5.0 (17/12/2026)

### Mudanças
- **Maratona só em computador ou notebook.** A maratona, individual ou em equipe, não aceita celular nem tablet: depois do código e da senha, o aluno vê "só em computador ou notebook" e não chega ao cadastro. O servidor também recusa a entrada e a reentrada. Ele confere o User-Agent e o aviso da página, que percebe o "modo computador" do celular: uma tela só de toque, sem mouse nem touchpad. Notebook com tela de toque passa. A **Classe** continua aceitando celular.

## 1.4.0 (17/12/2026)

### Novidades
- **Esc pergunta antes de sair da tela cheia.** Na maratona, apertar Esc abre a janela "Deseja sair da tela cheia?" com **Sim, sair** e **Cancelar**: um Esc sem querer não pausa mais a prova. Funciona no Chrome e no Edge (Keyboard Lock API); segurar o Esc por 2 s ainda sai, por regra do navegador. No Firefox e no Safari, o Esc sai direto, como antes.
- **Acerto parcial.** O envio roda **todos** os testes (antes parava no primeiro erro). Se passar em parte deles, incluindo ao menos 1 teste fechado, a questão conta como **acertada com o percentual** (ex.: 3 de 5 = 60%). O aluno vê "✓ Acertou 60% dos testes", em vez do erro, e pode reenviar para chegar a 100%; vale o melhor envio.
  - Acertar só o exemplo visível (ex.: imprimindo a saída dele) não conta.
  - A **nota automática** usa o percentual: 100% + 60% em 2 questões = 1,6 de 2 = 8,0. O placar soma os percentuais e mostra "60%" na célula. A nota do professor continua sendo a que vale.
  - Para não travar o juiz, depois de 2 estouros de tempo os testes restantes não rodam e contam como não aprovados.
- **Maiúsculas e minúsculas não importam** na comparação da saída ("dobro: 4" vale como "Dobro: 4"), no servidor e no Executar sem internet. Espaços, pontuação e acentos continuam contando.

### Mudanças
- O CSV de envios ganhou a coluna "Aproveitamento".
- Migração `e8b4c1d6f2a7`: coluna `aproveitamento` em `submissoes`. Os envios antigos aceitos valem 100%. Ela roda sozinha ao subir a API.
- A imagem do runner (`maratona-runner`) mudou: o `docker compose up --build` a reconstrói.

## 1.3.0 (17/12/2026)

### Novidades
- **Classe aberta por dias, semanas ou meses** (até 180 dias). Na criação da classe, em vez da duração em minutos, você escolhe a **data e hora de término**. Há atalhos de 1 dia, 1 semana, 2 semanas e 1 mês, e a classe nova já começa com 1 semana.
- O cronômetro mostra os dias quando falta mais de 24 h (ex.: "29 dias 23:59:10"), para o aluno e no painel. A lista de salas, o painel e o PDF mostram a duração como "30 dias".

### Mudanças
- A maratona (individual ou em equipe) continua com no máximo 24 h. Para mais tempo, o sistema orienta a usar o tipo Classe.

## 1.2.0 (10/12/2026)

### Novidades
- **Tipo da sala**, escolhido ao criar e travado depois que alguém entra:
  - **Maratona individual** (como antes);
  - **Maratona em equipe**: um computador por equipe. Quem cadastra informa o nome da equipe e os membros (nome, RA, curso e período de cada um). O professor define o mínimo e o máximo de membros (padrão 2 a 3). O RA é único na sala, e qualquer membro pode reabrir a prova da equipe com o código de reentrada;
  - **Classe**: atividades com começo e fim, individual, sem penalidade, sem classificação e sem anti-cheat (não exige tela cheia, e trocar de aba não pausa nem conta infração). O aluno vê as questões que acertou, e a nota é do professor.
- Exportações da maratona em equipe: **uma linha por membro**, com a nota da equipe e a coluna "Equipe". Assim dá para lançar a nota de cada RA.
- Selos "Em equipe" e "Classe" na lista de salas e no painel.

### Mudanças
- Na classe, a aba "Placar" vira **"Progresso"** (sem posição e sem penalidade), e a aba "Infrações" some.
- Migração `d7a3f9c2e5b1`: colunas `tipo`, `equipe_min` e `equipe_max` em `salas` e a tabela `membros_equipe`. Ela roda sozinha ao subir a API.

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
