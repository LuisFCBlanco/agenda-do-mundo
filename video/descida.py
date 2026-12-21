"""Cenas genéricas do formato descida (padrão dos longos desde 21/12/2026).

Gramática do documentário de referência com a paleta da Agenda (verde-noite, ouro, claro, Inter):
contador fixo no canto que avança a cada capítulo, pergunta do capítulo sobre o verde-noite,
número grande em ouro com uma linha pequena embaixo, texto de 3 a 4 palavras em caixa alta,
nome popular riscado e corte em camadas com a medida dentro do desenho.

Toda cena aceita "contador" no JSON (o imersivo.py desenha; sem um, fica o da cena anterior), por exemplo
    "contador": {"de": 0, "para": 1940, "unidade": "M", "rotulo": "profundidade"}
    "contador": {"texto": "2° N", "rotulo": "latitude"}
O número anda de "de" até "para" no primeiro segundo e meio da cena.

Cenas: capitulo, numero, tela, corte. Registradas em imersivo_cenas.NOVAS.
"""

from montar import CLARO, FUNDO, OURO, fonte, suave
from serie import CINZA
from imersivo import Draw, HH, HW, gradiente, marca
from imersivo_cenas import quebrar

NOITE_TOPO = (10, 16, 13)          # verde-noite, um pouco mais escuro que o FUNDO do montar.py
NOITE_BAIXO = FUNDO


def _fundo():
    return gradiente(NOITE_TOPO, NOITE_BAIXO)


def _milhar(v):
    """1940 -> 1.940; 3.8 -> 3,8 (jeito brasileiro)."""
    if abs(v - round(v)) < 1e-9:
        return f"{int(round(v)):,}".replace(",", ".")
    return f"{v:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")


def contador(d, cena, tl):
    """Rótulo pequeno em cinza e valor em ouro, fixo no canto de cima à esquerda."""
    c = cena.get("contador")
    if not c:
        return
    o = suave(tl, 0.0, 0.4)
    if "texto" in c:
        valor = c["texto"]
    else:
        u = suave(tl, 0.2, 1.7)
        v = c.get("de", c["para"]) + (c["para"] - c.get("de", c["para"])) * u
        valor = f"{_milhar(v)} {c.get('unidade', '')}".strip()
    # canto de cima à direita, abaixo da marca: o canto esquerdo é da legenda de lugar
    d.text((HW - 40, 92), c.get("rotulo", "").upper(), font=fonte(26, False), anchor="ra", fill=CINZA + (int(230 * o),))
    d.text((HW - 40, 124), valor, font=fonte(64), anchor="ra", fill=OURO + (int(255 * o),))


def contadores(cenas):
    """Contador de cada cena: o dela ou, sem um, o último mostrado (parado no valor final),
    para o relógio da descida nunca sumir da tela. Devolve [(contador, anima)]."""
    saida, ultimo = [], None
    for c in cenas:
        if c.get("contador"):
            ultimo = c["contador"]
            saida.append((ultimo, True))
        elif ultimo:
            fixo = {"rotulo": ultimo.get("rotulo", "")}
            fixo["texto"] = ultimo["texto"] if "texto" in ultimo else \
                f"{_milhar(ultimo['para'])} {ultimo.get('unidade', '')}".strip()
            saida.append((fixo, False))
        else:
            saida.append((None, False))
    return saida


def _bloco(d, texto, f, cy, cor, o, larg=1500, passo=None):
    linhas = quebrar(d, texto, f, larg)
    passo = passo or int(f.size * 1.2)
    y0 = cy - passo * (len(linhas) - 1) / 2
    for k, s in enumerate(linhas):
        d.text((HW / 2, y0 + k * passo), s, font=f, anchor="mm", fill=cor + (int(255 * o),))


def c_capitulo(cena, tl, dur, ctx):
    """Pergunta do capítulo sobre o verde-noite; "pista" opcional em ouro acima ("PRIMEIRA PISTA")."""
    img = _fundo()
    d = Draw(img)
    o = suave(tl, 0.2, 0.9) * (1 - suave(tl, dur - 0.5, dur))
    if cena.get("pista"):
        d.text((HW / 2, 400), cena["pista"].upper(), font=fonte(40), anchor="mm", fill=OURO + (int(255 * o),))
    _bloco(d, cena.get("pergunta", ""), fonte(96), 540, CLARO, o)
    return img


def c_numero(cena, tl, dur, ctx):
    """Número grande em ouro e uma linha pequena embaixo dizendo o que ele significa.
    "escala" (opcional) entra na fala indicada por "escala_na_fala": a comparação de corpo ou de cidade."""
    img = _fundo()
    d = Draw(img)
    o = suave(tl, 0.1, 0.7)
    sub = (1 - o) * 30
    d.text((HW / 2, 470 + sub), cena.get("valor", ""), font=fonte(220), anchor="mm", fill=OURO + (int(255 * o),))
    _bloco(d, cena.get("legenda", ""), fonte(44, False), 640 + sub, CLARO, o, 1300)
    if cena.get("escala"):
        t0 = marca(ctx, cena.get("escala_na_fala", 1))
        oe = suave(tl, t0, t0 + 0.6)
        _bloco(d, cena["escala"], fonte(40), 780, CINZA, oe, 1300)
    return img


def c_tela(cena, tl, dur, ctx):
    """De 3 a 4 palavras em caixa alta. Com "riscado", a palavra que engana aparece e é riscada,
    e "correcao" entra embaixo (nome popular desmontado: "ANEL DE FOGO" riscado, "É O SOL QUE SOBRA")."""
    img = _fundo()
    d = Draw(img)
    o = suave(tl, 0.1, 0.6)
    texto = cena.get("texto", "").upper()
    f = fonte(120)
    d.text((HW / 2, 470), texto, font=f, anchor="mm", fill=CLARO + (int(255 * o),))
    if cena.get("riscado"):
        t0 = marca(ctx, cena.get("risca_na_fala", 1))
        u = suave(tl, t0, t0 + 0.5)
        larg = d.textlength(texto, font=f)
        x0 = HW / 2 - larg / 2 - 20
        if u > 0:
            d.line((x0, 478, x0 + (larg + 40) * u, 478), fill=OURO + (255,), width=12)
        oc = suave(tl, t0 + 0.4, t0 + 1.0)
        _bloco(d, cena.get("correcao", "").upper(), fonte(64), 650, OURO, oc, 1500)
    return img


def c_corte(cena, tl, dur, ctx):
    """Corte vertical em camadas, de cima (0) até "fundo"; um marcador desce até "ate" durante a cena.
    "camadas": [{"nome": "ÁGUA", "topo": 0, "base": 1940, "cor": [20, 40, 60]}, ...]
    O nome e a medida ficam dentro de cada camada, nunca soltos na tela."""
    img = _fundo()
    d = Draw(img)
    topo_px, base_px = 140, 1000
    fundo = float(cena.get("fundo", 1))
    esc = (base_px - topo_px) / fundo
    x0, x1 = 420, 1500
    unidade = cena.get("unidade", "m")
    for k, cam in enumerate(cena.get("camadas", [])):
        oc = suave(tl, 0.15 * k, 0.15 * k + 0.5)
        y0 = topo_px + cam["topo"] * esc
        y1 = topo_px + cam["base"] * esc
        cor = tuple(cam.get("cor", (40, 50, 45)))
        d.rectangle((x0, y0, x1, y1), fill=cor + (int(255 * oc),))
        # camada clara (sal, areia) leva letra escura, senão o nome some
        letra = (20, 24, 22) if 0.299 * cor[0] + 0.587 * cor[1] + 0.114 * cor[2] > 150 else CLARO
        if y1 - y0 > 44:
            d.text((x0 + 30, (y0 + y1) / 2), cam["nome"].upper(), font=fonte(34), anchor="lm", fill=letra + (int(235 * oc),))
            d.text((x1 - 30, (y0 + y1) / 2), f"{_milhar(cam['topo'])} a {_milhar(cam['base'])} {unidade}",
                   font=fonte(28, False), anchor="rm", fill=letra + (int(200 * oc),))
    # marcador: a protagonista descendo (linha ouro com ponta)
    alvo = float(cena.get("ate", fundo))
    u = suave(tl, 0.6, max(1.2, dur - 1.0))
    y = topo_px + alvo * esc * u
    xm = (x0 + x1) / 2
    d.line((xm, topo_px - 40, xm, y), fill=OURO + (255,), width=6)
    d.ellipse((xm - 16, y - 16, xm + 16, y + 16), fill=OURO + (255,))
    if cena.get("rotulo_marcador"):
        d.text((xm + 30, y), cena["rotulo_marcador"].upper(), font=fonte(32), anchor="lm", fill=OURO + (255,))
    return img


DESCIDA = {"capitulo": c_capitulo, "numero": c_numero, "tela": c_tela, "corte": c_corte}
