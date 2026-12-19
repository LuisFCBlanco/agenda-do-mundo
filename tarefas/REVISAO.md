# Revisão fixa

Nenhum texto ou vídeo da Agenda do Mundo ou da Lder vai para o Luís aprovar sem passar por esta revisão. Vale para homilia, roteiro, legenda, post, e-book, página de venda e texto do calendário. O resultado da revisão vai junto com o texto, dizendo o que foi conferido e onde.

A revisão existe porque um erro pequeno, como dar o Batismo do Senhor de 2027 em 11/1 quando o calendário calcula 10/1, chega ao público como se fosse fato, e quem lê não tem como saber.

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
