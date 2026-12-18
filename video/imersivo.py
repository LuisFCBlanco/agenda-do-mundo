"""Formato imersivo para o YouTube: 16:9 em tela cheia, cada cena ocupa o quadro inteiro e a
câmera anda devagar (aproximação lenta), como num documentário. Sem painel fixo nem lista de
capítulos na tela: o nome da parte aparece só quando ela começa.

Usado quando o episódio tem "formato": "imersivo". Chamado pelo serie.py.
Mesma voz (Piper ou Kokoro), mesma trilha e mesma legenda dos outros formatos.
"""

import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from functools import lru_cache

import montar
from montar import CLARO, FPS, OURO, caixa_texto, colar, fonte, suave
from serie import CINZA, VERMELHO, Draw, chama

sprite_brilho = lru_cache(maxsize=64)(montar.sprite_brilho)   # o mesmo brilho serve a todos os quadros


def _desloca(xy, dx, dy):
    if isinstance(xy[0], (tuple, list)):
        return [(p[0] + dx, p[1] + dy) for p in xy]
    return [v + (dx if i % 2 == 0 else dy) for i, v in enumerate(xy)]


def _caixa(xy):
    pts = xy if isinstance(xy[0], (tuple, list)) else list(zip(xy[0::2], xy[1::2]))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


class Mistura(ImageDraw.ImageDraw):
    """ImageDraw que mistura cores semitransparentes com o fundo (o padrão do PIL as substitui,
    e uma caixa com 15% de branco saía branca). Cores opacas seguem o caminho normal."""

    def __init__(self, img):
        super().__init__(img)
        self._img = img

    @staticmethod
    def _transp(*cores):
        return any(isinstance(c, tuple) and len(c) == 4 and c[3] < 255 for c in cores)

    def _camada(self, nome, xy, caixa, args, kw):
        pad = 6 + int(kw.get("width") or 0)
        x0, y0 = max(int(caixa[0]) - pad, 0), max(int(caixa[1]) - pad, 0)
        x1, y1 = min(int(caixa[2]) + pad + 1, self._img.width), min(int(caixa[3]) + pad + 1, self._img.height)
        if x1 <= x0 or y1 <= y0:
            return
        cam = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
        getattr(ImageDraw.ImageDraw, nome)(ImageDraw.Draw(cam), _desloca(xy, -x0, -y0) if nome != "text" else (xy[0] - x0, xy[1] - y0), *args, **kw)
        self._img.alpha_composite(cam, (x0, y0))

    def text(self, xy, texto, fill=None, **kw):
        if fill is not None and len(fill) == 4 and fill[3] < 4:
            return
        if not self._transp(fill):
            return super().text(xy, texto, fill=fill, **kw)
        caixa = self.textbbox(xy, texto, font=kw.get("font"), anchor=kw.get("anchor"))
        self._camada("text", xy, caixa, (texto,), dict(kw, fill=fill))


def _metodo(nome):
    original = getattr(ImageDraw.ImageDraw, nome)

    def f(self, xy, *args, **kw):
        if not self._transp(kw.get("fill"), kw.get("outline")):
            return original(self, xy, *args, **kw)
        if kw.get("fill") is not None and len(kw["fill"]) == 4 and kw["fill"][3] < 2 and kw.get("outline") is None:
            return
        self._camada(nome, xy, _caixa(xy), args, kw)
    return f


for _n in ("rectangle", "rounded_rectangle", "ellipse", "polygon", "line", "pieslice", "arc"):
    setattr(Mistura, _n, _metodo(_n))
Draw = Mistura

HW, HH = 1920, 1080
ZOOM = 0.06   # quanto a câmera aproxima ao longo de uma cena


def serif(tam, italico=False, negrito=False):
    nome = "DejaVuSerif-Bold.ttf" if negrito else ("DejaVuSerif-Italic.ttf" if italico else "DejaVuSerif.ttf")
    for p in ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype"):
        c = os.path.join(p, nome)
        if os.path.exists(c):
            return ImageFont.truetype(c, tam)
    return fonte(tam, negrito)


def gradiente(topo, baixo, h=HH, w=HW):
    y = np.linspace(0, 1, h)[:, None, None]
    arr = np.broadcast_to(np.array(topo) + (np.array(baixo) - np.array(topo)) * y, (h, w, 3))
    return Image.fromarray(arr.astype(np.uint8)).convert("RGBA")


def estrelas(img, n, y_max, seed, t, o=1.0):
    rng = np.random.default_rng(seed)
    d = Draw(img)
    for _ in range(n):
        x, y = rng.uniform(0, img.width), rng.uniform(0, y_max)
        b = rng.uniform(0.3, 1) * (0.75 + 0.25 * math.sin(t * rng.uniform(1, 3) + x))
        r = rng.choice([1, 1, 1.5, 2])
        d.ellipse((x - r, y - r, x + r, y + r), fill=(230, 235, 255, int(255 * b * o)))


def legenda_local(d, texto, t0, t, x=90, y=80):
    """Texto de lugar e data que aparece letra a letra no canto, como em documentário."""
    if t < t0:
        return
    n = int((t - t0) * 28)
    parte = texto[:n]
    o = 1 - suave(t, t0 + 6, t0 + 7)
    if o <= 0.01:
        return
    d.text((x, y), parte, font=fonte(34, False), fill=(232, 234, 228, int(245 * o)),
           stroke_width=3, stroke_fill=(0, 0, 0, int(190 * o)))
    if n < len(texto) and int(t * 3) % 2 == 0:
        w = d.textlength(parte, font=fonte(34, False))
        d.rectangle((x + w + 4, y + 4, x + w + 18, y + 40), fill=(225, 228, 220, int(200 * o)))


def marca(ctx, k):
    m = ctx["marcas"]
    return m[min(k, len(m) - 1)]


# ---------------------------------------------------------------- cenas

def c_quarto(cena, tl, dur, ctx):
    img = gradiente((10, 14, 26), (22, 20, 28))
    d = Draw(img)
    # janela com a noite de Estocolmo e gelo no vidro
    jx0, jy0, jx1, jy1 = 240, 170, 700, 700
    ceu = gradiente((4, 8, 22), (14, 24, 48), jy1 - jy0, jx1 - jx0)
    estrelas(ceu, 70, jy1 - jy0, 4, tl)
    img.alpha_composite(ceu, (jx0, jy0))
    d = Draw(img)
    d.rectangle((jx0, jy0, jx1, jy1), outline=(70, 62, 58, 255), width=16)
    d.line(((jx0 + jx1) / 2, jy0, (jx0 + jx1) / 2, jy1), fill=(70, 62, 58, 255), width=12)
    d.line((jx0, (jy0 + jy1) / 2, jx1, (jy0 + jy1) / 2), fill=(70, 62, 58, 255), width=12)
    for i in range(40):
        rx = jx0 + 10 + (i * 37) % (jx1 - jx0 - 20)
        d.line((rx, jy1 - 12, rx + 14, jy1 - 40 - (i * 13) % 50), fill=(210, 225, 240, 70), width=3)
    d.rectangle((0, 880, HW, HH), fill=(30, 24, 24, 255))
    # a menina entra pela direita
    andar = suave(tl, 0.4, 4.5)
    x = 1500 - 330 * andar
    luz = suave(tl, 0.0, 1.5)
    colar(img, sprite_brilho(120, (255, 170, 90), 1.0), x, 330, 0.55 * luz)
    colar(img, sprite_brilho(300, (255, 150, 70), 0.6), x, 600, 0.35 * luz)
    d = Draw(img)
    d.polygon([(x - 70, 470), (x + 70, 470), (x + 150, 930), (x - 150, 930)], fill=(236, 232, 226, 255))
    d.polygon([(x - 70, 480), (x - 150, 700), (x - 112, 712), (x - 40, 520)], fill=(226, 222, 216, 255))
    d.polygon([(x + 70, 480), (x + 150, 700), (x + 112, 712), (x + 40, 520)], fill=(226, 222, 216, 255))
    d.rectangle((x - 86, 590, x + 86, 618), fill=(190, 40, 46, 255))
    d.ellipse((x - 58, 330, x + 58, 450), fill=(232, 196, 168, 255))
    d.rectangle((x - 26, 440, x + 26, 478), fill=(232, 196, 168, 255))
    d.ellipse((x - 92, 318, x + 92, 360), fill=(56, 104, 64, 255))
    for j, dx in enumerate((-66, -33, 0, 33, 66)):
        topo = 268 - (12 if dx == 0 else 0)
        d.rectangle((x + dx - 7, topo, x + dx + 7, 336), fill=(250, 246, 236, 255))
    for j, dx in enumerate((-66, -33, 0, 33, 66)):
        topo = 268 - (12 if dx == 0 else 0)
        chama(img, x + dx, topo - 4, 40, tl, luz, semente=j)
    d = Draw(img)
    legenda_local(d, cena.get("local", ""), 0.6, tl)
    return img


def pagina(d, cx, cy, numero, linha, cor_topo, o, esc=1.0):
    a = int(255 * o)
    w, h = 360 * esc, 430 * esc
    d.rounded_rectangle((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), 26, fill=(242, 238, 228, a))
    d.rounded_rectangle((cx - w / 2, cy - h / 2, cx + w / 2, cy - h / 2 + 90 * esc), 26, fill=cor_topo + (a,))
    d.rectangle((cx - w / 2, cy - h / 2 + 60 * esc, cx + w / 2, cy - h / 2 + 90 * esc), fill=cor_topo + (a,))
    d.text((cx, cy - h / 2 + 45 * esc), "DEZEMBRO", font=fonte(int(40 * esc)), anchor="mm", fill=(255, 255, 255, a))
    d.text((cx, cy + 20 * esc), str(numero), font=fonte(int(190 * esc)), anchor="mm", fill=(30, 30, 34, a))
    d.text((cx, cy + 150 * esc), linha, font=fonte(int(32 * esc), False), anchor="mm", fill=(80, 80, 86, a))


def c_dois_dias(cena, tl, dur, ctx):
    img = gradiente((8, 11, 20), (16, 20, 30))
    d = Draw(img)
    o1 = suave(tl, 0.0, 0.6)
    o2 = suave(tl, marca(ctx, 1) - 0.2, marca(ctx, 1) + 0.4)
    pagina(d, 640, 500, 13, "noite de Luzia", (98, 150, 194), o1)
    pagina(d, 1280, 500, 21, "noite mais longa", VERMELHO, o2)
    p = suave(tl, marca(ctx, 1) + 0.6, marca(ctx, 1) + 2.0)
    if p > 0:
        pts = [(640 + 640 * u, 250 - 120 * math.sin(math.pi * u)) for u in np.linspace(0, p, 40)]
        d.line(pts, fill=OURO + (255,), width=8)
        if p > 0.98:
            d.text((960, 100), "faltam 8 dias", font=fonte(56), anchor="mm", fill=OURO + (255,))
    o3 = suave(tl, marca(ctx, 2), marca(ctx, 2) + 0.5)
    if o3 > 0:
        d.text((640, 790), "erro?", font=fonte(64), anchor="mm", fill=CLARO + (int(255 * o3),))
    return img


def c_poema(cena, tl, dur, ctx):
    img = gradiente((18, 14, 12), (30, 24, 18))
    colar(img, sprite_brilho(260, (255, 200, 120), 0.5), 960, 480, 0.35)
    d = Draw(img)
    o = suave(tl, 0.0, 0.8)
    x0, y0, x1, y1 = 460, 150, 1460, 820
    d.rounded_rectangle((x0, y0, x1, y1), 18, fill=(232, 216, 178, int(255 * o)))
    d.rounded_rectangle((x0 + 18, y0 + 18, x1 - 18, y1 - 18), 10, outline=(170, 140, 96, int(200 * o)), width=3)
    tinta = (60, 42, 28)
    l1 = suave(tl, marca(ctx, 1), marca(ctx, 1) + 0.8)
    d.text((960, 300), "A Nocturnall upon S. Lucies day,", font=serif(54, italico=True), anchor="mm",
           fill=tinta + (int(255 * o * max(l1, 0.15)),))
    l2 = suave(tl, marca(ctx, 2) - 0.2, marca(ctx, 2) + 0.6)
    d.text((960, 390), "Being the shortest day", font=serif(66, negrito=True), anchor="mm",
           fill=tinta + (int(255 * o * max(l2, 0.15)),))
    if l2 > 0:
        w = d.textlength("Being the shortest day", font=serif(66, negrito=True))
        sub = suave(tl, marca(ctx, 2) + 0.8, marca(ctx, 2) + 1.8)
        d.line((960 - w / 2, 438, 960 - w / 2 + w * sub, 438), fill=(178, 40, 40, int(255 * o)), width=6)
        d.text((960, 520), "o dia mais curto do ano", font=serif(44, italico=True), anchor="mm",
               fill=(120, 40, 34, int(255 * l2)))
    d.text((960, 700), "John Donne", font=serif(40), anchor="mm", fill=tinta + (int(200 * o * l1),))
    legenda_local(d, cena.get("local", ""), marca(ctx, 1), tl)
    return img


def c_engano(cena, tl, dur, ctx):
    img = gradiente((6, 12, 24), (10, 26, 40))
    d = Draw(img)
    o = suave(tl, 0.0, 0.6)
    # mar entre os dois
    for k in range(6):
        pts = [(560 + x, 470 + k * 26 + 12 * math.sin(x / 40 + tl * 2 + k)) for x in range(0, 800, 10)]
        d.line(pts, fill=(80, 140, 190, int(120 * o)), width=3)
    for x, nome in ((420, "Suécia"), (1500, "Inglaterra")):
        colar(img, sprite_brilho(22, (255, 190, 100), 1.0), x, 400, o)
        d = Draw(img)
        d.text((x, 500), nome, font=fonte(58), anchor="mm", fill=CLARO + (int(255 * o),))
    d.text((960, 720), "o mesmo engano", font=fonte(80), anchor="mm", fill=OURO + (int(255 * o),))
    r = suave(tl, marca(ctx, 1), marca(ctx, 1) + 0.6)
    if r > 0:
        w = d.textlength("engano", font=fonte(80))
        xe = 960 + d.textlength("o mesmo engano", font=fonte(80)) / 2 - w
        d.line((xe - 10, 722, xe - 10 + (w + 20) * r, 714), fill=VERMELHO + (255,), width=10)
        d.text((960, 850), "ou não era?", font=fonte(64), anchor="mm", fill=CLARO + (int(255 * r),))
    return img


def cartao(img, cx, cy, ang, titulo, desenho, o):
    if o <= 0.01:
        return
    c = Image.new("RGBA", (420, 360), (0, 0, 0, 0))
    d = Draw(c)
    d.rectangle((10, 10, 410, 350), fill=(246, 242, 232, 255))
    desenho(d)
    d.text((210, 300), titulo, font=fonte(32), anchor="mm", fill=(40, 40, 44, 255))
    d.ellipse((196, 0, 224, 28), fill=(200, 40, 40, 255))
    c = c.rotate(ang, resample=Image.BICUBIC, expand=True)
    a = np.asarray(c.getchannel("A"), float) * o
    c.putalpha(Image.fromarray(a.astype(np.uint8)))
    queda = (1 - o) * 60
    img.alpha_composite(c, (int(cx - c.width / 2), int(cy - c.height / 2 - queda)))


def ic_tumulo(d):
    d.pieslice((70, 90, 350, 370), 180, 360, fill=(90, 120, 80, 255))
    d.rectangle((70, 228, 350, 240), fill=(60, 60, 60, 255))
    d.polygon([(150, 225), (205, 170), (215, 178), (165, 228)], fill=(255, 210, 120, 255))
    d.rectangle((182, 180, 238, 196), fill=(30, 30, 30, 255))


def ic_livro(d):
    d.rectangle((90, 60, 330, 250), fill=(222, 206, 170, 255), outline=(120, 96, 60, 255), width=4)
    d.line((210, 60, 210, 250), fill=(120, 96, 60, 255), width=3)
    d.text((150, 120), "354", font=fonte(46), anchor="mm", fill=(120, 40, 34, 255))
    d.text((270, 120), "XXV", font=serif(38), anchor="mm", fill=(60, 42, 28, 255))
    for y in (170, 195, 220):
        d.line((110, y, 195, y), fill=(140, 120, 90, 255), width=3)
        d.line((225, y, 310, y), fill=(140, 120, 90, 255), width=3)


def ic_relogio(d):
    d.ellipse((120, 50, 300, 230), outline=(40, 40, 44, 255), width=8)
    d.line((210, 140, 210, 80), fill=(40, 40, 44, 255), width=8)
    d.line((210, 140, 255, 160), fill=(200, 40, 40, 255), width=6)
    d.text((210, 255), "11 min", font=fonte(30), anchor="mm", fill=(200, 40, 40, 255))


def c_pistas(cena, tl, dur, ctx):
    img = gradiente((92, 66, 44), (70, 50, 34))
    rng = np.random.default_rng(9)
    ruido = (rng.random((HH // 4, HW // 4)) * 40).astype(np.uint8)
    pontos = Image.fromarray(ruido).resize((HW, HH)).convert("L")
    img.alpha_composite(Image.merge("RGBA", (pontos, pontos, pontos, pontos.point(lambda v: v // 2))))
    pos = [(470, 420, -6), (960, 470, 4), (1450, 420, -3)]
    titulos = ["Irlanda, 3100 a.C.", "Roma, ano 354", "um erro de 1000 anos"]
    icones = [ic_tumulo, ic_livro, ic_relogio]
    oks = [suave(tl, marca(ctx, k + 1) - 0.1, marca(ctx, k + 1) + 0.5) for k in range(3)]
    fio = suave(tl, marca(ctx, 3) + 1.5, marca(ctx, 3) + 3.0)
    if fio > 0:
        d = Draw(img)
        pts = [(p[0], p[1] - 180) for p in pos]
        seg = fio * 2
        for k in range(2):
            u = min(1, max(0, seg - k))
            if u > 0:
                (ax, ay), (bx, by) = pts[k], pts[k + 1]
                d.line((ax, ay, ax + (bx - ax) * u, ay + (by - ay) * u + 30 * math.sin(math.pi * u)),
                       fill=(200, 30, 30, 255), width=5)
    oh = suave(tl, 0.2, 0.8)
    Draw(img).text((960, 120), "três pistas", font=serif(64, italico=True), anchor="mm", fill=(250, 240, 220, int(230 * oh)))
    for (x, y, ang), tit, ic, o in zip(pos, titulos, icones, oks):
        cartao(img, x, y, ang, tit, ic, o)
    return img


def pinheiro(d, x, y, esc, t):
    for k in range(4):
        w = (220 - k * 45) * esc
        topo = y - (120 + k * 95) * esc
        d.polygon([(x - w, topo + 130 * esc), (x + w, topo + 130 * esc), (x, topo - 30 * esc)], fill=(40, 110, 64, 255))
    d.rectangle((x - 18 * esc, y, x + 18 * esc, y + 50 * esc), fill=(100, 70, 40, 255))
    rng = np.random.default_rng(2)
    for _ in range(26):
        u = rng.uniform(0.1, 0.95)
        py = y - u * 420 * esc
        px = x + rng.uniform(-1, 1) * (1 - u) * 200 * esc
        on = 0.5 + 0.5 * math.sin(t * 4 + px)
        cor = [(255, 80, 80), (255, 220, 90), (120, 200, 255)][int(px) % 3]
        d.ellipse((px - 7, py - 7, px + 7, py + 7), fill=cor + (int(120 + 135 * on),))


def c_brasil(cena, tl, dur, ctx):
    esq = gradiente((120, 190, 235), (250, 220, 160), HH, HW // 2)
    colar(esq, sprite_brilho(60, (255, 245, 200), 1.0), 760, 180, 1.0)
    d = Draw(esq)
    d.rectangle((0, 860, HW // 2, HH), fill=(190, 160, 110, 255))
    pinheiro(d, 420, 860, 1.0, tl)
    d.text((480, 120), "dezembro", font=fonte(62), anchor="mm", fill=(30, 40, 60, 255))
    d.text((480, 190), "Natal no verão, 30 °C", font=fonte(40, False), anchor="mm", fill=(30, 40, 60, 255))
    dir_ = gradiente((6, 10, 24), (24, 22, 40), HH, HW // 2)
    estrelas(dir_, 90, 700, 7, tl)
    d = Draw(dir_)
    d.rectangle((0, 860, HW // 2, HH), fill=(30, 26, 22, 255))
    colar(dir_, sprite_brilho(110, (255, 140, 60), 0.9), 480, 760, 0.7)
    d = Draw(dir_)
    for k in range(5):
        d.line((380 + k * 50, 880, 560 - k * 40, 830), fill=(90, 60, 36, 255), width=16)
    for j, dx in enumerate((-60, -20, 20, 60, 0)):
        chama(dir_, 480 + dx, 840, 150 if dx == 0 else 100, tl, 1.0, semente=j)
    d = Draw(dir_)
    d.text((480, 120), "junho", font=fonte(62), anchor="mm", fill=CLARO + (255,))
    d.text((480, 190), "fogueira no inverno", font=fonte(40, False), anchor="mm", fill=CLARO + (255,))
    img = Image.new("RGBA", (HW, HH))
    p = suave(tl, 0.0, 0.9)
    img.alpha_composite(esq, (int(-HW // 2 * (1 - p)), 0))
    img.alpha_composite(dir_, (int(HW // 2 + HW // 2 * (1 - p)), 0))
    Draw(img).line((HW // 2, 0, HW // 2, HH), fill=(0, 0, 0, 255), width=6)
    return img


def c_pergunta(cena, tl, dur, ctx):
    amanhecer = suave(tl, 0.0, dur)
    img = gradiente((4, 8, 20), (int(30 + 60 * amanhecer), int(26 + 30 * amanhecer), int(46 + 10 * amanhecer)))
    estrelas(img, 160, 700, 12, tl, 1 - 0.5 * amanhecer)
    colar(img, sprite_brilho(90, (255, 170, 90), 0.8), 1240, 900 - 60 * amanhecer, 0.5 + 0.3 * amanhecer)
    d = Draw(img)
    d.rectangle((0, 860, HW, HH), fill=(10, 12, 14, 255))
    for k in range(14):
        x = k * 150
        d.polygon([(x - 90, 862), (x + 10, 800 - (k * 37) % 60), (x + 120, 862)], fill=(10, 12, 14, 255))
    ot = suave(tl, dur - 3.2, dur - 2.4)
    oq = suave(tl, marca(ctx, 1), marca(ctx, 1) + 0.6) * (1 - ot)
    if oq > 0.01:
        d.text((960, 380), "O que o céu faz em dezembro?", font=fonte(84), anchor="mm", fill=CLARO + (int(255 * oq),))
    if ot > 0:
        sombra = Image.new("RGBA", (HW, HH), (0, 0, 0, int(200 * ot)))
        img.alpha_composite(sombra)
        d = Draw(img)
        d.text((960, 430), cena.get("selo", "FESTAS · episódio 1"), font=fonte(44), anchor="mm",
               fill=OURO + (int(255 * ot),))
        d.text((960, 540), cena.get("titulo", ""), font=fonte(110), anchor="mm", fill=CLARO + (int(255 * ot),))
        d.text((960, 660), "Agenda do Mundo", font=fonte(38, False), anchor="mm", fill=CINZA + (int(255 * ot),))
    return img


CENAS = {"quarto": c_quarto, "dois_dias": c_dois_dias, "poema": c_poema, "engano": c_engano,
         "pistas": c_pistas, "brasil": c_brasil, "pergunta": c_pergunta}

from imersivo_cenas import NOVAS   # noqa: E402  (cenas do vídeo longo)
CENAS.update(NOVAS)
from regional import REGIONAIS   # noqa: E402  (bloco "O mesmo dia no Brasil" com roupa regional)
CENAS.update(REGIONAIS)


def camera(img, u, sentido):
    """Aproxima devagar; sentido alterna o ponto de fuga entre as cenas para não cansar."""
    s = 1 + ZOOM * u
    w, h = HW / s, HH / s
    cx = HW / 2 + sentido * (HW - w) / 2 * 0.6
    cy = HH / 2
    caixa = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    return img.resize((HW, HH), Image.BILINEAR, box=caixa)


def _cy_legenda(d, texto, f, larg_max=1500, base=1048):
    """Centro vertical para a legenda terminar sempre acima de base, com 1, 2 ou 3 linhas."""
    n, atual = 1, ""
    for p in texto.split():
        teste = (atual + " " + p).strip()
        if d.textlength(teste, font=f) <= larg_max:
            atual = teste
        else:
            n += 1; atual = p
    return base - (f.size * 1.25 * n) / 2 - 16


def quadros(ep, cenas, total, so=None):
    f_leg = fonte(44)
    preto = Image.new("RGBA", (HW, HH), (0, 0, 0, 255))
    n = int(total * FPS)
    for k in (sorted(so) if so else range(n)):
        t = k / FPS
        i = max(j for j, c in enumerate(cenas) if c["ini"] <= t or j == 0)
        c = cenas[i]
        fim = cenas[i + 1]["ini"] if i + 1 < len(cenas) else total
        tl, dur = t - c["ini"], fim - c["ini"]
        ctx = {"marcas": [f["ini"] - c["ini"] for f in c["falas_t"]] or [0.0]}
        img = camera(CENAS[c["visual"]](c, tl, dur, ctx), min(1, tl / max(dur, 0.1)), (-1, 1)[i % 2])
        # passagem entre cenas: escurece rápido e volta (corte de documentário)
        o = suave(tl, 0.0, 0.25) * (1 - suave(tl, dur - 0.2, dur)) if i + 1 < len(cenas) else suave(tl, 0, 0.25)
        if o < 0.999:
            img = Image.blend(preto, img, o)
        d = Draw(img)
        if c.get("parte"):
            op = suave(tl, 0.4, 1.0) * (1 - suave(tl, 3.6, 4.2))
            if op > 0.01:
                # título do capítulo logo acima da legenda, para nunca ficar por baixo dela
                ativas = [f for f in c["falas_t"] if f["ini"] - 0.08 <= t <= f["fim"] + 0.15]
                topo = min((2 * _cy_legenda(d, f["texto"], f_leg) - 1048 for f in ativas), default=1000)
                caixa_texto(d, c["parte"], fonte(36), HW / 2, topo - 52, OURO, (0, 0, 0, 170), op, 1500)
        for f in c["falas_t"]:
            if f["ini"] - 0.08 <= t <= f["fim"] + 0.15:
                of = suave(t, f["ini"] - 0.08, f["ini"] + 0.08) * (1 - suave(t, f["fim"] + 0.02, f["fim"] + 0.15))
                caixa_texto(d, f["texto"], f_leg, HW / 2, _cy_legenda(d, f["texto"], f_leg), CLARO, (0, 0, 0, 150), of, 1500)
        d.text((HW - 40, 40), "Agenda do Mundo", font=fonte(26, False), anchor="ra", fill=(235, 235, 230, 110))
        yield img.convert("RGB").tobytes()
