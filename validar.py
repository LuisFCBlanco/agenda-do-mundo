"""Confere um arquivo de textos antes do commit: python3 validar.py textos/sudeste/natureza.json

Sai com erro (código 1) e lista os problemas se algum item quebrar as regras de tarefas/REGRAS.md.
Também avisa (AVISO, sem erro) quando o mesmo fato parece estar em dois arquivos que a mesma pessoa lê.

O gerar.py usa estas mesmas regras a cada geração: texto com frase de bastidor não vai para o site, e o resto dos
problemas entra na issue "falha". Assim a regra vale mesmo se uma tarefa esquecer de rodar este arquivo.
"""
import glob, json, math, os, re, sys, unicodedata
from collections import Counter
from datetime import date, timedelta

RAIZ = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(RAIZ, "config.json"), encoding="utf-8"))
AREAS = {a["id"]: a["escopo"] for a in CFG["areas"]}
NACIONAL_TAMBEM = {a["id"] for a in CFG["areas"] if a.get("nacional_tambem")}
PROIBIDO_TITULO = ("janela de", "período de", "periodo de", "início de", "inicio de", "pico de", "fim de")

# Frase de bastidor: fala da pesquisa, não do mundo. O lugar dela é o resumo da tarefa.
BASTIDOR = re.compile(
    r"nesta (execução|passada|consulta|rodada)|na consulta\s*[;).]|lid[oa] na busca|na busca\s*[;).]|"
    r"não (foi|foram|está|estão) (conferid|verificad|consultad|confirmad[oa]s? nest)|"
    r"(página|site|link|matéria|nota)[^.;()]{0,40} não (abriu|abre|abert|localizad|encontrad|carregou)|"
    r"não consultad|bloqueada?o? na|licença (a conferir|não confirmada)|"
    r"matéria é (inconsistente|confusa)|não const(a|am) na (matéria|fonte|página)|"
    r"a (fonte|matéria) não (diz|informa|traz)", re.I)

# Dois textos com esta semelhança ou mais, em dias vizinhos, quase sempre contam o mesmo fato.
# Medido nos textos de dezembro de 2026: os pares repetidos ficaram de 0,27 para cima, os diferentes abaixo de 0,25.
SEMELHANCA = 0.26


# A partir destas datas todo texto traz em "links" as páginas abertas para conferir o fato. Os anteriores são de antes da regra.
LINKS_DESDE = "2027-01-06"
LINKS_DESDE_MUNDO = "2027-02-03"
BRASIL = ("brasil", "norte", "nordeste", "centro-oeste", "sudeste", "sul")


def bastidor(x):
    """A frase de bastidor de um texto, se houver."""
    achado = BASTIDOR.search(f"{x.get('titulo', '')} {x.get('descricao', '')} {x.get('fonte', '')}")
    return achado.group(0) if achado else ""


def sem_link(x, escopo):
    if str(x.get("data")) < (LINKS_DESDE if escopo in BRASIL else LINKS_DESDE_MUNDO):
        return False
    links = x.get("links")
    return not (isinstance(links, list) and links and all(re.match(r"https?://[^/\s]+\.[^/\s]+/\S+", str(u)) for u in links))


def arquivos():
    return sorted(glob.glob(os.path.join(RAIZ, "textos", "*", "*.json")))


# Cada arquivo seca no ritmo da rodada que o escreve. O aviso sai quando uma rodada foi perdida, nunca no intervalo normal:
# a issue "falha" só serve se ficar vazia quando está tudo certo.
def limite(escopo, nome, hoje):
    """O último texto do arquivo precisa ser desta data em diante."""
    if escopo not in BRASIL:
        return hoje - timedelta(days=14)  # mundo: cada região volta a cada duas semanas
    if nome == "atualidade":
        return hoje - timedelta(days=7)  # escrita às quartas, cobre poucos dias
    if nome == "regional":
        return hoje - timedelta(days=3)  # festas e safra, não há uma por dia
    return hoje + timedelta(days=2)  # natureza, nacional e culturas: escritas no fim de semana, com 8 dias


def sem_texto(hoje):
    """Arquivos que secaram porque a rodada deles não escreveu."""
    faltam = []
    for c in arquivos():
        escopo, nome = c.replace("\\", "/")[:-len(".json")].split("/")[-2:]
        if escopo == "homilias":
            continue
        try:
            ultimo = max(date.fromisoformat(str(x.get("data"))) for x in json.load(open(c, encoding="utf-8")))
        except (OSError, ValueError, AttributeError, TypeError):
            ultimo = None
        if ultimo is None or ultimo < limite(escopo, nome, hoje):
            faltam.append(f"textos/{escopo}/{nome}.json sem texto novo: o último é de {ultimo or 'nunca'}")
    return faltam


def palavras(x):
    t = unicodedata.normalize("NFD", f"{x.get('titulo', '')} {x.get('descricao', '')}".lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {p[:7] for p in re.findall(r"[a-z0-9]+", t) if len(p) >= 4}


def repetidos(conferidos):
    """Pares de itens parecidos em arquivos diferentes, em dias iguais ou vizinhos, com um deles entre os conferidos."""
    itens = []
    for c in arquivos():
        escopo = c.replace("\\", "/").split("/")[-2]
        if escopo == "homilias":
            continue
        lista = json.load(open(c, encoding="utf-8"))
        for x in lista if isinstance(lista, list) else []:
            try:
                itens.append((c, escopo, x, date.fromisoformat(str(x.get("data"))), palavras(x)))
            except ValueError:
                pass  # data inválida já sai como problema
    em_quantos = Counter(p for *_, ps in itens for p in ps)
    peso = {p: math.log(len(itens) / n) ** 2 for p, n in em_quantos.items()}
    norma = [math.sqrt(sum(peso[p] for p in ps)) or 1 for *_, ps in itens]
    alvo = {os.path.relpath(c, RAIZ) for c in conferidos}
    achados = []
    for i, (ca, ea, a, da, pa) in enumerate(itens):
        for j in range(i + 1, len(itens)):
            cb, eb, b, db, pb = itens[j]
            # quem mora numa região lê os textos dela e os nacionais, nunca os de outra região
            if ca == cb or not (ea == eb or "brasil" in (ea, eb)) or abs((da - db).days) > 1:
                continue
            if not alvo & {os.path.relpath(ca, RAIZ), os.path.relpath(cb, RAIZ)}:
                continue
            if sum(peso[p] for p in pa & pb) / (norma[i] * norma[j]) >= SEMELHANCA:
                achados.append(f"AVISO repetido? {os.path.relpath(ca, RAIZ)} ({a.get('titulo')}) e {os.path.relpath(cb, RAIZ)} ({b.get('titulo')})")
    return achados


def conferir(caminhos):
    """Lista de problemas dos arquivos, um por linha."""
    problemas = []
    for caminho in caminhos:
        escopo = caminho.replace("\\", "/").split("/")[-2]
        if escopo == "homilias":  # textos/homilias guarda as homilias por evento (dicionário), revisadas com revisar.py
            continue
        itens = json.load(open(caminho, encoding="utf-8"))
        if not isinstance(itens, list):
            problemas.append(f"{caminho}: precisa ser uma lista JSON")
            continue
        vistos = {}
        for i, x in enumerate(itens):
            chave = (str(x.get("data")), str(x.get("titulo", "")).strip().lower())
            if chave in vistos:
                problemas.append(f"{caminho} item {i} ({x.get('titulo', '?')}): duplicado exato do item {vistos[chave]} no mesmo arquivo")
            else:
                vistos[chave] = i
            onde = f"{caminho} item {i} ({x.get('titulo', '?')})"
            area = x.get("area")
            if area not in AREAS:
                problemas.append(f"{onde}: área desconhecida {area!r}")
            elif AREAS[area] == "local":
                problemas.append(f"{onde}: área {area} é calculada por cidade e não aceita texto")
            elif (AREAS[area] == "nacional" or (area in NACIONAL_TAMBEM and escopo == "brasil")) != (escopo == "brasil"):
                problemas.append(f"{onde}: área {area} ({AREAS[area]}) no escopo errado {escopo}")
            for campo in ("titulo", "data", "descricao", "fonte", "confianca"):
                if not x.get(campo):
                    problemas.append(f"{onde}: falta {campo}")
            try:
                date.fromisoformat(str(x.get("data")))
            except ValueError:
                problemas.append(f"{onde}: data inválida {x.get('data')!r}")
            h = x.get("hora")
            if h not in (None, "") and not (isinstance(h, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", h)):
                problemas.append(f"{onde}: hora deve ser HH:MM válida ou null")
            dur = x.get("duracao_min")
            if dur is not None and not (isinstance(dur, (int, float)) and not isinstance(dur, bool) and 1 <= dur <= 1440):
                problemas.append(f"{onde}: duracao_min deve ser número entre 1 e 1440")
            texto = f"{x.get('titulo', '')} {x.get('descricao', '')} {x.get('fonte', '')}"
            if "—" in texto or "–" in texto:
                problemas.append(f"{onde}: tem travessão")
            if bastidor(x):
                problemas.append(f"{onde}: frase de bastidor {bastidor(x)!r}, tire do texto e ponha no resumo da tarefa")
            if sem_link(x, escopo):
                problemas.append(f"{onde}: falta \"links\" com o endereço da página aberta para conferir")
            if str(x.get("titulo", "")).lower().startswith(PROIBIDO_TITULO):
                problemas.append(f"{onde}: título começa com expressão proibida")
            if x.get("confianca") not in ("sazonal", "agenda", "confirmar"):
                problemas.append(f"{onde}: confianca deve ser sazonal, agenda ou confirmar")
    return problemas


if __name__ == "__main__":
    for aviso in repetidos(sys.argv[1:]):
        print(aviso)
    problemas = conferir(sys.argv[1:])
    print("\n".join(problemas) if problemas else "ok")
    sys.exit(1 if problemas else 0)
