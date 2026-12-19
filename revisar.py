"""Revisão fixa: monta o relatório de checagem de um texto da Agenda do Mundo ou da Lder antes de ele ir para aprovação.

    python3 revisar.py ARQUIVO [ARQUIVO ...] [--ano 2027] [--saida relatorio.md]

ARQUIVO pode ser .md, .txt ou .json (lista de textos, ou dicionário como textos/homilias/homilias.json).
O programa faz a parte que dá para fazer sozinho e lista o resto para os quatro papéis de tarefas/REVISAO.md:

- Checador: cada data que cita um evento do calendário é comparada com a data que o próprio gerar.py calcula
  (ex.: "Batismo do Senhor em 11/1/2027" sai como DIVERGE, porque o calendário dá 10/01/2027).
  Citações, aspas e fontes ficam listadas para conferir na fonte.
- Auditor: todo número, porcentagem, valor em reais e conta fica listado para refazer.
- Advogado: linhas com promessa, saúde, dinheiro, previsão, imagem de pessoa real, IA ou venda ficam marcadas.
- Revisor final: travessão, frases longas, falta do "o que muda para você".

Sai com código 1 se houver data DIVERGE ou travessão, para servir de trava antes do commit.
"""
import json, re, sys, unicodedata
from datetime import date

MESES = {"janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
         "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
GENERICAS = {"dia", "festa", "lua", "noite", "ano", "novo", "nova", "semana", "mes", "sol", "santo", "santa", "sao",
             "o", "a", "os", "as", "de", "do", "da", "dos", "das", "e", "no", "na", "em", "festival", "inicio", "fim",
             "janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro",
             "dezembro", "segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo", "eclipse", "chuva", "feriado"}
SIGNOS = {"aries", "touro", "gemeos", "cancer", "leao", "virgem", "libra", "escorpiao", "sagitario", "capricornio", "aquario", "peixes"}
OFFLINE = ("lua", "ceu", "sol", "estacoes", "feriados", "judaico", "islamico", "chines", "hindu", "vedico", "ayurveda", "jyotish",
           "rodadoano", "maia", "persa", "japones", "budista", "etiope", "bahai", "andina", "egito", "asia", "saude", "liturgia")
ADVOGADO = [  # (padrão, por que olhar)
    (r"\bcura[rs]?\b|\bcurou\b|\btrata(r|mento)\b|\bdose\b|\brem[eé]dio", "saúde: não prometer efeito nem dar dose"),
    (r"garant|sem risco|\b100 ?%|\bnunca falha|\bcom certeza\b", "promessa: o que se garante precisa ser cumprido (Código de Defesa do Consumidor)"),
    (r"\blucr|\brenda\b|\bganh(e|ar|ou)\b|\bfatur", "dinheiro: número de ganho só com fonte e sem promessa"),
    (r"\bvai (subir|cair)\b|\bprevis[aã]o de (juros|d[oó]lar)|\bcompr(e|ar) (a[cç][oõ]es|d[oó]lar)", "Economia: sem previsão e sem dizer o que comprar ou vender"),
    (r"\bfoto\b|\bimagem de\b|\brosto\b|\bv[ií]deo de\b|\bm[uú]sica\b|\blogo\b", "direito de imagem, música ou marca: conferir licença ou autorização"),
    (r"\bIA\b|intelig[eê]ncia artificial|\bgerad[ao] por\b|\bMuse\b", "cena feita por IA precisa do aviso de IA quando parece real"),
    (r"\bHotmart\b|\bLder\b|\bcompre\b|\blink na bio\b|\bcheckout\b|\bR\$", "venda: na Agenda só na descrição do YouTube; nunca no site, no calendário ou no GitHub"),
    (r"\beBird\b|Open-?Meteo", "licença não comercial: não usar em material da Lder"),
]


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def frases(texto):
    for bloco in texto.split("\n"):
        for f in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ\"“])", bloco.strip()):
            if f.strip():
                yield f.strip()


def calendario():
    """Eventos que o gerar.py calcula (título -> datas), para comparar com as datas citadas no texto."""
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        import gerar
    lugar = {"id": "sp", "tz": "America/Sao_Paulo", "lat": -23.55, "lon": -46.63, "uf": "SP", "nome": "São Paulo"}
    ev = {}
    for aid, f in gerar.CALC.items():
        if aid not in OFFLINE:  # as áreas que buscam dados na internet não servem de régua para datas
            continue
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                lista = f(lugar)
        except Exception:
            continue
        for e in lista or []:
            t, ini = e.get("titulo", ""), e.get("inicio", "")[:10]
            if t and ini:
                ev.setdefault(t, set()).add(date.fromisoformat(ini))
    return ev


def chaves_do_titulo(titulo):
    """Formas com que um texto pode citar o evento: o nome antes de ':' e, se distintiva, a primeira palavra."""
    nome = sem_acento(re.split(r"[:(]", titulo)[0]).strip()
    out = {nome} if len(nome) >= 4 else set()
    for par in re.findall(r"\(([^)]{4,40})\)", titulo):  # ex.: "Apresentação do Senhor (Candelária)"
        par = sem_acento(par).strip()
        if " " not in par and par not in GENERICAS and par not in SIGNOS:
            out.add(par)
    p = [w for w in re.findall(r"[a-z0-9’']+", nome)]
    if p and p[0] not in GENERICAS and len(p[0]) >= 6:
        out.add(p[0])
    return out


def datas_citadas(frase, ano_padrao):
    s = sem_acento(frase)
    for m in re.finditer(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", s):
        d, mes, a = int(m.group(1)), int(m.group(2)), m.group(3)
        yield m.start(), m.group(0), d, mes, (int(a) + (2000 if len(a) == 2 else 0)) if a else ano_padrao
    for m in re.finditer(r"\b(\d{1,2})(?:º)? de (" + "|".join(MESES) + r")(?: de (\d{4}))?", s):
        yield m.start(), m.group(0), int(m.group(1)), MESES[m.group(2)], int(m.group(3)) if m.group(3) else ano_padrao


def textos_do_arquivo(caminho):
    if caminho.endswith(".json"):
        dados = json.load(open(caminho, encoding="utf-8"))
        if isinstance(dados, dict):
            return [(f"{caminho} [{k}]", v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)) for k, v in dados.items()]
        return [(f"{caminho} item {i} ({x.get('titulo', '?')})", f"{x.get('titulo', '')}. {x.get('descricao', '')}\nFonte: {x.get('fonte', '')}")
                for i, x in enumerate(dados)]
    return [(caminho, open(caminho, encoding="utf-8").read())]


def revisar(nome, texto, cal, ano):
    chk, aud, adv, rev = [], [], [], []
    trava = False
    for f in frases(texto):
        fs = sem_acento(f)
        for pos, bruto, d, mes, a in datas_citadas(f, ano):
            perto = None  # o evento citado mais perto desta data na frase
            for titulo, ds in cal.items():
                do_ano = sorted(x for x in ds if a is None or x.year == a)
                if not do_ano:
                    continue
                for k in chaves_do_titulo(titulo):
                    for m in re.finditer(r"\b" + re.escape(k) + r"\b", fs):
                        dist = pos - m.end()  # só vale o nome citado logo antes da data, como em "o Batismo do Senhor cai em 10/1"
                        if dist < 0 or dist > 40:
                            continue
                        if perto is None or dist < perto[0]:
                            perto = (dist, titulo, do_ano)
            if perto is None:
                chk.append(f"- Conferir na fonte: data \"{bruto}\" em \"{f[:140]}\".")
                continue
            _, titulo, do_ano = perto
            lista = ", ".join(x.strftime("%d/%m/%Y") for x in do_ano[:6])
            if any(x.day == d and x.month == mes for x in do_ano):
                chk.append(f"- OK: \"{bruto}\" confere com o calendário da Agenda ({titulo}: {lista}).")
            else:
                trava = True
                chk.append(f"- **DIVERGE:** \"{bruto}\" em \"{f[:140]}\". O calendário da Agenda dá {titulo} em {lista}. "
                           "Corrija, ou anote por que o texto fala de outra coisa (outro hemisfério, outra tradição, outro ano).")
        for m in re.finditer(r"[“\"]([^”\"]{12,})[”\"]", f):
            chk.append(f"- Conferir na fonte a citação: “{m.group(1)[:120]}”.")
        for m in re.finditer(r"\(([^()]*\d[^()]*)\)", f):
            if re.search(r"[A-Za-zÀ-ú]", m.group(1)):
                chk.append(f"- Conferir a referência ({m.group(1)[:80]}).")
        for m in re.finditer(r"R\$ ?[\d.,]+|\b\d+(?:[.,]\d+)? ?%|\b\d+(?:[.,]\d+)? ?(?:km|m|kg|g|graus|°|anos|dias|horas|minutos|mil|milhões|bilhões)\b", f):
            aud.append(f"- \"{m.group(0)}\" em \"{f[:120]}\": fonte ou conta.")
        for padrao, porque in ADVOGADO:
            if re.search(padrao, f, re.I):
                adv.append(f"- {porque}: \"{f[:140]}\"")
        if "—" in f or "–" in f:
            trava = True
            rev.append(f"- **Travessão:** \"{f[:120]}\"")
        if len(f.split()) > 45:
            rev.append(f"- Frase longa ({len(f.split())} palavras): \"{f[:100]}...\"")
    if "homilia" in sem_acento(nome + texto[:200]) and "o que muda para voce" not in sem_acento(texto):
        rev.append("- Falta o \"o que muda para você\".")
    palavras = len(texto.split())
    linhas = [f"### {nome}", "", f"{palavras} palavras.", "",
              "**Checador (fatos, datas e citações)**", *(chk or ["- Nada a conferir achado automaticamente; leia mesmo assim."]), "",
              "**Auditor (números e contas)**", *(aud or ["- Nenhum número."]), "",
              "**Advogado (risco legal, imagem, promessa)**", *(adv or ["- Nada marcado."]), "",
              "**Revisor final**", *(rev or ["- Sem travessão nem frase longa."]),
              "- Parecer: (o revisor escreve aqui se vai para o Luís e o que mudou)", ""]
    return "\n".join(linhas), trava


def main():
    args, ano, saida = sys.argv[1:], date.today().year, None
    if "--ano" in args:
        i = args.index("--ano"); ano = int(args[i + 1]); del args[i:i + 2]
    if "--saida" in args:
        i = args.index("--saida"); saida = args[i + 1]; del args[i:i + 2]
    if not args:
        print(__doc__); sys.exit(2)
    cal = calendario()
    partes, trava = [f"# Relatório de revisão ({date.today():%d/%m/%Y})", "",
                     f"Datas comparadas com {sum(len(v) for v in cal.values())} eventos que o gerar.py calcula. "
                     "Itens \"conferir\" precisam de fonte escrita ao lado antes de o texto ir para aprovação (tarefas/REVISAO.md).", ""], False
    for caminho in args:
        for nome, texto in textos_do_arquivo(caminho):
            r, t = revisar(nome, texto, cal, ano)
            partes.append(r); trava = trava or t
    rel = "\n".join(partes)
    if saida:
        open(saida, "w", encoding="utf-8").write(rel)
    print(rel)
    sys.exit(1 if trava else 0)


if __name__ == "__main__":
    main()
