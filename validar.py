"""Confere um arquivo de textos antes do commit: python3 validar.py textos/sudeste/natureza.json

Sai com erro (código 1) e lista os problemas se algum item quebrar as regras de tarefas/REGRAS.md.
Também avisa (AVISO, sem erro) quando o mesmo fato parece estar em dois arquivos que a mesma pessoa lê.
"""
import glob, json, math, os, re, sys, unicodedata
from collections import Counter
from datetime import date

CFG = json.load(open("config.json", encoding="utf-8"))
AREAS = {a["id"]: a["escopo"] for a in CFG["areas"]}
NACIONAL_TAMBEM = {a["id"] for a in CFG["areas"] if a.get("nacional_tambem")}
PROIBIDO_TITULO = ("janela de", "período de", "periodo de", "início de", "inicio de", "pico de", "fim de")

# Frase de bastidor: fala da pesquisa, não do mundo. O lugar dela é o resumo da tarefa.
BASTIDOR = re.compile(
    r"nesta (execução|passada|consulta|rodada)|na consulta\b|na busca\b|"
    r"não (foi|foram|está|estão) (conferid|verificad|consultad|confirmad[oa]s? nest)|"
    r"(página|site|link|matéria|nota)[^.;()]{0,40} não (abriu|abre|abert|localizad|encontrad|carregou)|"
    r"não consultad|bloqueada?o? na|licença (a conferir|não confirmada)|"
    r"matéria é (inconsistente|confusa)|não const(a|am) na (matéria|fonte|página)|"
    r"a (fonte|matéria) não (diz|informa|traz)", re.I)

# Dois textos com esta semelhança ou mais, em dias vizinhos, quase sempre contam o mesmo fato.
# Medido nos textos de dezembro de 2026: os pares repetidos ficaram de 0,27 para cima, os diferentes abaixo de 0,25.
SEMELHANCA = 0.26


def palavras(x):
    t = unicodedata.normalize("NFD", f"{x.get('titulo', '')} {x.get('descricao', '')}".lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {p[:7] for p in re.findall(r"[a-z0-9]+", t) if len(p) >= 4}


def repetidos(conferidos):
    """Pares de itens parecidos em arquivos diferentes, em dias iguais ou vizinhos, com um deles entre os conferidos."""
    itens = []
    for c in sorted(glob.glob("textos/*/*.json")):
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
    alvo = {os.path.normpath(c) for c in conferidos}
    achados = []
    for i, (ca, ea, a, da, pa) in enumerate(itens):
        for j in range(i + 1, len(itens)):
            cb, eb, b, db, pb = itens[j]
            # quem mora numa região lê os textos dela e os nacionais, nunca os de outra região
            if ca == cb or not (ea == eb or "brasil" in (ea, eb)) or abs((da - db).days) > 1:
                continue
            if not alvo & {os.path.normpath(ca), os.path.normpath(cb)}:
                continue
            if sum(peso[p] for p in pa & pb) / (norma[i] * norma[j]) >= SEMELHANCA:
                achados.append(f"AVISO repetido? {ca} ({a.get('titulo')}) e {cb} ({b.get('titulo')})")
    return achados


problemas = []
for caminho in sys.argv[1:]:
    escopo = caminho.replace("\\", "/").split("/")[-2]
    if escopo == "homilias":  # textos/homilias guarda as homilias por evento (dicionário), revisadas com revisar.py
        continue
    itens = json.load(open(caminho, encoding="utf-8"))
    if not isinstance(itens, list):
        problemas.append(f"{caminho}: precisa ser uma lista JSON")
        continue
    for i, x in enumerate(itens):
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
        if h not in (None, "") and not (isinstance(h, str) and len(h) == 5 and h[2] == ":"):
            problemas.append(f"{onde}: hora deve ser HH:MM ou null")
        texto = f"{x.get('titulo', '')} {x.get('descricao', '')} {x.get('fonte', '')}"
        if "—" in texto or "–" in texto:
            problemas.append(f"{onde}: tem travessão")
        bastidor = BASTIDOR.search(texto)
        if bastidor:
            problemas.append(f"{onde}: frase de bastidor {bastidor.group(0)!r}, tire do texto e ponha no resumo da tarefa")
        if str(x.get("titulo", "")).lower().startswith(PROIBIDO_TITULO):
            problemas.append(f"{onde}: título começa com expressão proibida")
        if x.get("confianca") not in ("sazonal", "agenda", "confirmar"):
            problemas.append(f"{onde}: confianca deve ser sazonal, agenda ou confirmar")

for aviso in repetidos(sys.argv[1:]):
    print(aviso)
print("\n".join(problemas) if problemas else "ok")
sys.exit(1 if problemas else 0)
