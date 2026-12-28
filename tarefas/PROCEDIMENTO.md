# Procedimento das tarefas semanais

Cada tarefa agendada recebe no prompt qual arquivo de tarefa seguir (`nacional.md`, `natureza.md`, `regional.md`, `culturas.md`, `atualidade.md` ou `mundo.md`) e, quando for o caso, quais regiões.

1. Anexe o repositório com a ferramenta add_repo (owner `LuisFCBlanco`, repo `agenda-do-mundo`, access `push`) e clone como ela indicar.
2. Leia `tarefas/REGRAS.md` e o arquivo da sua tarefa.
3. **Falhas.** Só na tarefa nacional: liste as issues abertas com o rótulo `falha` (`gh api "repos/LuisFCBlanco/agenda-do-mundo/issues?labels=falha&state=open"` e os comentários) e as últimas execuções do workflow. Linhas que começam com `textos/` são textos barrados ou vencidos: corrija os do seu arquivo e cite os outros no resumo. Se uma fonte falhou vários dias seguidos e a causa estiver clara (API mudou formato ou endereço), faça a correção mínima em `gerar.py`, teste com `python3 gerar.py` e inclua no commit. Se não estiver clara, só descreva no resumo. Nunca feche issue à mão.
4. **Leia antes de escrever.** Rode `git pull --rebase origin main` e leia o seu arquivo atual e os títulos dos arquivos irmãos, que a mesma pessoa vai ler: para os de `textos/brasil/`, os outros de `textos/brasil/` e os `regional.json` do Brasil; para os de uma região, os da mesma região e os de `textos/brasil/`. Assunto que já está em um deles não entra de novo no seu. Quem fica com cada assunto está em "Um fato, um dono", nas regras.
   - Item do seu arquivo que anunciava algo que já aconteceu ("o IBGE divulga", "depende do anúncio") é atualizado com o resultado, ou sai.
   - Tirou um texto que já estava publicado (repetido, errado, sem fonte)? Ponha o escopo, a área, a data e o título dele em `textos/retirados.json`. O site guarda 30 dias de histórico e, sem isso, traz o texto de volta.
   - Pesquise na web o que for preciso e escreva: o que tem data marcada de hoje até daqui a 8 dias, e o que aconteceu nos últimos 7 dias, cada coisa no seu dia (veja "Em que dia o evento entra" nas regras). O dia de hoje também conta: se a tarefa rodar de madrugada, hoje ainda não começou para quem lê.
5. Rode `python3 revisar.py <arquivos> --ano <ano>` (veja `tarefas/REVISAO.md`). Corrija cada data marcada como DIVERGE, ou diga no resumo por que o texto fala de outra coisa, e confira na fonte as datas e os números que ele listar e que você não pesquisou nesta execução. Depois rode `python3 validar.py <arquivos>` até sair `ok`. Cada linha `AVISO repetido?` é um par de textos que parece contar o mesmo fato: leia os dois e deixe só o do dono. Se forem fatos diferentes de verdade, siga e diga isso no resumo.
   **Conferência antes do commit.** Releia como se outra pessoa tivesse escrito, com a página do `links` aberta ao lado. Primeiro o que faz alguém sair de casa (festa, jogo, corrida, estreia), depois hora, número e época de bicho e planta. Em cada um: a página diz esta data, este lugar, esta hora e este nome? O título diz o mesmo que o texto? Vale para o Brasil? O que a página não diz sai do texto. No resumo, conte quantos itens passaram, quantos mudaram e quantos saíram.
6. Commit só dos arquivos da sua tarefa (e da correção do passo 3, se houver), com a mensagem `Textos da semana: <tarefa>`. Antes do push: `git pull --rebase origin main` e, em seguida, `python3 validar.py <arquivos>` de novo, porque outra tarefa pode ter publicado o mesmo assunto nos últimos minutos. Depois: `git -c push.negotiate=true push origin main`.
7. A geração dos calendários dispara sozinha com o push; não precisa fazer mais nada.
8. Termine com um resumo curto: itens por arquivo e área, o que buscou e não achou, qual fonte não abriu, o que ficou como `confirmar` e por quê, falhas encontradas e o que fez.

## Rodada que não escreveu nada

Se o limite de uso ou uma falha impedir a rodada, não termine como se tivesse dado certo: diga no resumo, na primeira linha, "Rodada sem textos" e o motivo. O gerador também percebe sozinho: arquivo cuja rodada foi perdida vira aviso na issue `falha` (os prazos de cada um estão em `limite`, no `validar.py`). Ao começar, se o seu arquivo estiver nessa situação, ele é a prioridade.

## Teto de consumo

Cada execução tem um teto, para nunca estourar o plano:

- No máximo **60 itens novos** por execução e **40 pesquisas na web**. Chegou num dos dois, pare de pesquisar.
- Trabalhe na ordem de prioridade do arquivo da tarefa, um arquivo ou uma área de cada vez, e faça **commit a cada arquivo ou área terminada e push a cada arquivo** (cada push refaz o site inteiro, então push por área desperdiça). Assim, se a execução for interrompida, o que já foi escrito está publicado.
- Não releia páginas longas inteiras: busque o dado que falta e siga.
- No resumo final, diga o que ficou para a semana seguinte por causa do teto.
