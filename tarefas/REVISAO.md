# Revisão fixa

Nenhum texto ou vídeo da Agenda do Mundo ou da Lder vai para o Luís aprovar sem passar por esta revisão. Vale para homilia, roteiro, legenda, post, e-book, página de venda e texto do calendário. O resultado da revisão vai junto com o texto, dizendo o que foi conferido e onde.

A revisão existe porque um erro pequeno, como dar o Batismo do Senhor de 2027 em 11/1 quando o calendário calcula 10/1, chega ao público como se fosse fato, e quem lê não tem como saber.

## Júri de públicos (roteiro, antes desta revisão)

Roteiro de vídeo passa antes por um júri de quatro leitores, simulados por IA, que leem só as falas, sem saber quem fez nem o que o Luís já elogiou. A ordem importa: o júri é onde o texto mais muda, e conferir na fonte uma fala que ainda vai ser reescrita é trabalho jogado fora.

| Jurado | Quem é | O que pega | Nota |
| --- | --- | --- | --- |
| Leigo | Brasileiro comum, nunca estudou o tema, ouve uma vez no celular sem voltar | Nó, porquê que atrapalha, promessa sem resposta, contradição | A menor de três. Presença: quantas de seis coisas o texto prova com uma frase exata, dividido por 6, vezes 10 (pergunta que dá vontade da resposta; alguém ou algo agindo em lugar e hora; o que estava em jogo; causa que ele explica a outro; prova que dá para conferir; algo que mudou). Clareza: 10 menos 2 por nó grave e 0,5 por nó leve. Promessas: 10 menos 3 por promessa sem resposta ou contradição. Sem alguém ou algo agindo em lugar e hora, não passa de 7 |
| Especialista | O oposto do leigo, na área exata do episódio | Erro de fato e imprecisão | 10 menos 3 por erro e 1 por imprecisão. Explicação central errada não passa de 5; menos de três afirmações que dá para conferir, não passa de 7 |
| Coringa | Quem vive aquilo de dentro, um por série (abaixo) | Ofensa, retrato errado, o que é certo no livro e errado na vida | 10 menos 3 por ofensa ou erro e 1 por incômodo. Sem uma frase em que se reconheça, não passa de 7 |
| Jurado Luís | Os pedidos que o Luís já fez, com a data de cada um | Fidelidade ao que já foi pedido | 10 menos 3 por regra dura quebrada e 1 por pedido de forma não cumprido |

Quem escreveu não ocupa cadeira: cada jurado é um leitor novo, que recebe só a fala e a regra dele, sem ver a nota dos outros. Sem leitor de fora, a nota sai marcada como autoavaliação e não libera a peça.

O júri roda em todo roteiro de vídeo. Vale a menor das quatro notas, nunca a média, porque a média esconde um erro de fato atrás de uma boa clareza. A meta é 9. Se a menor nota ficar entre 8 e 9, o roteiro passa por mais uma volta de correção; se não subir, grava com 8, que é o mínimo. Curiosidade que não atrapalha não tira ponto.

**Coringa de cada série:** Tradições, quem vive a fé (o devoto da tradição do episódio); Ciência, quem faz com as mãos (ourives, técnico de laboratório); O Céu, quem vai olhar dali (o observador no Brasil); A Natureza, quem vive do lugar (catador, pescador, agricultor); Trabalho e Safra, quem recebe (assalariado e quem vive da safra); Arte e História, quem faz a festa ou a arte; O Corpo, quem sente no corpo, ou o praticante quando o episódio entra numa tradição de cuidado.

**Jurado Luís, regras duras (menos 3 cada):** número ou afirmação que ele não pode defender; mapa sem coordenada conferida ou lugar sem ser localizado de cima para baixo (Brasil, estado, região, vizinhas, nome popular, feriados, texto com tempo de ler); data de saída sem motivo no próprio dia; versão que encolheu (simples não é curto, o que sai é realocado); imagem parada mais de 2 a 4 s ou repetida; travessão ou lugar pessoal do autor.

**Jurado Luís, pedidos de forma (menos 1 cada):** porquê de tudo, sem ponta solta; do que todo mundo já ouviu ao que quase ninguém sabe; história e não lista; qual céu, ciclo, calendário, acordo e lugar; o que mudou e o que se conservou; o material e o ser humano; a Lua do ano na abertura e a do próximo no fecho; fecho no que muda para quem assiste; idade, desenvolvimento e críticas de cada ideia; tradição nos próprios termos antes da ciência; etimologia de termo estrangeiro; o olhar da figura, a versão contada na região e as camadas mais antigas; a data em camadas (céu, corpo, natureza viva, mente); dado estranho traduzido para o dia a dia; cada parte se fecha sozinha e mostra a próxima; o longo primeiro, curtos saindo dele.

O Jurado Luís só cobra o que já foi pedido. Coisa nova que nenhuma regra cobre sai marcada "sem regra" e vira pergunta para o Luís. Os quatro jurados não substituem gente de verdade: se o vídeo prende até o fim e se alguém mandaria para outra pessoa, só gente responde.

Depois do júri, todo erro que o Especialista apontou vai para o Checador, que confere na fonte antes de mudar a fala. Depois da montagem, um juiz julga o vídeo (no máximo duas voltas) e o Jurado Luís passa de novo, porque mapa, ritmo e duração só aparecem montados. A seção Revisão entregue ao Luís traz as quatro notas.

## Como fazer

1. Rode o relatório automático no arquivo do texto:

   ```
   python3 revisar.py <arquivo> --ano <ano do texto> --saida revisao.md
   ```

   Ele compara cada data citada perto do nome de um evento com a data que o `gerar.py` calcula, e lista para os quatro papéis tudo o que precisa de conferência: datas, citações, referências, números e linhas de risco. Sai com erro se houver data que diverge do calendário ou travessão. Texto que não está em arquivo (um roteiro num Claude Doc, por exemplo) pode ser colado num `.md` só para isso.

2. Passe pelos quatro papéis, na ordem. Cada papel escreve ao lado de cada item a fonte ou a conta, ou corta o item.

   - **Checador (fatos, datas e citações):** cada data, nome, fato e citação conferido na fonte primária quando houver (documento original, órgão oficial, o próprio texto sagrado na tradução citada). Escreva onde conferiu: link ou obra, capítulo e página. Toda linha DIVERGE do relatório é corrigida ou ganha uma nota dizendo por que o texto fala de outra coisa (outro hemisfério, outra tradição, outro ano). Fato sem fonte sai do texto.
   - **Auditor (números e contas):** cada número refeito. Conta de dinheiro (preço, taxa, margem) refeita com a regra da plataforma; fase da Lua, horário e posição do céu recalculados com o PyEphem ou conferidos numa efeméride. Escreva a conta ao lado.
   - **Advogado (risco legal, imagem e promessa):** promessa de resultado em produto (o Código de Defesa do Consumidor cobra o que se promete), saúde (sem prometer efeito, sem dose), Economia (sem previsão de juros ou câmbio, sem dizer o que comprar ou vender), imagem de pessoa real, música e marca (só com licença ou autorização), cena feita por IA que parece real (precisa do aviso de IA), licença não comercial (dados do eBird e do Open-Meteo fora de material da Lder), e venda fora do lugar (na Agenda, venda só na descrição do YouTube).
   - **Revisor final:** lê como o público vai ler. Sem travessão, frase curta, a cena antes da explicação, o "o que muda para você" no fim, título que diz o que o texto entrega. Decide se vai para o Luís e escreve o parecer.

3. Entregue ao Luís o texto e, logo abaixo, a seção **Revisão** com os quatro papéis, no formato do relatório: o que foi conferido, onde, e o que mudou por causa da revisão. O que ficou sem fonte e foi mantido como inferência aparece marcado como inferência.

## O que a revisão não faz

Ela não publica nada e não muda a decisão do Luís: só garante que o que chega até ele já foi conferido. O programa acha datas e números; quem confere é quem revisa. Um relatório sem nenhum aviso não quer dizer que o texto está certo, só que nada foi achado automaticamente.
