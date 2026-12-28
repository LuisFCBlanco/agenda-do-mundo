# Tarefa mundo

Arquivo por região do mundo: `textos/<região>/regional.json`, para as sete regiões (`america-latina`, `america-do-norte`, `europa`, `oriente-medio`, `africa`, `asia`, `oceania`). As cidades de fora do Brasil de cada região estão em `config.json` (campo `macro`).

Feriados oficiais de cada país já entram sozinhos (área Feriados, calculada). Esta tarefa cobre o que a biblioteca de feriados não sabe: a cultura viva de cada região e o que acontece no campo e na feira de lá.

As sete regiões de uma vez não cabem no teto, então elas se revezam pelo número da semana (`date +%V`): **ímpar**, `oriente-medio`, `africa`, `asia` e `oceania`; **par**, `america-latina`, `america-do-norte` e `europa`. Como cada região volta a cada duas semanas, a janela aqui é de **16 dias**, e não os 8 do procedimento.

Ordem de prioridade (se o teto chegar, pare aqui e deixe o resto para a semana seguinte):

| ordem | área | quanto | o quê |
|---|---|---|---|
| 1 | cultura | 3 a 5 por região | Festas populares e religiosas, festivais, folguedos e datas que a região guarda, com data confirmada nesta janela, de preferência nas cidades da lista. Diga a cidade ou o país no título. Não repita feriado oficial que a área Feriados já traz, a menos que o texto conte o que as pessoas fazem nele. Fonte: organizador, prefeitura, ministério da cultura do país ou UNESCO. |
| 2 | campo | 2 a 4 por região | O que se planta, colhe e chega à feira nesta época, lembrando que o hemisfério muda a estação (dezembro é verão na Oceania e no sul da América Latina, inverno na Europa). Número só com fonte (FAO, USDA, Eurostat, ministério da agricultura do país). |
| 3 | avifauna, botanica, entomologia | 1 a 2 por região, quando houver fonte | Migração, florada ou revoada típica da época na região. |

Escreva sem supor que o leitor está no Brasil e sem comparar tudo com o Brasil. A `hora` continua em horário de Brasília (regras gerais); quando o evento tiver hora local, converta e diga a hora local no texto.
