# Maratona Python

Plataforma de maratona de programação em Python. A prova tem interface no estilo Beecrowd, a entrada na sala é por código (estilo Kahoot), o código dos alunos roda isolado em containers Docker e há anti-cheat no navegador.

| Camada | Tecnologia |
|---|---|
| Frontend | Next.js 16 (App Router, Cache Components) + Tailwind 4 + Monaco Editor |
| API | FastAPI + SQLAlchemy 2 + Alembic + Pydantic v2 |
| Banco | PostgreSQL (produção) / SQLite (desenvolvimento) |
| Juiz | Serviço separado que usa `docker-py` para criar containers `python:3.11-alpine` endurecidos |
| Entrada | nginx (proxy reverso, a única porta pública) |

**Versão atual: 1.5.0** (veja o [CHANGELOG](CHANGELOG.md)). Ela aparece no menu do usuário, na tela de login da equipe e em `GET /api/health`. Ao lançar uma versão, atualize `frontend/package.json` e `backend/app/core/versao.py` juntos (um teste confere que são iguais).

---

## Arquitetura

```
internet ──► nginx ──► web (Next.js) ──► api (FastAPI) ──► db (PostgreSQL)
             :80        /api/* rewrite      │
                                            └──► judge ──► docker.sock ──► container descartável por envio
                                                 (rede interna + JUDGE_TOKEN)   (sem rede, rootfs read-only, nobody)
```

- **O navegador fala só com o Next.js.** O Next repassa `/api/*` para o FastAPI, então não há CORS e a API não fica exposta na internet.
- **A API não tem acesso ao Docker.** Só o serviço `judge` monta o `docker.sock`. Ele roda numa rede interna e só aceita chamadas com `X-Judge-Token`. Se a API for comprometida, o atacante não ganha o Docker do host.
- **O nginx sobrescreve o `X-Forwarded-For`.** Isso foi testado: o Next.js repassa o valor enviado pelo cliente sem acrescentar o IP real. Sem o nginx, o rate limit por IP poderia ser burlado com um cabeçalho forjado.

```
app-maratona-python/
├── docker-compose.yml          # pilha de produção (nginx, web, api, judge, db)
├── deploy/nginx/               # proxy reverso
├── backend/
│   ├── app/
│   │   ├── main.py             # API (usa juiz local ou remoto)
│   │   ├── core/               # config, segurança (Argon2id/JWT), rate limit
│   │   ├── models/             # ORM
│   │   ├── schemas/            # DTOs
│   │   ├── api/routes/         # auth.py, aluno.py, professor.py
│   │   ├── judge/
│   │   │   ├── sandbox.py      # cliente Docker (cria, limita, executa e destrói o container)
│   │   │   ├── server.py       # serviço do juiz (único com docker.sock)
│   │   │   ├── remote.py       # cliente do juiz usado pela API
│   │   │   ├── service.py      # vereditos (AC/WA/PE/CE/RE/TLE/MLE/OLE)
│   │   │   └── comparator.py   # comparação estilo Beecrowd
│   │   └── reports.py          # placar ICPC, CSV e PDF
│   ├── migrations/             # Alembic
│   ├── sandbox-image/          # imagem do sandbox + runner.py (PID 1 no container)
│   ├── scripts/                # init_db.py (migra + demo), criar_professor.py
│   └── tests/                  # 124 testes: API, IDOR, papéis, auditoria, envio final, offline, ataques ao sandbox
└── frontend/src/
    ├── app/
    │   ├── page.tsx            # entrada do aluno (código → cadastro)
    │   ├── prova/page.tsx      # prova: 2 colunas, Monaco, terminal, anti-cheat
    │   └── professor/          # login + painel (salas, questões, alunos ao vivo, placar, relatórios)
    ├── components/aluno/       # useAntiCheat, Problema, Terminal
    └── lib/                    # cliente da API, tipos, formatação
```

### Modelo de dados

```
Professor 1──N Sala 1──N SalaQuestao N──1 Questao 1──N CasoTeste
                 │                          ▲
               Aluno 1──N Submissao N───────┘
                 └──N Infracao

Professor (equipe) 1──N RegistroAuditoria N──1 Sala   (chaves opcionais: o registro sobrevive à exclusão)
```

Regras garantidas no banco:
- código da sala único;
- `(sala, RA)` único;
- `(aluno, questão, tentativa)` único, para que dois envios simultâneos não furem o limite;
- CHECKs nos limites de tempo, memória e duração.

---

## Funcionalidades

**Papéis da equipe** (login em `/professor/login`; alunos não têm conta)

| Papel | O que faz |
|---|---|
| **Admin** | Tudo o que o professor faz, em **todas** as salas e questões, mais a tela **Usuários**: criar contas (com senha temporária mostrada uma única vez), mudar papel, desativar/reativar, excluir (só quem não é dono de nenhuma sala ou questão), redefinir senha e vincular monitores a professores. E a **Auditoria**, com tudo o que a equipe fez: só o admin a vê. |
| **Professor** | Cria e conduz as **próprias** maratonas e questões. |
| **Monitor** | Ajuda os professores a que está **vinculado**: vê o painel ao vivo, atende alunos (liberar, bloquear, reentrada), cria e edita questões e salas, baixa relatórios. **Não exclui** salas nem questões. |

- O papel é lido do banco **a cada requisição**: mudar o papel ou desativar alguém vale na hora, mesmo com o login aberto.
- O sistema nunca fica sem nenhum admin ativo, e um admin não pode rebaixar nem desativar a si mesmo.
- Ao criar uma sala ou questão, o admin (e o monitor de vários professores) escolhe o **professor responsável**. O monitor de um único professor cria automaticamente em nome dele.
- **Senha esquecida:** quem resolve é o admin. Na tela **Usuários**, ele clica em **Redefinir senha**; o sistema gera uma senha temporária, mostrada uma única vez, e o usuário a troca em **Configurações** depois de entrar. É uma escolha de projeto: não há "esqueci minha senha" por e-mail, então o sistema não depende de servidor de e-mail, e ninguém recupera uma conta sem passar pelo admin. A troca fica registrada na auditoria.
- **Menu do usuário** (canto superior direito: ícone, nome e seta): **Perfil** (nome, e-mail, papel, o que o papel permite e, para monitores, quem auxilia), **Configurações** (mudar nome, e-mail de login e senha; trocar o e-mail pede a senha atual) e **Sair**. O papel só muda pelo admin.
- **Confirmações:** toda ação que não pode ser desfeita abre uma janela com **Cancelar** e **Confirmar**: excluir sala, questão ou usuário; encerrar ou reabrir a prova; gerar nova senha da sala; redefinir senha; desativar usuário; mudar papel; sair de uma questão com alterações não salvas; "Não sou eu" na entrada do aluno. O sistema não usa as caixas nativas do navegador (`alert`/`confirm`).
- **Monitor sem vínculo:** um monitor recém-criado não vê nenhuma sala nem questão até o admin vinculá-lo a um professor. Também é intencional (o monitor começa sem acesso e ganha só o necessário). Ao criar um monitor, a tela já abre a janela de vínculos.
- **Primeiro admin em produção:** `docker compose exec api python -m scripts.criar_professor --admin`. Depois, os demais usuários são criados pela tela **Usuários**.
- Demo (com `SEED_DEMO=true`): `admin@demo.local`, `prof@demo.local` e `monitor@demo.local` (vinculado ao professor demo), todos com a senha `troque-esta-senha`.

**Aluno**
- Entra com **código + senha** da sala (ambos com 6 caracteres) e se cadastra: nome, **RA (exatamente 6 números)**, período (1º ao 10º, numa lista), faixa e curso. **Faixa:** escolhe exatamente uma entre branca, amarela e azul; quem também é faixa preta marca "Também sou faixa preta" (aparece como "Azul + Preta" no painel e nos relatórios). O curso é escolhido numa lista que o professor define por sala; o padrão é ADS, Engenharia de Software e Engenharia da Computação.
- **Maratona agendada:** antes do horário, o aluno vê o dia e a hora em que a entrada abre (30 min antes do início). Na sala de espera há uma contagem regressiva, e a prova abre sozinha.
- **Tour guiado** só na primeira entrada (14 passos, destacando cada parte da tela). Pode ser revisto pelo botão **?**. Quem **recarrega a página**, volta de uma **infração** ou de um **bloqueio** não vê de novo boas-vindas, regras nem tutorial: só o botão "Continuar prova em tela cheia" (o navegador exige um clique para voltar à tela cheia). A questão 1 é de aquecimento e explica o sistema no próprio enunciado.
- **Questões embaralhadas** (opção da sala, ligada por padrão nas salas novas): a 1ª, de aquecimento, é sempre a primeira; as demais aparecem numa ordem diferente para cada aluno, sempre a mesma para ele (recarregar ou trocar de computador não muda). A opção não pode ser trocada depois que alunos entraram. O aluno vê 1, 2, 3… na ordem dele; o professor, o placar e os relatórios usam a numeração da sala.
- Questões numeradas **1, 2, 3…** O aluno navega livremente, em qualquer ordem, pelas abas ou pelos links "← Questão 2 / Questão 4 →". O terminal e o rascunho do código ficam guardados por questão.
- **Testes abertos e fechados:** os abertos são os exemplos, que o aluno vê. Os fechados são internos do juiz e o aluno não os vê. **Executar** é ilimitado (com rate limit de 2 s) e roda os testes abertos ou uma entrada própria. **Enviar** é oficial, limitado a N tentativas, pede confirmação e roda **todos** os testes, abertos e fechados.
- **Comparação da saída:** espaços no fim das linhas e linhas vazias no fim são ignorados, e **maiúsculas e minúsculas não importam** ("dobro: 4" vale como "Dobro: 4"). Espaços no meio, pontuação e acentos contam. Quando só o espaçamento difere, o resultado é Presentation Error.
- **Acerto parcial:** se o envio passa em parte dos testes, incluindo **ao menos 1 fechado**, a questão conta como **acertada com o percentual** (3 de 5 = 60%). O aluno vê "✓ Acertou 60% dos testes", em vez do erro, e pode reenviar com as tentativas que sobraram para chegar a 100%; vale o melhor envio. Acertar só o exemplo visível não conta. Para não travar o juiz, depois de 2 estouros de tempo os testes restantes não rodam e contam como não aprovados.
- Na barra do editor, ao lado do Enviar: **"Próxima →"** quando a questão está resolvida (ou sem envios), e **"Pular →"** quando ainda está aberta. Os dois levam à próxima questão não resolvida. A questão pulada continua aberta e o aluno volta a ela pelas abas. Depois de um Accepted, o resultado também mostra **"Próxima questão (N) →"**.
- **Fim da prova para o aluno**, com tela de resultado (**questões que ele acertou**, como "3 de 5", e a situação de cada questão; a nota não aparece, e um aviso diz que o professor responsável fará a revisão dos códigos e a pontuação manual), quem foi encerrado pela equipe vê também o motivo, saída da tela cheia liberada e botão "Sair da sala":
  - o **tempo acaba**;
  - ele **resolve tudo**, ou não restam tentativas em nenhuma questão (a prova é entregue automaticamente);
  - ele **entrega antes** pelo botão "Entregar". Ao entregar, só vale o que já foi enviado; a janela de confirmação avisa isso.
- **Envio final automático (não entregou):** quando o tempo acaba, **todos** que não entregaram (inclusive quem ficou bloqueado até o fim sem ninguém liberar) têm o **último código de cada questão não resolvida** enviado automaticamente, usando uma das tentativas que sobraram. Ao zerar o tempo, o navegador salva o código de todas as questões de uma vez, e cerca de 2 minutos depois do fim o servidor julga. Não é enviado: editor vazio ou só com comentários, código igual ao último envio, questão já aceita ou sem tentativas. No painel e no CSV o envio aparece como **automático**, e conta na nota normalmente.
  - **Sem internet no fim:** o servidor não usa o rascunho dele, que está desatualizado. O próprio computador do aluno guarda o envio final na fila offline, e ele chega pela sincronização ou pelo **arquivo do pendrive**.
- **Nota final de 0 a 10**, só em passos de 0,5 e **arredondada para cima** (9,3 → 9,5; 9,6 → 10). As questões valem o mesmo, e cada uma conta pelo **percentual do melhor envio**: nota = soma dos percentuais ÷ total × 10 (100% + 60% em 2 questões → 8,0).
- **Questão de aquecimento** (opção da sala, ligada por padrão nas salas novas): a 1ª questão serve para o aluno aprender a usar o sistema e **não entra na nota nem nas resolvidas** (com 10 questões, a conta é sobre 9). Também não penaliza no placar nem segura a prova aberta: quem resolve todas as que valem termina. O aluno vê "aquecimento · não vale nota" no enunciado, e o placar marca a coluna como "aquec.".

**Sessão do aluno (saiu sem querer)**
- A sessão fica no navegador (`localStorage`). Se o aluno fechar a aba, recarregar a página, cair na home ou o navegador travar, ele volta **sem novo cadastro**: a home mostra "Continuar como Maria" e a prova reabre com o progresso, os rascunhos (por aluno) e sem repetir o tutorial.
- F5 e Ctrl+R ficam bloqueados durante a prova. Se o aluno sair da página mesmo assim, a infração é registrada (com `keepalive`) e ele retoma ao voltar.
- **Computador compartilhado:** "Não sou eu" esquece a sessão só naquele navegador, e "Sair da sala" apaga tudo dele.
- **Impostores:** o RA é único por sala. Quem digita código, senha, nome e RA idênticos aos de um colega já cadastrado é barrado (testado com 50 alunos e 50 impostores simultâneos, e com 8 cadastros do mesmo RA ao mesmo tempo).
- **Trocou de computador:** o professor gera no painel um **código de reentrada de uso único** (15 min), que entrega pessoalmente. Ao usar o código, o computador antigo é desconectado. Cinco erros invalidam o código.

**Queda de internet (modo offline, inspirado na urna eletrônica)**
- **Queda curta:** aparece o aviso "Sem internet". O aluno continua programando e o **Enviar** guarda o envio numa fila local (⏳ na aba). Quando a conexão volta, a fila é **sincronizada sozinha** e julgada pelo servidor. O Executar fica indisponível offline, porque quem roda o código é o servidor. Uma infração cometida offline vai para a fila e o aluno pode retomar localmente.
- **Sem internet até o fim:** o navegador trava a edição e oferece **"Gerar arquivo para o professor (pendrive)"**. Esse arquivo só é oferecido quando o computador está realmente sem conexão e há algo guardado. Um **professor ou monitor** copia o arquivo naquele computador e depois, de qualquer máquina, importa na aba **"Importar pendrive"** da sala, **mesmo com a maratona já encerrada**: o arquivo é julgado e atualiza placar e nota. Cada envio fica marcado com a origem: `online`, `offline`, `pendrive` ou `automático`.
- **Integridade do arquivo:**
  - assinatura **HMAC-SHA256** com uma chave exclusiva do aluno;
  - eventos **encadeados por hash** (ninguém remove, reordena ou insere envios);
  - **âncora de tempo assinada pelo servidor** (o envio é posterior ao último contato com o servidor);
  - envios feitos **depois do fim da prova** são rejeitados;
  - importar o mesmo arquivo de novo **não duplica** nada, e o limite de tentativas soma envios online e offline.
- **Limitação:** a chave fica no navegador do aluno. Ela impede que alguém adultere o arquivo ou o forje em nome de outro aluno. A garantia de que o próprio aluno não programou depois do fim vem de o professor recolher o pendrive na hora; por isso a origem fica registrada para auditoria.
- **Reabrir a prova sem internet:** um *service worker* guarda a página da prova, o JavaScript e o editor, e o navegador guarda a última cópia da prova. Se o aluno recarregar ou reabrir a página offline, a prova volta. Isso só funciona em HTTPS ou localhost, por limitação do navegador; sem o service worker, a fila offline continua funcionando, desde que a janela fique aberta.
- **Executar sem internet:** o código roda **no próprio navegador** (Pyodide, Python em WebAssembly, num Web Worker com limite de tempo e de saída), com o mesmo comparador do juiz: Accepted, WA, PE, CE, RE e TLE. Para não pesar:
  - com internet, o motor **nunca** é carregado;
  - os arquivos (cerca de 5,7 MB comprimidos) são baixados **uma vez**, em segundo plano e com prioridade baixa, com início sorteado entre 15 e 60 s após o começo da prova, para espalhar a turma;
  - o motor só liga quando o aluno, offline, clica em Executar (cerca de 1,3 s na primeira vez e 70 ms nas seguintes).
  
  O resultado sai marcado como "executado no seu computador"; o veredito oficial continua sendo o do servidor. Se a internet cair antes de o download terminar, o Executar avisa, e o Enviar continua guardando os envios.
- **Editor sem CDN:** o Monaco é servido pelo próprio servidor (`public/monaco`, copiado no build), então funciona em laboratório com firewall e quando a internet externa cai.
- A verificação mora em `backend/app/core/offline.py` e a geração em `frontend/src/lib/offline.ts`. A geração usa `@noble/hashes`, que funciona mesmo acessando por `http://IP`, onde o navegador desativa o `crypto.subtle`.

**Rascunhos**
- **Questão:** "Salvar rascunho" guarda a questão mesmo incompleta. Ela aparece com o selo *Rascunho*, não pode entrar numa sala e só é validada por completo ao **Publicar**.
- **Maratona:** criada como rascunho, fica invisível para os alunos (código e senha não funcionam). "Publicar" exige ao menos uma questão e nenhuma questão em rascunho; "Iniciar agora" também publica. Duplicar uma maratona cria a cópia como rascunho.
- **Código do aluno:** botão **💾 Salvar** e **Ctrl+S** guardam o código no **servidor**, sem gastar tentativa. Há também salvamento automático a cada 30 s e ao trocar de questão, só quando houve alteração. Ao trocar de computador (reentrada), o código volta; vale a versão mais recente entre a do navegador e a do servidor.

**Anti-cheat** ([useAntiCheat.ts](frontend/src/components/aluno/useAntiCheat.ts))
- **Esc pergunta antes:** na tela cheia, Esc abre "Deseja sair da tela cheia?" (**Sim, sair** / **Cancelar**), para um Esc sem querer não pausar a prova. Funciona no Chrome e no Edge (Keyboard Lock API). Segurar o Esc por 2 s ainda sai, por regra do navegador; no Firefox e no Safari, o Esc sai direto.
- Pausa a prova e registra a infração quando o aluno: troca de aba (Visibility API), sai da tela cheia (Fullscreen API), muda de janela, tenta abrir o DevTools (F12, Ctrl+Shift+I…), **tira print da tela** ou **cola código vindo de fora da prova**.
- **Colar:** copiar e colar **dentro da prova** é livre, inclusive levar o próprio código de uma questão para outra. Só conta como infração colar um trecho (40+ caracteres) que não foi copiado na própria prova.
- **Captura de tela:** detecta a tecla Print Screen, o Win+Shift+S (Ferramenta de Captura do Windows) e, no Mac, o Cmd+Shift+3/4/5. O sistema "engole" o número e, com a mira ou a barra de captura na tela, nem o soltar das teclas chega à página; por isso conta como captura: Cmd+Shift soltos sem outra tecla, segurados por mais de 1,2 s, a janela perdendo o foco com eles apertados ou soltos fora da página. Cmd+Shift+Z e outros atalhos do editor não contam. O registro sai como "provável". Ao detectar, tenta trocar a imagem da área de transferência por um aviso.
- Também bloqueia o menu de contexto e avisa antes de sair da página.
- Configurável por sala:
  - bloqueio automático após N infrações;
  - **"só o professor despausa"**: o servidor recusa a retomada feita pelo aluno, porque não tem como confirmar que o navegador voltou à tela cheia.
- Limitação: nada que roda no navegador é garantido. O anti-cheat dissuade e deixa um registro auditável; não é uma prova técnica de fraude.

**Tipos de sala** (escolhidos ao criar; não mudam depois que alguém entra)

| Tipo | Quem participa | Regras |
|---|---|---|
| **Maratona individual** | 1 aluno por computador | Placar ICPC, penalidade por erro, anti-cheat. Duração de até 24 h (vale também para a maratona em equipe) |
| **Maratona em equipe** | 1 computador por equipe | Quem cadastra informa o nome da equipe e os membros (nome, RA, curso e período de cada um), dentro do mínimo e do máximo definidos na sala (padrão 2 a 3). O RA é único na sala. Envios, infrações e nota são da equipe; qualquer membro pode reabrir a prova com o código de reentrada |
| **Classe** | 1 aluno | Atividades com começo e fim, que podem ficar **abertas por dias, semanas ou meses** (até 180 dias: na criação você escolhe a data de término, com atalhos de 1 semana e 1 mês). **Sem penalidade, sem classificação e sem anti-cheat** (não exige tela cheia, e trocar de aba não pausa). No painel, a aba Placar vira **Progresso** e a aba Infrações some |

Nas exportações (CSV de notas e planilha personalizada) da maratona em equipe sai **uma linha por membro**, com a nota da equipe e a coluna *Equipe*, para lançar a nota de cada RA. Em todos os tipos, o aluno vê no fim as questões que acertou, e a nota que vale é a do professor.

**Professor**
- **Nível e temas** em cada questão: fácil, médio ou difícil, e até 10 temas (ex.: "laços", "condicionais"), digitados como etiquetas, com sugestões dos temas já usados. As de demonstração já vêm classificadas.
- **Questões públicas ou privadas:** por padrão a questão é **pública**: todos os professores e monitores a veem, usam nas salas e podem modificá-la (a auditoria registra quem editou a questão de outro). Marcando **🔒 Questão privada**, só o responsável (e seus monitores e o admin) a vê. Excluir e mudar a privacidade continuam só com o responsável. Uma questão que já está numa sala continua lá mesmo que o dono a torne privada depois.
- **Banco de questões** com busca (título ou tema), filtros por nível, tema, situação (publicadas ou rascunhos) e responsável, ordenação (criação, título, nível), **Limpar filtros** e paginação (15 por página; só aparece quando há mais de uma página). Clicar num tema da lista filtra por ele.
- **Usuários** (admin): busca por nome ou e-mail, filtros por papel e situação, ordenação, Limpar filtros, paginação e exclusão em massa (só de quem não é dono de salas ou questões).
- Banco de questões com Markdown, testes abertos (exemplos) e fechados (ocultos), limites, e botão **"validar com solução de referência"**, que roda no mesmo sandbox dos alunos.
- Salas:
  - **código e senha** de 6 caracteres sem ambiguidades (sem 0/O, 1/I/L); a senha pode ser ocultada ou trocada a qualquer momento;
  - **agendamento**: data e hora de início, duração e cursos aceitos;
  - tela de **projeção** para a turma, com o código e a senha em cartões claros e bem visíveis;
  - botões para **copiar** o código, a senha e um **convite pronto** (nome, endereço, código, senha e horário) para colar no WhatsApp, e-mail ou Teams;
  - iniciar e encerrar agora;
  - **excluir**: o **admin** exclui qualquer sala, inclusive com alunos (a confirmação avisa que cadastros, envios e notas serão apagados e sugere baixar os relatórios antes); o **professor** só exclui salas em **rascunho**; o **monitor** não exclui;
  - montagem da prova com ordem A, B, C….
- **Excluir pela lista:** cada cartão tem "Excluir" (admin: qualquer sala; professor: só rascunho). O admin também tem **"Selecionar para excluir"**: marca salas (ou todas as filtradas) e exclui de uma vez, com uma única confirmação que soma os alunos afetados.
- **Lista de salas** paginada (12 por página), com busca por nome ou código, filtro por situação (em andamento, agendada, rascunho, encerrada, inativa, com a contagem de cada uma), filtro por responsável (admin e monitor) e ordenação por situação, data de criação, nome ou data de início. A escolha fica lembrada no navegador, e **Limpar filtros** volta tudo ao padrão.
- **Nova sala** em página própria: regras, cursos e, logo abaixo, a **escolha das questões** (banco à direita com busca; ordem à esquerda, com subir, descer e tirar). Opção de **começar a partir de uma sala já feita** (modelo): copia regras, cursos e questões; data, código e senha são novos. Publicar exige ao menos uma questão (ou salve como rascunho).
- **Duplicar maratona** (mesma prova para outra turma, com novo código e nova senha).
- **Depois que a maratona é encerrada**, as ações sobre os alunos (liberar, bloquear, desbloquear, reentrada, encerrar prova) ficam bloqueadas na tela e no servidor; reabrir a prova libera de novo.
- **Ao vivo:** alunos online, pausados e bloqueados, com as ações liberar, bloquear, desbloquear, **reentrada** (para quem fechou o navegador; uso único, invalida o token antigo) e **Encerrar prova** (termina a prova só daquele aluno: exige **justificativa**, o último código salvo de cada questão é enviado na hora e o aluno vê o resultado e o motivo).
- **Zerar a nota (falta grave):** ao bloquear ou encerrar a prova de um aluno, a janela da justificativa tem a opção **"Falta grave: zerar a nota"**. A nota do professor vira 0, com o selo *zerado* no painel e o motivo na observação; tudo vai para a auditoria. Dar depois uma nota maior que 0 desfaz o zerado.
- **Situação no fim da maratona:** com a sala encerrada, ninguém fica como "Fazendo a prova": quem não entregou aparece como **Encerrada no fim do tempo**, quem ficou bloqueado como **Bloqueado até o fim**, e quem foi encerrado pela equipe como **Encerrada pela equipe** (com o motivo). O mesmo vale no CSV e no PDF.
- **Local da prova (opcional):** na criação ou na Configuração da sala, marque "Só aceitar alunos que estejam no local da prova", clique em **📍 Usar minha localização atual** (ou digite latitude e longitude) e defina o raio (padrão 100 m, de 20 m a 5 km) e uma descrição, como "Ceuma Renascença, São Luís - MA". O aluno precisa permitir a localização ao entrar; quem está fora do raio é recusado com a distância ("cerca de 4,2 km"). A conferência é feita no servidor, na entrada e na reentrada, e tolera a imprecisão informada pelo navegador até 150 m; leituras com imprecisão acima de 1 km são recusadas.
- **Infrações e bloqueio:**
  - sem limite definido, toda infração (sair da tela cheia, trocar de aba etc.) **conta e fica registrada**, mas o aluno sempre volta sozinho para a tela cheia e continua; nada trava;
  - com **máximo de infrações** definido na sala, ao atingir o limite o aluno é **bloqueado**. O professor ou o monitor decide: **desbloquear** (ele continua) ou **encerrar a prova dele** (envia o que ele fez). Se ninguém fizer nada, ele fica bloqueado até o fim, e no fim do tempo a prova é fechada e o último código salvo é enviado automaticamente, como para todos;
  - a opção "Só o professor despausa" faz cada pausa depender do professor (útil em provas mais rígidas);
  - **justificativa do bloqueio:** bloquear pelo painel exige uma justificativa (com sugestões prontas, como "Usando o celular durante a prova"). No bloqueio automático, o próprio sistema escreve o motivo, por exemplo "Bloqueio automático: atingiu o limite de 3 infrações (2× Captura de tela, 1× Saiu da tela cheia)". O motivo aparece na tela do aluno, no painel e na auditoria (o automático com o autor "Sistema");
  - o aluno bloqueado não vê enunciados nem envia, mas continua sabendo da situação: se o professor desbloquear, encerrar a prova dele ou encerrar a maratona, a tela dele muda sozinha em até 5 s.
- Placar estilo ICPC (20 min de penalidade por erro; Compilation Error não penaliza), lista de envios com o código e o stderr, lista de infrações.
- **Envios de um aluno pelo placar ou pelo Ao vivo:** clicar numa célula ou no nome do aluno abre uma janela com as questões à esquerda (resolvida, erros ou sem envio) e, à direita, cada tentativa da questão escolhida em ordem: status, testes aprovados, momento da prova, tempo de execução, origem, código com números de linha e o erro. No topo fica a **avaliação**.
- **Nota do professor:** a nota automática (questões aceitas) é só uma referência. Na janela de envios, o professor **ou o monitor** lança a nota do professor (0 a 10, aceita vírgula, como 7,5) e uma observação; o painel mostra a coluna **Nota prof.** ao lado da **Nota auto.**, com quem avaliou e quando. Pode ser dada durante ou depois da maratona, e cada mudança vai para a auditoria.
- **Relatórios:**
  - CSV com o histórico completo, compatível com o Excel pt-BR e protegido contra *CSV injection*;
  - CSV de **notas finais** (uma linha por aluno, com nota automática, nota do professor, observação, penalidade e situação);
  - **Planilha personalizada:** marque só as colunas que quer (nome, RA, curso, período, faixa, resolvidas, nota automática, nota do professor, observação, quem avaliou, zerado, situação, motivo, penalidade, infrações, envios) e a ordem (classificação ou nome). Atalhos prontos, como **"Lançar notas: nome, RA e nota do professor"**. A última escolha fica salva no navegador;
  - PDF com a classificação (com a nota automática e a do professor) e, por aluno, a situação, o motivo, a nota do professor e o código de cada tentativa;
  - CSV de infrações.

**Logs do sistema** (só admin, ao lado da Auditoria): o que o servidor registrou, como avisos, erros com o detalhe técnico e eventos de funcionamento (início da API, envio final automático, limpeza de envios travados). Filtros por nível e busca, atualização automática a cada 10 s. Ficam em memória os últimos 2.000 registros: ao reiniciar a API, a lista recomeça (o histórico completo continua em `docker compose logs api`). O log de cada requisição não entra, para não poluir.

**Auditoria** (quem fez o quê, quando e de onde)
- Cada ação da equipe gera um registro com **data e hora, nome e papel de quem fez, descrição, sala, IP** e, quando faz sentido, os detalhes (por exemplo, "duração: 60 → 90").
- O que é registrado:

| Área | Ações |
|---|---|
| Salas | criar, editar (só os campos que mudaram, com antes e depois), publicar, iniciar, reabrir, encerrar, gerar nova senha, duplicar, definir as questões, excluir |
| Questões | criar, editar, publicar, excluir |
| Alunos | liberar, bloquear, desbloquear, gerar código de reentrada |
| Relatórios e pendrive | cada download (CSV/PDF) e cada importação de pendrive, aceita ou rejeitada |
| Usuários (admin) | criar, mudar papel, ativar/desativar, renomear, excluir, redefinir senha, vincular monitor |
| Acesso e perfil | login, **tentativa de login recusada** (com o e-mail tentado), troca da própria senha, mudança do próprio nome/e-mail, exportação da auditoria |

- **Onde ver:**
  - aba **Histórico** de cada sala (só para o admin): o que a equipe fez naquela sala;
  - tela **Auditoria** (só admin): tudo, com filtros por pessoa, sala e tipo de ação, e exportação em CSV (protegido contra *CSV injection*). Ações sensíveis aparecem destacadas: logins recusados, bloqueios, exclusões, senhas redefinidas e pendrives rejeitados.
- **Só de inclusão:** não há tela nem rota para editar ou apagar registros, nem para o admin. Excluir uma sala ou um usuário não apaga o histórico; o nome de quem fez fica gravado no próprio registro.
- **Nunca vão para o registro:** senhas (as tentadas, as temporárias e a senha da sala) e tokens.
- Falhar ao gravar a auditoria não desfaz a ação, que já foi concluída; o erro vai para o log da API.
- As ações dos **alunos** (envios, infrações, rascunhos) já têm o próprio histórico nas abas Envios e Infrações.

---

## Segurança: resumo

| Ameaça | Defesa |
|---|---|
| Código malicioso do aluno | Container por envio: sem rede, rootfs read-only, `cap_drop=ALL`, `no-new-privileges`, limites de memória/CPU/PIDs/saída; o código roda como `nobody` e o runner como outro usuário (não dá para forjar um "Accepted") |
| Kernel compartilhado | Opcional: **gVisor** (`SANDBOX_RUNTIME=runsc`), fortemente recomendado em produção |
| API comprometida → Docker do host | O juiz é um serviço separado, com token e rede interna; a API não monta o `docker.sock` (verificado) |
| Vazamento de casos ocultos | Nunca são enviados ao navegador; em Runtime Error o aluno só vê o nome da exceção |
| Força bruta (login, código da sala) | Rate limit por IP e por e-mail; o IP vem do nginx (não forjável) |
| IDOR entre professores | Toda consulta filtra por `professor_id` (com testes) |
| Sequestro da sessão de um aluno | RA duplicado é recusado; reentrada só com liberação do professor |
| Senhas e tokens | Argon2id; JWT com algoritmo fixo; token do aluno guardado só como hash SHA-256 |
| XSS no enunciado | `react-markdown` sem HTML cru; links e imagens desativados na prova |
| CSV injection | Células que começam com `= + - @` são neutralizadas |
| Ação da equipe sem rastro | Registro de auditoria só de inclusão, com autor, papel e IP; inclui logins recusados |

---

## Como rodar

### Com Docker (um comando)

Pré-requisito: Docker em execução.

```bash
docker compose up --build -d
```

Isso sobe banco, juiz, backend, frontend e nginx. Na primeira subida, as migrações rodam, os segredos aleatórios (`JWT_SECRET` e `JUDGE_TOKEN`) são gerados e guardados em volumes, e são criados os usuários e a sala de demonstração (ver **Logins de teste**).

#### Logins de teste

> ⚠️ **Só para teste local.** Estes usuários e senhas são públicos (estão neste README). Antes do deploy de verdade, siga o passo **Produção** logo abaixo: `SEED_DEMO=false`, um admin novo com senha forte e a desativação destes usuários.

| Quem | Onde entra | E-mail | Senha |
|---|---|---|---|
| **Admin** | http://localhost:8080/professor/login | `admin@demo.local` | `troque-esta-senha` |
| **Professor** | http://localhost:8080/professor/login | `prof@demo.local` | `troque-esta-senha` |
| **Monitor** (vinculado ao Professor Demo) | http://localhost:8080/professor/login | `monitor@demo.local` | `troque-esta-senha` |
| **Aluno** | http://localhost:8080 | não tem conta: entra com o **código + senha da sala** e se cadastra (nome, RA, curso…) | |

- **Código e senha da sala demo ("Maratona Demo")** são gerados ao acaso na instalação. Para vê-los, entre como professor ou admin e abra a sala no painel, ou rode `docker compose logs api | grep Demo`.
- Para testar vários alunos, use RAs diferentes, cada um numa janela anônima ou em outro navegador. O mesmo RA não entra duas vezes ao mesmo tempo.
- Se trocar a senha de um destes usuários pela tela, a tabela acima deixa de valer para ele. O admin pode redefini-la em **Usuários**.

A sala demo tem **10 questões fáceis** (com gabaritos validados no sandbox pelos testes), começa aberta e dura 3 h. Quando ela for usada e encerrada, o próximo `up` cria uma nova sala demo, sem apagar a antiga.

```bash
docker compose logs -f api judge   # acompanhar
docker compose down                # parar (mantém dados e segredos)
docker compose down -v             # parar e APAGAR tudo (banco e segredos)
```

**Produção:** copie `.env.example` para `.env` e defina `SEED_DEMO=false` (os usuários demo têm senha conhecida), `POSTGRES_PASSWORD` e `PUBLIC_PORT`. Depois crie o primeiro admin com `docker compose exec api python -m scripts.criar_professor --admin` e os demais usuários pela tela **Usuários**. Se o banco já tiver os usuários `@demo.local`, desative-os em **Usuários** (o `SEED_DEMO=false` só impede que sejam criados de novo). Termine o HTTPS no nginx ou num balanceador à frente; HTTPS é obrigatório porque os tokens trafegam como Bearer. Para o gVisor, instale o `runsc` no host e descomente `SANDBOX_RUNTIME: runsc` no serviço `judge`.

**Produção na VPS com domínio (atrás do Traefik):** a VPS já tem um Traefik nas portas 80/443, que cuida do HTTPS e do certificado Let's Encrypt. A maratona entra atrás dele, sem porta pública própria.

1. DNS: registro **A** `techx-maratona` → IP da VPS.
2. Na VPS, na pasta do projeto: `sh deploy/gerar-env.sh techx-maratona.sentinel-tech.cloud`. O script descobre a rede, os entrypoints e o certresolver do Traefik, gera uma senha aleatória para o banco e cria o `.env` (com `COMPOSE_FILE` ligando o `docker-compose.traefik.yml`). Confira o que ele imprimiu.
3. `docker compose up --build -d` e crie o primeiro admin: `docker compose exec api python -m scripts.criar_professor --admin`.
4. Acesse `https://techx-maratona.sentinel-tech.cloud`.

Detalhes: o nginx da maratona fica preso em `127.0.0.1:8090`; o Traefik redireciona http → https e liga o HSTS; o IP real do aluno (usado no limite de tentativas e na auditoria) só é aceito quando vem da rede do Traefik (`REAL_IP_FROM`), então um aluno não consegue forjá-lo.

### Sem Docker para a aplicação (desenvolvimento com hot reload)

O Docker ainda é necessário para o sandbox.

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
docker build -t maratona-runner:py3.11 sandbox-image
cp .env.example .env               # defina JWT_SECRET
python -m scripts.init_db --demo
uvicorn app.main:app --reload      # :8000

cd ../frontend && npm install && npm run dev   # :3000
```

### Backup do banco

```bash
./deploy/backup.sh                     # gera backups/maratona_AAAA-MM-DD_HHMMSS.sql.gz (mantém os 50 últimos)
./deploy/restaurar.sh backups/xxx.sql.gz   # restaura (pede confirmação; substitui os dados atuais)
```

Durante a prova, agende o backup no cron (por exemplo, a cada 10 min): `*/10 * * * * cd /caminho/do/projeto && ./deploy/backup.sh`.

### Testes

```bash
cd backend && pytest -q    # 124 testes (os do sandbox são pulados se o Docker estiver parado)
cd frontend && npx eslint src && npx next build
```

## Desempenho (medido)

Teste de carga com 50 alunos na pilha Docker de um Mac com 8 CPUs:

| Cenário | Resultado |
|---|---|
| 50 alunos entrando ao mesmo tempo | 0,2 s, todos dentro |
| Uso normal (polling a cada 5 s + Executar) | `estado` p95 0,9 s · `executar` p95 4,2 s |
| **Rajada do fim da prova** (50 envios em 5 s, com polling ativo) | 50 de 50 julgados, nenhum perdido, duplicado ou pendente |
| **Rajada com 100 alunos** (com polling ativo) | 100 de 100 julgados, nenhum erro, pendente ou duplicado · espera p50 28 s, pior 55 s (teto do Docker Desktop) · `estado` 100% respondido |

O limite está no **Docker Desktop do Mac**, que cria no máximo cerca de 3 containers por segundo, mesmo sem a aplicação envolvida; o juiz opera perto desse teto. O número de containers simultâneos do juiz é ajustado sozinho pelo número de CPUs (`SANDBOX_MAX_CONCURRENT`, opcional); em servidor Linux a criação de containers costuma ser mais rápida. Se o juiz lotar, o envio volta para a fila **sem gastar tentativa** e o navegador reenvia sozinho.

### Robustez sob carga
- A API roda até **100 threads** com um pool de **110 conexões**: sempre mais conexões do que threads. Com o pool menor que o número de threads, 50 alunos fazendo polling durante a rajada **travavam a API** (achado do teste de carga).
- A consulta de estado, feita por cada aluno a cada 5 s, grava o "último acesso" no máximo a cada 15 s.
- O nginx encaminha `/api` **direto** para a API. O proxy do Next.js cortava requisições em 30 s, e um envio esperando na fila do juiz virava erro 500.
- **Envio idempotente:** cada clique em Enviar leva uma chave, e reenvios automáticos nunca gastam uma segunda tentativa.
- **Envios órfãos** (`pending` há mais de 5 min, por exemplo se o banco caiu no meio) são removidos a cada minuto e a tentativa é devolvida.
- **Sincronização offline:** no máximo 1 por aluno e 4 no servidor ao mesmo tempo, e a conexão do banco é liberada durante o julgamento.
- O PostgreSQL encerra transações esquecidas abertas após 60 s.
- Um teste roda **todas as migrações num PostgreSQL real** (`tests/test_migracoes_postgres.py`). Ele pegou um erro que o SQLite do desenvolvimento deixava passar.

## Limitações conhecidas

O que o sistema **não** faz (ou faz com ressalvas) hoje. Tudo aqui foi medido ou observado durante os testes.

### Desempenho e infraestrutura
- **Teto de containers do Docker Desktop (Mac):** cerca de 3 containers por segundo, mesmo com `docker run` puro. Cada Executar e cada Enviar cria um container, então:
  - até **~50 alunos** a rajada do fim da prova é confortável;
  - com **100 alunos** enviando ao mesmo tempo, nada se perde, mas a espera chega a **~55 s**.
  
  Em servidor Linux a criação de containers costuma ser bem mais rápida, mas **não foi medido** aqui.
- **Sem reaproveitamento de containers:** foi uma escolha. Reaproveitar aceleraria, mas arquivos de um aluno poderiam ficar visíveis para o próximo, o que abre espaço para cola.
- **gVisor (`SANDBOX_RUNTIME=runsc`) não foi testado**, porque não roda no macOS. É a principal camada extra recomendada para produção em Linux.
- **API em um único processo:** os limites de uso (login, código da sala, Executar), o controle de sincronizações e o semáforo do juiz ficam em memória. Para rodar vários workers ou réplicas, mova-os para o Redis (as interfaces em `app/core/ratelimit.py` são pequenas).
- **HTTPS não vem configurado.** O nginx da pilha serve HTTP na porta 8080. Em produção, coloque um certificado (no próprio nginx ou num balanceador): os tokens trafegam como Bearer, e o service worker só funciona em HTTPS ou localhost.

### Modo offline (queda de internet)
- **Python no navegador (Executar offline):** só funciona se a internet cair **depois** do download dos arquivos (cerca de 5,7 MB, que começa entre 15 e 60 s após o início da prova). Se cair antes, o Executar avisa e o Enviar continua guardando os envios.
- O Python do navegador é o **3.12 (Pyodide)**, e o juiz é o **3.11**. As diferenças são mínimas para exercícios, mas existem. O limite de memória não é aplicado localmente, e o resultado é só um teste: **o veredito oficial é sempre o do servidor**.
- **Reabrir a prova sem internet** (service worker) só funciona em **HTTPS ou localhost**. Acessando por `http://IP`, a prova offline funciona enquanto a janela ficar aberta; recarregar sem internet perde a página.
- **Arquivo do pendrive:** a assinatura impede que **outra pessoa** altere o arquivo ou o monte em nome de outro aluno. Mas a chave fica no navegador do próprio aluno, então a garantia de que **ele** não programou depois do horário vem de o professor recolher o pendrive na hora. Por isso cada envio fica marcado como `online`, `offline` ou `pendrive`, para auditoria.
- Sem internet, um aluno pausado por infração pode **retomar localmente**, mesmo no modo "só o professor despausa", para não ficar travado até o fim. A infração continua registrada e chega ao professor.

### Anti-cheat
- É **dissuasório**, não uma garantia: tudo o que roda no navegador pode ser burlado por quem controla a máquina.
- **Não detecta** celular (inclusive foto da tela), um segundo computador, cola em papel nem ferramentas fora do navegador. O DevTools só é barrado pelos atalhos de teclado.
- **Captura de tela:** programas de captura acionados pelo mouse, por outros atalhos configurados pelo usuário ou por outro computador não são vistos. No Mac a detecção é por sinais (ver Anti-cheat): quem segurar Cmd+Shift por mais de 1,2 s sem apertar outra tecla também leva a infração. Nenhum navegador consegue impedir o print do sistema: ele só é detectado e registrado. Alguns Windows abrem a Ferramenta de Captura com a tecla Print Screen; nesse caso também conta.
- **Colagem:** quem **digita** um código decorado ou lido no celular não é detectado; só colagens.
- Navegadores sem Fullscreen API (como o Safari do iPhone) fazem a prova sem tela cheia; as trocas de aba continuam sendo registradas.
- No modo normal, quem decide quando a prova volta é o navegador, depois de uma infração. Para que só o professor despause, ative **"Só o professor despausa"** na sala.

### Sessão e segurança
- **Computador compartilhado:** a sessão do aluno fica no navegador. Se ele sair sem clicar em **"Sair da sala"**, a próxima pessoa vê "Continuar como Fulano" e precisa clicar em **"Não sou eu"**. Quem tem acesso físico à máquina poderia continuar a prova do colega, mas o professor vê tudo no painel.
- O **CSP** precisa de `'unsafe-inline'` e `'unsafe-eval'` para o Next.js, o editor Monaco e o Python offline. Ele protege principalmente contra carregar scripts e enviar dados para outros domínios, não contra todo tipo de injeção. O conteúdo exibido (Markdown) já não aceita HTML.
- **Login do professor:** o token dura 8 h e "Sair" só apaga o token do navegador; não há revogação no servidor.
- **Primeiro admin:** é criado pela linha de comando (`scripts.criar_professor --admin`); os demais, pela tela **Usuários**. A senha esquecida e o monitor sem vínculo não são limitações: funcionam assim por decisão (ver **Papéis da equipe**).
- **Usuários demo (admin, professor e monitor) com senha pública:** em produção, use `SEED_DEMO=false` e troque a senha do PostgreSQL no `.env`.

### Auditoria
- O registro é "só de inclusão" **dentro do sistema**. Quem tem acesso direto ao banco (o administrador do servidor) ainda pode alterá-lo. Para uma garantia mais forte, copie os backups para outro lugar ou exporte o CSV ao fim de cada prova.
- O IP registrado é o que chega ao servidor. Num laboratório atrás de um mesmo roteador (NAT), todos os computadores aparecem com o **mesmo IP**.
- Só os **downloads** de relatórios são registrados; abrir as telas do painel (placar, envios) não é.
- Não há limpeza automática: os registros crescem sem limite (são pequenos; milhares de ações ocupam poucos MB).

### Envio final automático
- Vale o **último código salvo**. Com internet, o navegador salva tudo no instante em que o tempo zera; se esse salvamento falhar, vale o último salvamento automático (feito a cada 30 s).
- Um aluno que perdeu a conexão **menos de 45 s** antes do fim ainda é tratado como conectado: o servidor envia o último rascunho que recebeu, e o arquivo do pendrive dele, se trouxer um código diferente, gera mais um envio (se houver tentativa sobrando).
- Quem **fechou o navegador** e não voltou antes do fim conta como "sem internet": nada é enviado pelo servidor. Se a máquina ainda tiver a prova aberta, o arquivo do pendrive resolve.
- **Reabrir** a prova faz o envio final rodar de novo no novo fim (só para código que mudou).
- Salas que já tinham terminado antes desta versão não recebem envios automáticos retroativos.

### Local da prova
- A localização vem do **navegador do aluno**. Quem souber falsificá-la (extensões, DevTools, GPS falso no celular) consegue entrar de longe; é uma barreira contra quem tenta fazer a prova de casa, não uma garantia.
- Computadores de laboratório **sem Wi-Fi** costumam ter localização imprecisa (pelo IP), às vezes a quilômetros. Teste antes num computador do laboratório; se der problema, desmarque o local na Configuração da sala, que vale na hora.
- O navegador só pede a localização em **HTTPS** (ou localhost). O cabeçalho `Permissions-Policy` libera `geolocation=(self)`.

### Regras e funcionamento
- **Nota automática:** todas as questões valem o mesmo, pelo percentual do melhor envio (acerto parcial); quem não acerta nada fica com **0**; a nota é arredondada para cima em passos de 0,5.
- **Editar uma questão durante a prova** muda o julgamento na hora, porque os casos de teste não são versionados.
- **Reordenar as questões** durante a prova muda a numeração vista pelos alunos. O progresso de cada um é mantido.
- **Rascunho do código no servidor:** o salvamento automático roda a cada 30 s. Se o navegador travar e o aluno trocar de computador, os últimos segundos podem se perder (a cópia local no computador antigo continua lá).
- **Código de reentrada** vale por 15 minutos e uma única vez.
- **Celular e tablet:** a maratona (individual ou em equipe) **só abre em computador ou notebook**. A entrada é recusada na página e no servidor, que confere o User-Agent e se a tela é só de toque (pega o "modo computador" do celular). A detecção é do navegador: quem souber falsificar o User-Agent e a tela de toque ainda passa. A **Classe** aceita celular.
- **PDF:** usa fontes Latin-1. Acentos funcionam, mas emojis e caracteres de outros alfabetos viram `?`. O CSV mantém tudo.

### Testes
- Os **roteiros de navegador** (Playwright) usados nas verificações ficaram fora do repositório. Os testes versionados são os do backend (`backend/tests`, 124 testes, incluindo ataques ao sandbox e migrações no PostgreSQL).
- O Chrome sem janela usado nos testes recusa tela cheia, então ela foi **simulada**. Vale um teste manual no navegador do laboratório antes da primeira prova.
