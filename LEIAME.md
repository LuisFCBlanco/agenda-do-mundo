# Agenda do Mundo

Calendários assináveis com o que acontece no mundo ao redor de cada região: o céu, a natureza, a economia, as culturas, a saúde e a história, para 47 cidades. A pessoa escolhe as áreas no site e assina cada uma no Google Agenda, iPhone ou Outlook. Ninguém faz login e nada é gravado na agenda de ninguém.

## Como funciona

- `gerar.py` monta um `.ics` por lugar e área, um por grupo e um com tudo, dentro de `docs/feeds/`, e o `docs/catalogo.json` que o site lê. Esses arquivos não ficam no repositório: são gerados e publicados direto no site.
- O GitHub Actions (`.github/workflows/diario.yml`) roda todo dia às 5h17 e a cada mudança nos textos, e publica no GitHub Pages (fonte: GitHub Actions).
- Áreas calculadas não precisam de internet. Áreas com dados ao vivo buscam a fonte; se ela falhar, o calendário mantém os dados da geração anterior, lidos do próprio site, e a falha vira uma issue com o rótulo `falha`.
- Cada área tem um emoji, que entra no título dos eventos.

## Link pessoal (opcional)

`servico/worker.js` é um serviço pequeno para o Cloudflare Workers (plano gratuito). Com ele, a pessoa marca as áreas no site e recebe um link só dela; quando muda as marcações, o mesmo link passa a entregar o novo conjunto, sem assinar de novo e sem duplicar. No mesmo link entram a rotina da pessoa (compromissos por dia da semana, com hora e duração), os hábitos, a densidade (leve, até 3 eventos do mundo por dia; média, até 6; cheia, tudo; quando corta, ficam as áreas marcadas primeiro), o resumo da manhã (um evento por dia na hora escolhida, listando o dia) e as metas, que sugerem áreas por palavras (`/sugerir`, sem IA paga). `node servico/teste.mjs` testa tudo isso sem Cloudflare. Para ligar: criar o Worker e um KV chamado `AGENDA` (`npx wrangler kv namespace create AGENDA`, colar o id em `servico/wrangler.toml`, `npx wrangler deploy`) e pôr o endereço em `servico_url` no `config.json`. Sem ele, o site oferece tudo num calendário, um por grupo, ou área por área.

## Mudar regiões e áreas

`config.json` lista as regiões (nome, coordenadas, estado) e as áreas. Uma região nova é uma linha nova com latitude e longitude.

## Feriados municipais

Entram pela lista `feriados_municipais` da cidade em `config.json`: `"data": "MM-DD"` para data fixa ou `"pascoa+N"` para móvel (Corpus Christi é `pascoa+60`), com `nome` e `fonte`. Cidade sem a lista continua só com os nacionais e estaduais, e o evento avisa isso.

## Pauta da semana

A cada geração sai `docs/pauta-da-semana.md` (e `.json`): os assuntos com data e fonte dos próximos 8 dias (textos pesquisados, efemérides, lançamentos), por área, para servir de ponto de partida de roteiro de vídeo. O site tem o link.

## O livro de cada dia

A cada geração saem `docs/livro/AAAA-MM-DD.md` (uma página por dia, de hoje até o fim da janela), `docs/livro/index.md` e `docs/livro.json`, para a cidade em `livro.lugar` do `config.json`. Cada página abre com a Lua do dia (quanto está iluminada e em que semana do ciclo está) e a duração do dia ali e nas cidades de `livro.contraste`, e depois separa os eventos em quatro partes: o que é fixo da data, o que gira (Lua, Sol, planetas e as outras contagens), o que volta nesta época do ano e o que é só deste ano. Cada item leva a lente (humano, matéria ou cosmos) e a camada (mundo, país, região ou cidade). Nada é inventado: é o mesmo conteúdo dos calendários, reorganizado como página de livro.

O Céu da noite também traz eclipses do Sol e da Lua (com início, máximo, fim e quanto do Sol a Lua cobre em cada cidade) e os dias em que um planeta para e começa ou termina o movimento retrógrado. As Estações trazem o periélio e o afélio.

## Pontos em aberto

- Banco Central, Open-Meteo e eBird foram testados com respostas no formato documentado de cada um, não contra os servidores reais. O primeiro "Run workflow" é o teste real.
- O link "Assinar no Google" usa um formato que o Google não documenta oficialmente, mas que é amplamente usado. "Copiar link" funciona sempre.
- Em repositório público, o GitHub pode pausar tarefas agendadas depois de 60 dias sem atividade. Se chegar um e-mail avisando, basta reativar em Actions.

## Textos escritos pelo Claude

As áreas de natureza, safra, cultura regional, história, materiais, esporte, telas, energia e agro vêm de `textos/<escopo>/*.json` (`brasil` ou uma das cinco regiões), escritos por quatro tarefas agendadas do Claude que pesquisam na web. As regras estão em `tarefas/REGRAS.md`, o passo a passo em `tarefas/PROCEDIMENTO.md`, e `validar.py` confere cada arquivo antes do commit.

## Escopos

- **local** (cada cidade de `config.json`): Lua, céu, sol, estações, clima, qualidade do ar, aves do eBird, feriados, calendário védico, Ayurveda.
- **regional**: as cinco regiões do Brasil e sete do mundo (América Latina, América do Norte, Europa, Oriente Médio e Norte da África, África Subsaariana, Ásia, Oceania), pelo campo `macro` de cada cidade: natureza, safra, cultura. As do mundo seguem `tarefas/mundo.md`.
- **nacional** (`brasil`): economia, investidor, agro, energia, culturas do mundo, saúde pública, história, materiais, datas, esporte, telas.
