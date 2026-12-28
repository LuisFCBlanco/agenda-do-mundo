# Regras de escrita da Agenda do Mundo

Valem para todas as tarefas semanais que escrevem em `textos/`. O calendário é público: existe para qualquer pessoa se situar no mundo que está acontecendo ao redor dela.

## Formato

Cada arquivo é uma lista JSON. Cada item:

```json
{"area": "avifauna", "titulo": "...", "data": "AAAA-MM-DD", "hora": "HH:MM" ou null, "duracao_min": 30,
 "descricao": "...", "confianca": "sazonal" | "agenda" | "confirmar", "fonte": "...",
 "links": ["https://..."]}
```

- `hora` é a do fenômeno no mundo, em horário de Brasília (canto ao amanhecer 05:30, revoada no fim da tarde 18:00, jogo 16:00). Sem hora própria, `null`.
- `confianca`: `sazonal` para o que é típico da época e da região; `agenda` para data fixa e certa (efeméride com ano, feriado, jogo confirmado na tabela oficial), e só se você abriu nesta execução a página que confirma a data; `confirmar` para data provável que ainda pode mudar.
- `links`: o endereço completo de cada página que você abriu nesta execução para confirmar a data, o lugar, a hora e os números do texto. Nunca a página inicial do site nem um resultado de busca que você não abriu. Não aparece no calendário: serve para outra pessoa conferir em um clique. É obrigatório; sem link, o texto não passa. Não abriu nenhuma página que confirme? O item não entra.
- O gerador aplica estas regras a cada geração: texto com frase de bastidor não vai para o site, e o que faltar vira aviso na issue `falha`.
- Antes do commit, rode `python3 validar.py <arquivo>` e corrija até sair `ok`.

## Em que dia o evento entra

- **O que tem data marcada no futuro** (jogo, estreia, divulgação, lançamento, festa, efeméride) entra no dia em que acontece.
- **O que já aconteceu** (cotação fechada, descoberta publicada, decisão tomada, venda de empresa) entra no dia em que aconteceu, mesmo que seja antes de hoje, desde que nos últimos 7 dias. Nunca ponha um fato passado num dia futuro: quem abre a agenda na quinta não pode ler como novidade um número da semana retrasada.
- Fato com mais de 7 dias só entra se for o dado mais recente que existe (boletim mensal, por exemplo), e o título diz de quando é.
- **Natureza e safra** (confiança `sazonal`) continuam espalhadas pelos 8 dias à frente.

## Um fato, um dono

Cada fato aparece uma vez só para quem lê. Quando dois arquivos poderiam contar a mesma coisa:

| Fato | Fica com | Não entra em |
|---|---|---|
| Aniversário de fato histórico, de descoberta ou de invenção | `nacional.json`, área `historia` ou `materiais` | `culturas.json`, que só guarda a data ligada ao ofício e que `nacional.json` não tenha |
| Número da semana (dólar, bolsa, Focus, IPCA, boi, café) | `atualidade.json`, a partir de quarta | `nacional.json`, que só anuncia a data antes de o número sair |
| Boletim Focus com os números de cada segunda | `gerar.py`, que já calcula | qualquer texto que só repita os números |
| Evento de uma cidade com interesse nacional (São Silvestre, Copinha) | `nacional.json`, área `esporte` | `regional.json` |
| Calor, chuva ou ar ruim que muda o trabalho na rua | `nacional.json`, área `trabalho-ar-livre` | área `saude` e `regional.json` |
| Botijão, passagem, água, entrega e reajuste da distribuidora de luz | `nacional.json`, área `preco-casa` | áreas `agro`, `economia` e `energia` |
| Bandeira tarifária, reservatório e carga | `nacional.json`, área `energia` | área `preco-casa` |
| Diesel, frete e preço de alimento | área `agro` | área `preco-casa` |
| Resultado ou prêmio científico | `culturas.json`, área do assunto | área `metodo`, que só conta como se mediu |
| Festa de uma cidade ou região | `regional.json` | `nacional.json` e `culturas.json` |

## Cobertura

Cada área tem uma quantidade pedida no arquivo da tarefa. Se entregar menos, o resumo final diz qual área ficou abaixo e por quê (não achou fonte, bateu o teto). Área vazia sem explicação é erro.

## Como escrever

1. **A cena abre o evento.** A primeira frase descreve o que uma pessoa vê, ouve ou encontra naquele dia naquela região, em linguagem de rua: a lâmpada cheia de bicho de asa, o canto antes de o sol nascer, o preço do tomate na banca. Tem que ser verdade para aquele dia e lugar. Se não existe cena observável, abra pelo fato.
2. **Depois, o porquê.** Explique por que acontece agora: causa e efeito, a física, a química, a biologia ou a economia por trás.
3. **Número só medido, e igual no título e no texto.** Quando existir, um número medido com a origem dita (percentual do reservatório, cotação de fechamento, quilômetros da migração). Nunca estime número para ter número.
4. **O que é novo neste ano.** Em fenômeno que se repete (florada, safra, reservatório, preço sazonal), quando houver dado deste ano, diga o que mudou em relação ao ano anterior ou à média. Sem dado, não escreva sobre isso.
5. **Som.** Em ave, anfíbio ou inseto que canta, procure no xeno-canto (xeno-canto.org) uma gravação da espécie e ponha o link na fonte assim: `Som (só para ouvir): <link>`. Nada sobre a licença vai no texto; quem for usar o som em vídeo confere a licença na própria gravação.
6. **Escreva confortável.** Sem aviso de versão anterior, sem parágrafo de grau de certeza, sem rótulo de seção dentro do texto. Firmeza onde há firmeza; ressalva só quando muda o que a pessoa faria.
7. **A ordem do texto varia.** Se dois eventos seguidos se desenvolvem do mesmo jeito, o segundo está errado. Lido em voz alta, tem que soar como alguém contando algo interessante, não como ficha técnica.

## O que não pode

- Travessão (— ou –), em título ou texto. Use vírgula, parênteses ou dois pontos.
- Título começando com: Janela de, Período de, Início de, Pico de, Fim de.
- Fonte genérica ("estudos indicam", "literatura entomológica"). A fonte nomeia autor e ano, instituição e série de dados, ou órgão e data do boletim, e cobre o domínio do fato (nunca base de aves citada para planta).
- Frase de bastidor, no texto ou na fonte: "não conferido nesta execução", "a página não abriu", "a matéria não diz", "licença a conferir". Isso é recado para quem cuida da Agenda e vai no resumo da tarefa. Se o dado não foi achado, escreva o que muda para a pessoa ("os horários ainda não saíram") ou deixe o item de fora.
- Livro, artigo ou ficha citado de memória. A fonte é o que você abriu nesta execução. Se só abriu a notícia que cita o boletim, escreva "boletim tal, via notícia tal".
- Horário ou visibilidade de outro país como se valesse aqui. Evento de fora leva a hora de Brasília, e fenômeno do céu diz se dá para ver do Brasil.
- Inventar. Se buscou e não achou, não crie o evento; registre no resumo final o que buscou e onde.
- Notícia sem data e fonte verificáveis na web.
- Qualquer coisa pessoal sobre alguém: o calendário é para todos.
