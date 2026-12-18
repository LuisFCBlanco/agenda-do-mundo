"""Monta os episódios das séries que não são o Céu (Festas, Economia, Ciência, Natureza, Culturas).

Mesmo jeito do montar.py: roteiro em video/episodios/<id>.json, voz sintética aberta (Piper),
imagens desenhadas aqui mesmo por programa (globo com dia e noite calculados, velas, cartões,
tábua de argila...), sem foto nem som de terceiros. Todo vídeo leva o selo da série no alto e
termina num cartão com a data do próximo capítulo.

Uso:
    python video/serie.py video/episodios/festas-01.json --modelo vozes/pt_BR-faber-medium.onnx
Sem --modelo, monta com silêncio no lugar da voz (só para conferir imagem e tempos).
"""

import argparse
import json
import math
import os
import re
import subprocess
import sys
import wave
from datetime import datetime, timedelta

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from montar import (CLARO, FPS, H, OURO, SR, VERDE, W, caixa_texto, colar, envelope, fonte,  # noqa: E402
                    linha_do_tempo, sprite_brilho, srt, suave)
from moldes import subsolar  # noqa: E402

CINZA = (151, 166, 157)
VERMELHO = (225, 90, 70)
PRATA = (196, 204, 210)
LEG_Y = 1400          # centro da legenda (fora da faixa de botões das redes)
GLOBO = (W / 2, 790, 370)  # centro x, centro y, raio
DADOS = os.path.join(os.path.dirname(__file__), "dados", "paises.json")


class Desenho(ImageDraw.ImageDraw):
    """ImageDraw que não escreve texto quase transparente (isso abriria buracos na camada)."""

    def text(self, xy, texto, fill=None, **kw):
        if fill is not None and len(fill) == 4 and fill[3] < 4:
            return
        super().text(xy, texto, fill=fill, **kw)


def Draw(img):
    return Desenho(img)


# ---------------------------------------------------------------- fundo e selo

def fundo():
    y = np.linspace(0, 1, H)[:, None, None]
    topo, baixo = np.array([6, 9, 16]), np.array([14, 22, 30])
    arr = np.broadcast_to(topo + (baixo - topo) * y, (H, W, 3)).astype(np.uint8)
    return Image.fromarray(arr).convert("RGBA")


def selo(d, ep, cor):
    texto = ep["selo"]
    f = fonte(34)
    larg = d.textlength(texto, font=f)
    d.rounded_rectangle((W / 2 - larg / 2 - 26, 118, W / 2 + larg / 2 + 26, 178), 30,
                        fill=(10, 14, 22, 200), outline=cor + (200,), width=2)
    d.text((W / 2, 148), texto, font=f, anchor="mm", fill=cor + (255,))


# ---------------------------------------------------------------- globo

class Globo:
    def __init__(self):
        dados = json.load(open(DADOS, encoding="utf-8"))
        self.polis = [np.array(p, float) for p in dados["poligonos"]]
        self.cache = {}

    @staticmethod
    def proj(lat0, lon0, R, lat, lon):
        la0, lo0 = math.radians(lat0), math.radians(lon0)
        la, lo = np.radians(lat), np.radians(lon)
        cosc = np.sin(la0) * np.sin(la) + np.cos(la0) * np.cos(la) * np.cos(lo - lo0)
        x = np.cos(la) * np.sin(lo - lo0)
        y = np.cos(la0) * np.sin(la) - np.sin(la0) * np.cos(la) * np.cos(lo - lo0)
        return R * x, -R * y, cosc

    def disco(self, lat0, lon0, quando_utc, R):
        chave = (round(lat0, 2), round(lon0, 2), quando_utc, R)
        if chave in self.cache:
            return self.cache[chave]
        if len(self.cache) > 60:
            self.cache.clear()
        lado = 2 * R + 8
        c = lado / 2
        img = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
        d = Draw(img)
        d.ellipse((c - R, c - R, c + R, c + R), fill=(18, 40, 62, 255))
        for p in self.polis:
            x, y, cs = self.proj(lat0, lon0, R, p[:, 1], p[:, 0])
            vis = cs > 0
            if vis.sum() < 3:
                continue
            pts = list(zip(c + x[vis], c + y[vis]))
            d.polygon(pts, fill=(52, 92, 78, 255), outline=(98, 194, 163, 120))
        # lado da noite, calculado para o instante
        dec, slon = subsolar(quando_utc)
        la0, lo0 = math.radians(lat0), math.radians(lon0)
        yy, xx = np.mgrid[0:lado, 0:lado]
        X, Y = (xx - c) / R, (c - yy) / R
        dentro = X ** 2 + Y ** 2 <= 1
        Z = np.sqrt(np.clip(1 - X ** 2 - Y ** 2, 0, 1))
        lat = np.arcsin(np.clip(Z * math.sin(la0) + Y * math.cos(la0), -1, 1))
        lon = lo0 + np.arctan2(X, Z * math.cos(la0) - Y * math.sin(la0))
        cosz = (np.sin(lat) * math.sin(math.radians(dec)) +
                np.cos(lat) * math.cos(math.radians(dec)) * np.cos(lon - math.radians(slon)))
        escuro = np.clip(0.5 - cosz * 6, 0, 1) * 0.78 * dentro
        sombra = np.zeros((lado, lado, 4), np.uint8)
        sombra[..., 2] = 14
        sombra[..., 3] = (escuro * 255).astype(np.uint8)
        img.alpha_composite(Image.fromarray(sombra, "RGBA"))
        d = Draw(img)
        d.ellipse((c - R, c - R, c + R, c + R), outline=(98, 194, 163, 190), width=3)
        self.cache[chave] = img
        return img


GLOBO_OBJ = None
VELA = None


def hora_utc(texto, fuso=-3):
    return datetime.strptime(texto, "%Y-%m-%d %H:%M") - timedelta(hours=fuso)


def v_globo(camada, cena, tl, dur, ctx):
    global GLOBO_OBJ, VELA
    GLOBO_OBJ = GLOBO_OBJ or Globo()
    VELA = VELA or sprite_brilho(9, (255, 196, 110), 1.0)
    g = cena["globo"]
    cx, cy, R = GLOBO
    lat1, lon1 = g["centro"]
    lat0, lon0 = g.get("de", g["centro"])
    giro = g.get("giro_s", 1.8)
    k = suave(tl, 0.0, giro)
    dlon = (lon1 - lon0 + 180) % 360 - 180
    lat, lon = lat0 + (lat1 - lat0) * k, lon0 + dlon * k
    disco = GLOBO_OBJ.disco(lat, lon, hora_utc(g["quando"]), R)
    camada.alpha_composite(disco, (int(cx - disco.width / 2), int(cy - disco.height / 2)))
    d = Draw(camada)
    marcas = ctx["marcas"]
    for i, p in enumerate(g.get("pinos", [])):
        quando_pino = giro * 0.8 + (marcas[p["na_fala"]] if "na_fala" in p else 0.25 * i)
        o = suave(tl, quando_pino, quando_pino + 0.5)
        if o <= 0:
            continue
        x, y, cs = GLOBO_OBJ.proj(lat, lon, R, p["lat"], p["lon"])
        if cs <= 0:
            continue
        x, y = cx + x, cy + y
        colar(camada, VELA, x, y, o)
        f = fonte(38)
        nome = p["nome"]
        larg = d.textlength(nome, font=f)
        lado = p.get("lado", 1)
        x0 = x + 26 if lado > 0 else x - 26 - larg - 28
        x0 = max(14, min(W - larg - 42, x0))
        ly = y + p.get("dy", 0)
        if p.get("dy"):
            d.line((x, y, x0 + (larg + 28 if lado < 0 else 0), ly), fill=OURO + (int(255 * o),), width=2)
        d.rounded_rectangle((x0, ly - 26, x0 + larg + 28, ly + 26), 18, fill=(10, 14, 22, int(215 * o)),
                            outline=OURO + (int(255 * o),), width=2)
        d.text((x0 + 14 + larg / 2, ly), nome, font=f, anchor="mm", fill=CLARO + (int(255 * o),))
    if g.get("nota"):
        d.text((W / 2, cy + R + 50), g["nota"], font=fonte(28, False), anchor="mm",
               fill=CINZA + (int(255 * suave(tl, giro, giro + 0.6)),))
    if cena.get("roma") is not None:
        o = suave(tl, marcas[cena["roma"]], marcas[cena["roma"]] + 0.6)
        rx, ry = cena.get("roma_pos", (850, cy - R + 30))
        roma(camada, rx, ry, 110, o)


# ---------------------------------------------------------------- velas, romã, calendário

def chama(camada, x, y, alt, t, o, semente=0):
    """Chama em forma de gota com tremor; (x, y) é a ponta do pavio."""
    if o <= 0.01 or alt <= 1:
        return
    tremor = 1 + 0.06 * math.sin(t * 13 + semente) + 0.04 * math.sin(t * 21.7 + 2 * semente)
    incl = 4 * math.sin(t * 5.3 + semente)
    a = alt * tremor
    brilho = sprite_brilho(max(4, int(a * 0.22)), (255, 190, 100), 1.0)
    colar(camada, brilho, x, y - a * 0.45, o)
    d = Draw(camada)
    for esc, cor in ((1.0, (255, 160, 60)), (0.72, (255, 215, 120)), (0.42, (255, 248, 215))):
        h, lg = a * esc, a * 0.36 * esc
        base_y = y - a * 0.08 * (1 - esc)
        pts = [(x + incl * esc * 2.2, base_y - h)]
        for i in range(25):
            th = math.pi * (1 - i / 24)
            pts.append((x - lg * math.cos(th) + incl * esc * 0.3, base_y + lg * 0.6 * math.sin(th)))
        d.polygon(pts, fill=cor + (int(255 * o),))


def vela(camada, x, y_base, larg, alt, t, acende, rotulo=None, o=1.0, semente=0):
    d = Draw(camada)
    topo = y_base - alt
    d.rounded_rectangle((x - larg / 2, topo, x + larg / 2, y_base), 10, fill=(236, 228, 210, int(255 * o)))
    d.rectangle((x - larg / 2, topo, x - larg / 2 + larg * 0.18, y_base), fill=(250, 246, 236, int(120 * o)))
    d.line((x, topo, x, topo - 18), fill=(40, 34, 30, int(255 * o)), width=4)
    chama(camada, x, topo - 14, 92 * acende, t, o * min(1, acende * 1.5), semente)
    if rotulo:
        d = Draw(camada)
        for i, linha in enumerate(rotulo.split("\n")):
            d.text((x, y_base + 48 + i * 44), linha, font=fonte(40 if i == 0 else 32, i == 0), anchor="mm",
                   fill=(CLARO if i == 0 else CINZA) + (int(255 * o),))


def v_vela(camada, cena, tl, dur, ctx):
    # fósforo riscando: faísca curta, depois a chama cresce
    if tl < 0.6:
        o = suave(tl, 0.05, 0.15) * (1 - suave(tl, 0.35, 0.6))
        colar(camada, sprite_brilho(10, (255, 230, 180), 1.0), W / 2 + 60 - tl * 100, 520, o)
    acende = suave(tl, 0.3, 1.1)
    vela(camada, W / 2, 1150, 150, 430, tl, acende)


def v_tres_velas(camada, cena, tl, dur, ctx):
    rotulos = cena["velas"]
    for i, r in enumerate(rotulos):
        x = W / 2 + (i - 1) * 300
        vela(camada, x, 1040, 110, 300, tl, suave(tl, 0.3 + 0.55 * i, 1.0 + 0.55 * i), r, 1.0, semente=i * 1.7)
    if cena.get("frase"):
        m = ctx["marcas"][cena.get("frase_na_fala", 0)]
        o = suave(tl, m, m + 0.6)
        d = Draw(camada)
        d.text((W / 2, 430), cena["frase"], font=fonte(62), anchor="mm", fill=OURO + (int(255 * o),))


def roma(camada, cx, cy, r, o):
    if o <= 0.01:
        return
    d = Draw(camada)
    a = int(255 * o)
    d.polygon([(cx - r * 0.22, cy - r * 0.9), (cx - r * 0.12, cy - r * 1.25), (cx, cy - r * 1.0),
               (cx + r * 0.12, cy - r * 1.25), (cx + r * 0.22, cy - r * 0.9)], fill=(150, 40, 40, a))
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(170, 36, 44, a))
    ri = r * 0.78
    d.ellipse((cx - ri, cy - ri * 0.92, cx + ri, cy + ri * 0.92), fill=(246, 222, 196, a))
    rng = np.random.default_rng(4)
    for _ in range(70):
        ang, rad = rng.uniform(0, 2 * math.pi), ri * math.sqrt(rng.uniform(0.02, 0.85))
        x, y = cx + rad * math.cos(ang), cy + rad * math.sin(ang) * 0.9
        s = r * 0.075
        d.ellipse((x - s, y - s * 1.25, x + s, y + s * 1.25), fill=(200, 30, 60, a), outline=(120, 10, 30, a))


def folha(camada, cx, cy, numero, linha1, linha2, esc_y, cor, o):
    if o <= 0.01 or esc_y <= 0.02:
        return
    lg, alt = 560, 640
    topo, base = cy - alt / 2 * esc_y, cy + alt / 2 * esc_y
    d = Draw(camada)
    a = int(255 * o)
    d.rounded_rectangle((cx - lg / 2, topo, cx + lg / 2, base), 30, fill=(240, 236, 226, a))
    d.rounded_rectangle((cx - lg / 2, topo, cx + lg / 2, topo + 120 * esc_y), 30, fill=cor + (a,))
    if esc_y < 0.85:
        return
    d.text((cx, topo + 60), "DEZEMBRO", font=fonte(46), anchor="mm", fill=(20, 24, 30, a))
    d.text((cx, cy + 10), numero, font=fonte(250), anchor="mm", fill=(20, 24, 30, a))
    d.text((cx, base - 120), linha1, font=fonte(36), anchor="mm", fill=(20, 24, 30, a))
    d.text((cx, base - 70), linha2, font=fonte(28, False), anchor="mm", fill=(90, 96, 100, a))


def v_calendario(camada, cena, tl, dur, ctx):
    m = ctx["marcas"]
    troca = m[cena.get("troca_na_fala", 1)]
    antes, depois = cena["antes"], cena["depois"]
    if tl < troca:
        esc = 1 - suave(tl, troca - 0.35, troca)
        folha(camada, W / 2, 780, *antes, esc, OURO, 1.0)
    else:
        esc = suave(tl, troca, troca + 0.35)
        folha(camada, W / 2, 780, *depois, esc, VERDE, 1.0)
    if cena.get("chip"):
        mc = m[cena.get("chip_na_fala", len(m) - 1)]
        o = suave(tl, mc, mc + 0.5)
        if o > 0:
            d = Draw(camada)
            f = fonte(40)
            larg = d.textlength(cena["chip"], font=f)
            d.rounded_rectangle((W / 2 - larg / 2 - 30, 1150, W / 2 + larg / 2 + 30, 1222), 36,
                                fill=(10, 14, 22, int(220 * o)), outline=OURO + (int(255 * o),), width=3)
            d.text((W / 2, 1186), cena["chip"], font=f, anchor="mm", fill=OURO + (int(255 * o),))


# ---------------------------------------------------------------- economia

def tabua(camada, cx, cy, lg, alt, o, semente=1, ceu_feira=None):
    if o <= 0.01:
        return
    a = int(255 * o)
    d = Draw(camada)
    d.rounded_rectangle((cx - lg / 2, cy - alt / 2, cx + lg / 2, cy + alt / 2), int(lg * 0.12),
                        fill=(172, 138, 98, a), outline=(120, 92, 62, a), width=4)
    rng = np.random.default_rng(semente)
    margem = lg * 0.1
    linhas = int(alt / 46)
    for li in range(linhas):
        y = cy - alt / 2 + margem + li * (alt - 2 * margem) / max(1, linhas - 1)
        x = cx - lg / 2 + margem
        while x < cx + lg / 2 - margem - 20:
            s = rng.uniform(9, 16)
            if rng.random() < 0.6:   # cunha deitada
                d.polygon([(x, y - s * 0.5), (x, y + s * 0.5), (x + s * 1.6, y)], fill=(104, 78, 50, a))
            else:                     # cunha em pé
                d.polygon([(x - s * 0.5, y - s * 0.8), (x + s * 0.5, y - s * 0.8), (x, y + s * 0.8)],
                          fill=(104, 78, 50, a))
            x += s * rng.uniform(1.4, 2.6)
    if ceu_feira is not None:
        k_ceu, k_feira = ceu_feira
        meio = cy
        if k_ceu > 0:
            d.rounded_rectangle((cx - lg / 2 + 14, cy - alt / 2 + 14, cx + lg / 2 - 14, meio - 6), int(lg * 0.1),
                                fill=(10, 16, 34, int(235 * o * k_ceu)))
            rng2 = np.random.default_rng(9)
            for _ in range(40):
                x = rng2.uniform(cx - lg / 2 + 40, cx + lg / 2 - 40)
                y = rng2.uniform(cy - alt / 2 + 40, meio - 40)
                s = rng2.uniform(2, 5)
                d.ellipse((x - s, y - s, x + s, y + s), fill=(240, 240, 255, int(255 * o * k_ceu)))
            lx, ly, lr = cx - lg * 0.22, cy - alt * 0.28, 50
            d.ellipse((lx - lr, ly - lr, lx + lr, ly + lr), fill=(245, 238, 210, int(255 * o * k_ceu)))
            d.ellipse((lx - lr + 26, ly - lr - 8, lx + lr + 26, ly + lr - 8), fill=(10, 16, 34, int(255 * o * k_ceu)))
            for px, pr, cor in ((cx + lg * 0.18, 12, (255, 236, 200)), (cx + lg * 0.3, 9, (255, 150, 95))):
                colar(camada, sprite_brilho(pr // 2, cor, 1.0), px, cy - alt * 0.2, o * k_ceu)
            d = Draw(camada)
        if k_feira > 0:
            af = int(255 * o * k_feira)
            d.rounded_rectangle((cx - lg / 2 + 14, meio + 6, cx + lg / 2 - 14, cy + alt / 2 - 14), int(lg * 0.1),
                                fill=(196, 160, 112, int(235 * o * k_feira)))
            # rio: faixa ondulada
            ys = cy + alt * 0.1
            pts = [(x, ys + 10 * math.sin(x / 40)) for x in np.linspace(cx - lg / 2 + 30, cx + lg / 2 - 30, 60)]
            d.line(pts, fill=(70, 130, 170, af), width=14)
            # espigas de cevada
            for i in range(5):
                bx = cx - lg * 0.32 + i * lg * 0.16
                by = cy + alt * 0.4
                d.line((bx, by, bx, by - 120), fill=(130, 100, 40, af), width=4)
                for j in range(6):
                    yy = by - 60 - j * 12
                    for s in (-1, 1):
                        d.ellipse((bx + s * 10 - 8, yy - 6, bx + s * 10 + 8, yy + 6), fill=(214, 172, 70, af))


def tomate(camada, cx, cy, r, o):
    if o <= 0.01:
        return
    a = int(255 * o)
    d = Draw(camada)
    d.ellipse((cx - r, cy - r * 0.88, cx + r, cy + r * 0.88), fill=(214, 52, 40, a))
    d.ellipse((cx - r * 0.55, cy - r * 0.62, cx - r * 0.15, cy - r * 0.25), fill=(240, 120, 100, int(a * 0.6)))
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r * (0.42 if i % 2 == 0 else 0.14)
        pts.append((cx + rr * math.cos(ang) * 1.3, cy - r * 0.8 + rr * math.sin(ang) * 0.6))
    d.polygon(pts, fill=(60, 140, 60, a))
    d.line((cx, cy - r * 0.85, cx + 6, cy - r * 1.12), fill=(60, 120, 50, a), width=8)


def v_tabua_tomate(camada, cena, tl, dur, ctx):
    m = ctx["marcas"]
    corte = m[cena.get("tomate_na_fala", 1)] if len(m) > 1 else dur * 0.55
    k = suave(tl, corte - 0.2, corte + 0.6)
    cx = W / 2 - 230 * k
    esc = 1 - 0.35 * k
    tabua(camada, cx, 760, 520 * esc, 680 * esc, 1.0)
    tomate(camada, W / 2 + 260, 760, 150, k)
    d = Draw(camada)
    d.text((cx, 760 + 680 * esc / 2 + 50), cena.get("rotulo_tabua", ""), font=fonte(34), anchor="mm",
           fill=CLARO + (int(255 * k),))
    d.text((W / 2 + 260, 1000), cena.get("rotulo_tomate", ""), font=fonte(34), anchor="mm",
           fill=CLARO + (int(255 * k),))


def v_tabua_dividida(camada, cena, tl, dur, ctx):
    m = ctx["marcas"]
    kc = suave(tl, m[cena.get("ceu_na_fala", 1)] - 0.1, m[cena.get("ceu_na_fala", 1)] + 0.6)
    kf = suave(tl, m[cena.get("feira_na_fala", 2)] - 0.1, m[cena.get("feira_na_fala", 2)] + 0.6)
    tabua(camada, W / 2, 790, 640, 760, 1.0, 2, (kc, kf))
    d = Draw(camada)
    d.text((W / 2, 370), cena.get("rotulo_ceu", ""), font=fonte(38), anchor="mm", fill=OURO + (int(255 * kc),))
    d.text((W / 2, 1210), cena.get("rotulo_feira", ""), font=fonte(38), anchor="mm", fill=OURO + (int(255 * kf),))
    if cena.get("nota"):
        d.text((W / 2, 1262), cena["nota"], font=fonte(28, False), anchor="mm",
               fill=CINZA + (int(255 * suave(tl, 0.3, 1.0)),))


def num_parcial(valor, k):
    """'R$ 5,74' com k=0.5 vira 'R$ 2,87': conta subindo até o número."""
    m = re.search(r"\d+(?:,\d+)?", valor)
    if not m or k >= 1:
        return valor
    alvo = float(m.group().replace(",", "."))
    casas = len(m.group().split(",")[1]) if "," in m.group() else 0
    atual = f"{alvo * k:.{casas}f}".replace(".", ",")
    return valor[:m.start()] + atual + valor[m.end():]


def v_carta(camada, cena, tl, dur, ctx):
    c = cena["carta"]
    cor = tuple(c.get("cor", OURO))
    o = suave(tl, 0.1, 0.6)
    k = suave(tl, 0.3, 1.6)
    d = Draw(camada)
    x0, x1, y0, y1 = 110, W - 110, 560, 1000
    d.rounded_rectangle((x0, y0, x1, y1), 40, fill=(10, 14, 22, int(235 * o)), outline=cor + (int(255 * o),),
                        width=4)
    d.text((x0 + 60, y0 + 80), c["titulo"], font=fonte(48, False), anchor="lm", fill=CLARO + (int(255 * o),))
    livre = (x1 - x0 - 120) - (200 if c.get("icone") == "tomate" else 0)
    tam = 150
    while tam > 90 and d.textlength(c["valor"], font=fonte(tam)) > livre:
        tam -= 6
    d.text((x0 + 60, y0 + 220), num_parcial(c["valor"], k), font=fonte(tam), anchor="lm",
           fill=cor + (int(255 * o),))
    d.text((x0 + 60, y0 + 360), c.get("sub", ""), font=fonte(34, False), anchor="lm", fill=CINZA + (int(255 * o),))
    if c.get("icone") == "tomate":
        tomate(camada, x1 - 140, y0 + 210, 80, o * suave(tl, 1.2, 1.8))
    if c.get("chip"):
        m = ctx["marcas"][c.get("chip_na_fala", len(ctx["marcas"]) - 1)]
        oc = suave(tl, m, m + 0.5)
        if oc > 0:
            d = Draw(camada)
            f = fonte(40)
            larg = d.textlength(c["chip"], font=f)
            d.rounded_rectangle((W / 2 - larg / 2 - 30, 1060, W / 2 + larg / 2 + 30, 1132), 36,
                                fill=(10, 14, 22, int(220 * oc)), outline=cor + (int(255 * oc),), width=3)
            d.text((W / 2, 1096), c["chip"], font=f, anchor="mm", fill=cor + (int(255 * oc),))
    if c.get("fonte"):
        d.text((W / 2, 1180), c["fonte"], font=fonte(28, False), anchor="mm", fill=CINZA + (int(200 * o),))


def v_lista(camada, cena, tl, dur, ctx):
    """Título e até quatro linhas que entram uma a uma, cada uma numa fala."""
    c = cena["lista"]
    cor = tuple(c.get("cor", OURO))
    d = Draw(camada)
    o = suave(tl, 0.1, 0.6)
    d.text((W / 2, 470), c["titulo"], font=fonte(58), anchor="mm", fill=CLARO + (int(255 * o),))
    itens = c["itens"]
    y, alt, gap = 560, 170, 30
    for i, it in enumerate(itens):
        m = ctx["marcas"][min(it.get("na_fala", i), len(ctx["marcas"]) - 1)]
        oi = suave(tl, m, m + 0.45)
        if oi <= 0:
            y += alt + gap
            continue
        dx = int(40 * (1 - oi))
        cr = tuple(it.get("cor", cor))
        d.rounded_rectangle((90 + dx, y, W - 90 + dx, y + alt), 30, fill=(10, 14, 22, int(230 * oi)),
                            outline=cr + (int(255 * oi),), width=3)
        d.text((130 + dx, y + 52), it["rotulo"], font=fonte(36, False), anchor="lm", fill=CINZA + (int(255 * oi),))
        d.text((130 + dx, y + 116), it["valor"], font=fonte(52), anchor="lm", fill=cr + (int(255 * oi),))
        y += alt + gap
    if c.get("fonte"):
        d.text((W / 2, y + 30), c["fonte"], font=fonte(28, False), anchor="mm", fill=CINZA + (int(200 * o),))


def v_moedas(camada, cena, tl, dur, ctx):
    m = ctx["marcas"]
    kp = suave(tl, m[cena.get("prata_na_fala", 1)] - 0.1, m[cena.get("prata_na_fala", 1)] + 0.6)
    kt = suave(tl, m[cena.get("tempo_na_fala", 2)], m[cena.get("tempo_na_fala", 2)] + 1.4)
    kc = suave(tl, m[cena.get("cevada_na_fala", 3)] - 0.1, m[cena.get("cevada_na_fala", 3)] + 0.6)
    d = Draw(camada)
    # prata
    cx, cy, r = 300, 680, 150
    a = int(255 * kp)
    if kp > 0:
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(150, 158, 166, a), outline=(220, 226, 232, a), width=8)
        d.ellipse((cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72), outline=(120, 128, 136, a), width=5)
        d.text((cx, cy), "prata", font=fonte(44), anchor="mm", fill=(40, 44, 50, a))
        d.text((cx, 940), "≈ 20% ao ano", font=fonte(52), anchor="mm", fill=PRATA + (a,))
    # cevada: monte de grãos
    gx, gy = 780, 740
    a2 = int(255 * kc)
    if kc > 0:
        rng = np.random.default_rng(3)
        for i in range(220):
            h = rng.uniform(0, 1)
            x = gx + rng.normal(0, 95) * (1 - h * 0.6)
            y = gy + 60 - h * 170 + rng.normal(0, 6)
            d.ellipse((x - 11, y - 6, x + 11, y + 6), fill=(214, 172, 70, a2), outline=(150, 112, 40, a2))
        d.text((gx, 860), "cevada", font=fonte(44), anchor="mm", fill=CLARO + (a2,))
        d.text((gx, 940), "≈ 33% ao ano", font=fonte(52), anchor="mm", fill=OURO + (a2,))
    # barra do tempo
    if kt > 0:
        y = 1050
        x0, x1 = 140, 140 + (W - 280) * kt
        d.line((140, y, W - 140, y), fill=(60, 70, 74, 255), width=6)
        d.line((x0, y, x1, y), fill=PRATA + (255,), width=10)
        d.text((W / 2, y + 60), cena.get("rotulo_tempo", ""), font=fonte(38), anchor="mm",
               fill=PRATA + (int(255 * suave(kt, 0.6, 1.0)),))
    if cena.get("nota"):
        d.text((W / 2, 1200), cena["nota"], font=fonte(28, False), anchor="mm",
               fill=CINZA + (int(255 * suave(tl, 0.3, 1.0)),))


# ---------------------------------------------------------------- horizonte, túmulo, pergaminho

AZ_CACHE = {}


def azimute_nascer(lat, lon, data):
    """Azimute (graus) do nascer do Sol nessa data, com refração, calculado com ephem."""
    chave = (lat, lon, data)
    if chave not in AZ_CACHE:
        import ephem
        o = ephem.Observer()
        o.lat, o.lon, o.horizon = str(lat), str(lon), "-0:50"
        o.date = data
        o.date = o.next_rising(ephem.Sun())
        AZ_CACHE[chave] = math.degrees(ephem.Sun(o).az)
    return AZ_CACHE[chave]


def v_horizonte(camada, cena, tl, dur, ctx):
    """Onde o Sol nasce no horizonte: pontos do outono escorregando para o sul e parando em dezembro.
    Depois, uma lupa compara o quanto o ponto anda de 18 a 25/12 com a largura do Sol."""
    hz = cena["horizonte"]
    lat, lon = hz["lugar"]
    m = ctx["marcas"]
    d = Draw(camada)
    y_h = 980
    # céu de madrugada e chão
    for i in range(0, 520, 8):
        a = int(150 * (i / 520) ** 1.6)
        d.rectangle((60, y_h - i - 8, W - 60, y_h - i), fill=(40, 60, 96, a))
    d.rectangle((60, y_h, W - 60, y_h + 120), fill=(22, 30, 26, 255))
    d.line((60, y_h, W - 60, y_h), fill=(98, 194, 163, 200), width=3)
    zoom = suave(tl, m[hz.get("zoom_na_fala", 4)] - 0.2, m[hz.get("zoom_na_fala", 4)] + 0.8)
    d.text((90, y_h + 60), "leste", font=fonte(30, False), anchor="lm", fill=CINZA + (int(220 * (1 - zoom)),))
    d.text((W - 90, y_h + 60), "sudeste", font=fonte(30, False), anchor="rm", fill=CINZA + (int(220 * (1 - zoom)),))
    datas = hz["datas"]
    az = [azimute_nascer(lat, lon, dt) for dt, _ in datas]
    a0, a1 = min(az) - 3, max(az) + 3
    sol = sprite_brilho(14, (255, 214, 140), 1.0)
    passo = max(0.35, (m[min(2, len(m) - 1)] - 0.2) / max(1, len(datas)))
    for i, ((dt, rot), a) in enumerate(zip(datas, az)):
        o = suave(tl, 0.4 + i * passo, 0.8 + i * passo) * (1 - zoom)
        if o <= 0:
            continue
        x = 90 + (a - a0) / (a1 - a0) * (W - 180)
        colar(camada, sol, x, y_h - 6, o)
        if rot:
            dd = Draw(camada)
            dd.text((x, y_h - 70 - (i % 2) * 44), rot, font=fonte(30), anchor="mm", fill=CLARO + (int(255 * o),))
    if zoom > 0:
        d = Draw(camada)
        a = int(255 * zoom)
        # o Sol em tamanho de lupa: 0,53 grau de largura
        px_grau = 900
        r = 0.265 * px_grau
        cx, cy = W / 2, y_h - r - 40
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 196, 110, int(70 * zoom)),
                  outline=(255, 214, 140, a), width=5)
        a18 = azimute_nascer(lat, lon, hz.get("de", "2026/12/18"))
        amax = max(azimute_nascer(lat, lon, f"2026/12/{dd_}") for dd_ in range(18, 26))
        larg = max(6, (amax - a18) * px_grau)
        d.rectangle((cx - larg / 2, y_h - 12, cx + larg / 2, y_h + 12), fill=VERMELHO + (a,))
        d.line((cx - r, y_h - 30, cx - r, y_h - 50), fill=OURO + (a,), width=3)
        d.line((cx + r, y_h - 30, cx + r, y_h - 50), fill=OURO + (a,), width=3)
        d.text((cx, y_h + 70), hz.get("rotulo_zoom", ""), font=fonte(34), anchor="mm", fill=CLARO + (a,))
        d.text((cx, cy - r - 40), "largura do Sol: meio grau", font=fonte(32, False), anchor="mm",
               fill=OURO + (a,))
    if hz.get("nota"):
        d = Draw(camada)
        d.text((W / 2, 1230), hz["nota"], font=fonte(28, False), anchor="mm",
               fill=CINZA + (int(255 * suave(tl, 0.3, 1.0)),))


def v_tumulo(camada, cena, tl, dur, ctx):
    """Corte de Newgrange: monte, corredor subindo até a câmara, abertura sobre a porta e o feixe."""
    tm = cena.get("tumulo", {})
    m = ctx["marcas"]
    d = Draw(camada)
    y_chao = 1080
    # monte
    d.pieslice((140, y_chao - 360, 1080 - 60, y_chao + 360), 180, 360, fill=(70, 84, 60, 255),
               outline=(120, 140, 100, 255), width=4)
    d.rectangle((40, y_chao, W - 40, y_chao + 60), fill=(40, 46, 36, 255))
    # corredor de pedra subindo para a câmara
    xe, ye = 250, y_chao - 40           # entrada
    xc, yc = 760, y_chao - 120          # câmara
    d.polygon([(xe, ye - 46), (xc - 60, yc - 40), (xc - 60, yc + 34), (xe, ye + 14)], fill=(18, 20, 22, 255))
    d.ellipse((xc - 90, yc - 110, xc + 90, yc + 60), fill=(18, 20, 22, 255))
    # abertura em cima da porta
    d.rectangle((xe - 6, ye - 96, xe + 40, ye - 70), fill=(18, 20, 22, 255))
    # Sol nascendo à esquerda
    luz = 0.0
    for ini, fim in tm.get("luz", [[2, 99]]):
        a_ini = m[min(ini, len(m) - 1)]
        a_fim = m[fim] if fim < len(m) else dur + 9
        luz = max(luz, suave(tl, a_ini - 0.1, a_ini + 1.4) * (1 - suave(tl, a_fim - 0.3, a_fim + 0.4)))
    colar(camada, sprite_brilho(22, (255, 200, 120), 1.0), 90, y_chao - 30 - 40 * luz, 0.3 + 0.7 * luz)
    if luz > 0:
        feixe = Image.new("RGBA", camada.size, (0, 0, 0, 0))
        df = Draw(feixe)
        a = int(200 * luz)
        df.polygon([(90, y_chao - 70 - 40 * luz), (xe + 30, ye - 92), (xc + 20, yc - 10),
                    (xc + 10, yc + 20), (xe + 30, ye - 72)], fill=(255, 214, 130, a))
        df.ellipse((xc - 70, yc - 60, xc + 70, yc + 40), fill=(255, 220, 150, int(160 * luz)))
        camada.alpha_composite(feixe)
        d = Draw(camada)
    f = fonte(32)
    o = suave(tl, 0.4, 1.0)
    for txt, x, y, anc in ((tm.get("rotulo_abertura", "abertura"), xe - 20, ye - 180, "lm"),
                           (tm.get("rotulo_corredor", "corredor"), (xe + xc) / 2, y_chao + 110, "mm"),
                           (tm.get("rotulo_camara", "câmara"), xc + 40, yc - 170, "mm")):
        d.text((x, y), txt, font=f, anchor=anc, fill=CLARO + (int(255 * o),))
    d.line((xe + 10, ye - 140, xe + 16, ye - 100), fill=CLARO + (int(200 * o),), width=3)
    d.line((xc + 30, yc - 140, xc + 10, yc - 100), fill=CLARO + (int(200 * o),), width=3)
    if tm.get("nota"):
        d.text((W / 2, 1250), tm["nota"], font=fonte(28, False), anchor="mm", fill=CINZA + (int(255 * o),))


def n_linhas(d, texto, f, larg_max):
    linhas, atual = 1, ""
    for p in texto.split():
        teste = (atual + " " + p).strip()
        if d.textlength(teste, font=f) <= larg_max or not atual:
            atual = teste
        else:
            linhas += 1; atual = p
    return linhas


def v_pergaminho(camada, cena, tl, dur, ctx):
    """Página antiga com linhas que entram uma a uma; a tradução vem embaixo de cada linha."""
    pg = cena["pergaminho"]
    m = ctx["marcas"]
    d = Draw(camada)
    o = suave(tl, 0.1, 0.6)
    blocos = []
    for ln in pg["linhas"]:
        tam = ln.get("tam", 48)
        f = fonte(tam, ln.get("destaque", False) or tam >= 50)
        h_txt = n_linhas(d, ln["texto"], f, 820) * tam * 1.25
        h_sub = n_linhas(d, ln["sub"], fonte(30, False), 820) * 38 + 14 if ln.get("sub") else 0
        blocos.append((ln, f, h_txt, h_sub))
    corpo = sum(h + s_ + 36 for _, _, h, s_ in blocos)
    alt = 150 + corpo + (80 if pg.get("fonte") else 30)
    x0, x1 = 90, W - 90
    y0 = max(430, 830 - alt / 2)
    y1 = y0 + alt
    d.rounded_rectangle((x0, y0, x1, y1), 24, fill=(228, 214, 178, int(245 * o)),
                        outline=(150, 120, 70, int(255 * o)), width=5)
    escuro = (52, 38, 24)
    caixa_texto(d, pg["titulo"], fonte(36), W / 2, y0 + 62, escuro, None, o, 820)
    d.line((x0 + 60, y0 + 115, x1 - 60, y0 + 115), fill=(150, 120, 70, int(255 * o)), width=2)
    y = y0 + 150
    for ln, f, h_txt, h_sub in blocos:
        mk = m[min(ln.get("na_fala", 0), len(m) - 1)]
        oi = suave(tl, mk, mk + 0.5)
        cor = (150, 30, 30) if ln.get("destaque") else escuro
        if oi > 0:
            caixa_texto(d, ln["texto"], f, W / 2, y + h_txt / 2, cor, None, oi, 820)
            if ln.get("sub"):
                caixa_texto(d, ln["sub"], fonte(30, False), W / 2, y + h_txt + 8 + (h_sub - 14) / 2,
                            (96, 80, 60), None, oi, 820)
        y += h_txt + h_sub + 36
    if pg.get("fonte"):
        d.text((W / 2, y1 - 40), pg["fonte"], font=fonte(26, False), anchor="mm", fill=(110, 90, 66, int(255 * o)))


# ---------------------------------------------------------------- formato horizontal (YouTube)

HW, HH = 1920, 1080
RECORTE = (0, 380, 1080, 1300)      # faixa do quadro vertical onde ficam os desenhos
COLUNA = (452, 18, 1015, 865)       # x, y, largura, altura da faixa no quadro horizontal


def fundo_h():
    y = np.linspace(0, 1, HH)[:, None, None]
    topo, baixo = np.array([6, 9, 16]), np.array([14, 22, 30])
    arr = np.broadcast_to(topo + (baixo - topo) * y, (HH, HW, 3)).astype(np.uint8)
    return Image.fromarray(arr).convert("RGBA")


def painel_capitulos(d, ep, atual, cor):
    d.text((40, 70), ep["selo"], font=fonte(26), anchor="lm", fill=cor + (255,))
    caixa = fonte(40)
    palavras, linhas, lin = ep["titulo"].split(), [], ""
    for p in palavras:
        if d.textlength((lin + " " + p).strip(), font=caixa) <= 390:
            lin = (lin + " " + p).strip()
        else:
            linhas.append(lin); lin = p
    linhas.append(lin)
    for i, l in enumerate(linhas):
        d.text((40, 130 + i * 50), l, font=caixa, anchor="lm", fill=CLARO + (255,))
    y = 150 + len(linhas) * 50 + 30
    for i, nome in enumerate(ep.get("capitulos", [])):
        tam = 25
        while tam > 18 and d.textlength(nome, font=fonte(tam, i == atual)) > 360:
            tam -= 1
        if i == atual:
            d.rounded_rectangle((28, y - 24, 440, y + 24), 14, fill=(10, 14, 22, 220), outline=cor + (255,), width=2)
            corl = cor
        else:
            corl = CLARO if i < atual else CINZA
        d.text((48, y), f"{i + 1}", font=fonte(22), anchor="lm", fill=corl + (200,))
        d.text((80, y), nome, font=fonte(tam, i == atual), anchor="lm", fill=corl + (255 if i <= atual else 170,))
        y += 56


def painel_direito(d, c, tl, cor):
    lado = c.get("lado")
    if lado:
        o = suave(tl, 0.8, 1.6)
        f = fonte(24, False)
        palavras, linhas, lin = lado.split(), [], ""
        for p in palavras:
            if d.textlength((lin + " " + p).strip(), font=f) <= 380:
                lin = (lin + " " + p).strip()
            else:
                linhas.append(lin); lin = p
        linhas.append(lin)
        d.text((1500, 300), "de onde vem", font=fonte(22), anchor="lm", fill=cor + (int(230 * o),))
        for i, l in enumerate(linhas):
            d.text((1500, 340 + i * 32), l, font=f, anchor="lm", fill=CINZA + (int(255 * o),))
    d.text((1880, 70), "Agenda do Mundo", font=fonte(30), anchor="rm", fill=CLARO + (230,))
    d.text((1880, 112), "@Agenda.Mundo", font=fonte(24, False), anchor="rm", fill=VERDE + (230,))


# ---------------------------------------------------------------- fecho

def balao(d, cx, cy, r, cor, a):
    d.rounded_rectangle((cx - r, cy - r * 0.7, cx + r, cy + r * 0.55), 22, outline=cor + (a,), width=7)
    d.polygon([(cx - r * 0.45, cy + r * 0.5), (cx - r * 0.65, cy + r * 0.95), (cx - r * 0.1, cy + r * 0.52)],
              fill=cor + (a,))


def marcador(d, cx, cy, r, cor, a):
    d.polygon([(cx - r * 0.6, cy - r), (cx + r * 0.6, cy - r), (cx + r * 0.6, cy + r), (cx, cy + r * 0.5),
               (cx - r * 0.6, cy + r)], outline=cor + (a,), width=7)


def aviao(d, cx, cy, r, cor, a):
    d.polygon([(cx - r, cy), (cx + r, cy - r * 0.8), (cx + r * 0.2, cy + r * 0.9), (cx - r * 0.1, cy + r * 0.1)],
              outline=cor + (a,), width=7)
    d.line((cx - r * 0.1, cy + r * 0.1, cx + r, cy - r * 0.8), fill=cor + (a,), width=5)


def v_fecho(camada, cena, tl, dur, ctx, cor):
    f = cena["fecho"]
    o = suave(tl, 0.1, 0.7)
    a = int(255 * o)
    d = Draw(camada)
    d.text((W / 2, 520), f["proximo"], font=fonte(96), anchor="mm", fill=CLARO + (a,))
    d.text((W / 2, 640), f["quando"], font=fonte(72), anchor="mm", fill=cor + (a,))
    if f.get("sobre"):
        d.text((W / 2, 730), f["sobre"], font=fonte(38, False), anchor="mm", fill=CINZA + (a,))
    m = ctx["marcas"][f.get("pedido_na_fala", len(ctx["marcas"]) - 1)]
    op = suave(tl, m, m + 0.5)
    ap = int(255 * op)
    if op > 0:
        icone = {"comentar": balao, "salvar": marcador, "mandar": aviao}[f.get("pedido", "comentar")]
        icone(d, W / 2, 900, 62, OURO, ap)
        caixa_texto(d, f["pedido_texto"], fonte(46), W / 2, 1040, CLARO, None, op, 860)
    d.text((W / 2, 1180), "Agenda do Mundo", font=fonte(44), anchor="mm", fill=CLARO + (a,))
    d.text((W / 2, 1232), "@Agenda.Mundo", font=fonte(34, False), anchor="mm", fill=VERDE + (a,))


# ---------------------------------------------------------------- som

def pad(dur, notas, seed=5):
    n = int(dur * SR)
    t = np.arange(n) / SR
    som = np.zeros(n)
    for f, amp in notas:
        som += amp * np.sin(2 * math.pi * f * t + 0.6 * np.sin(2 * math.pi * 0.11 * t))
        som += 0.5 * amp * np.sin(2 * math.pi * f * 1.003 * t)
    som *= 0.85 + 0.15 * np.sin(2 * math.pi * 0.17 * t)
    return som * np.clip(t / 2.0, 0, 1) * 0.04


def sino(n_total, inicio, f=880.0):
    L = int(2.2 * SR)
    t = np.arange(L) / SR
    s = (np.sin(2 * math.pi * f * t) + 0.4 * np.sin(2 * math.pi * f * 2.76 * t)) * np.exp(-t * 2.4) * 0.05
    out = np.zeros(n_total)
    i = int(inicio * SR)
    out[i:i + L] = s[: max(0, min(L, n_total - i))]
    return out


def som_regional(n_total, cena, seg=4.5, ganho=0.22):
    """Vinheta do instrumento da região no começo da cena (cenas com "estilo" e som livre baixado)."""
    out = np.zeros(n_total)
    nome = cena.get("estilo")
    if not nome or cena.get("som") is False:
        return out
    meta = os.path.join("video/saida/livres", nome + ".json")
    if not os.path.exists(meta):
        return out
    arq = json.load(open(meta, encoding="utf-8")).get("som", {}).get("arquivo")
    if not arq or not os.path.exists(arq):
        return out
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", arq, "-t", str(seg), "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True).stdout
    a = np.frombuffer(pcm, np.float32).copy()
    if not len(a) or np.abs(a).max() == 0:
        return out
    a *= ganho / np.abs(a).max()
    L = len(a)
    a *= np.clip(np.arange(L) / (0.3 * SR), 0, 1) * np.clip((L - np.arange(L)) / (1.2 * SR), 0, 1)
    i = int(cena["ini"] * SR)
    out[i:i + L] = a[: max(0, min(L, n_total - i))]
    return out


ACORDES = {
    "quente": [(130.81, 1.0), (196.0, 0.6), (261.63, 0.4), (329.63, 0.25)],   # dó maior aberto
    "grave": [(110.0, 1.0), (164.81, 0.6), (220.0, 0.35), (261.63, 0.2)],     # lá menor
}


def trilha(cenas, total, acorde):
    n = int(total * SR) + SR
    voz = np.zeros(n)
    for c in cenas:
        for f in c["falas_t"]:
            i = int(f["ini"] * SR)
            voz[i:i + len(f["audio"])] += f["audio"]
    pico = np.abs(voz).max()
    if pico > 0:
        voz *= 0.8 / pico
    musica = pad(total + 1, ACORDES.get(acorde, ACORDES["quente"]))[:n]
    ultima = cenas[-1]["falas_t"][-1]
    musica *= envelope(n, [(0, 1), (ultima["fim"], 1), (total + 1, 0)])
    for c in cenas[1:]:
        musica += sino(n, c["ini"], 660.0 if c["visual"] != "fecho" else 990.0)
    for c in cenas:
        musica += som_regional(n, c)
    fala_on = (np.convolve(np.abs(voz) > 0.01, np.ones(SR // 5) / (SR // 5), "same") > 0).astype(float)
    duck = 1 - 0.4 * np.convolve(fala_on, np.ones(SR // 10) / (SR // 10), "same")
    mix = voz + musica * duck
    mix *= 0.89 / max(np.abs(mix).max(), 1e-6)
    return mix[: int(total * SR)].astype(np.float32), voz[: int(total * SR)].astype(np.float32)


# ---------------------------------------------------------------- quadros

VISUAIS = {"globo": v_globo, "vela": v_vela, "tres_velas": v_tres_velas, "calendario": v_calendario,
           "tabua_tomate": v_tabua_tomate, "tabua_dividida": v_tabua_dividida, "carta": v_carta, "lista": v_lista,
           "moedas": v_moedas, "horizonte": v_horizonte, "tumulo": v_tumulo, "pergaminho": v_pergaminho}


def quadros(ep, cenas, total, so=None):
    cor = tuple(ep.get("cor", OURO))
    base = fundo()
    f_leg = fonte(54)
    # um globo seguido de outro gira em vez de apagar e acender
    for i, c in enumerate(cenas):
        if c["visual"] == "globo" and i > 0 and cenas[i - 1]["visual"] == "globo" and "de" not in c["globo"]:
            c["globo"] = {**c["globo"], "de": cenas[i - 1]["globo"]["centro"]}
    horizontal = ep.get("formato") == "horizontal"
    if horizontal:
        base_h, f_leg_h = fundo_h(), fonte(44)
        atos, atual = [], 0
        for c in cenas:
            atual = c.get("ato", atual)
            atos.append(atual)
    n = int(total * FPS)
    for k in (sorted(so) if so else range(n)):
        t = k / FPS
        i = max(j for j, c in enumerate(cenas) if c["ini"] <= t or j == 0)
        c = cenas[i]
        fim = cenas[i + 1]["ini"] if i + 1 < len(cenas) else total
        tl, dur = t - c["ini"], fim - c["ini"]
        ctx = {"marcas": [f["ini"] - c["ini"] for f in c["falas_t"]] or [0.0]}
        img = base.copy()
        camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        if c["visual"] == "fecho":
            v_fecho(camada, c, tl, dur, ctx, cor)
        else:
            VISUAIS[c["visual"]](camada, c, tl, dur, ctx)
        mesmo_antes = i > 0 and cenas[i - 1]["visual"] == c["visual"] == "globo"
        mesmo_depois = i + 1 < len(cenas) and cenas[i + 1]["visual"] == c["visual"] == "globo"
        o = (1.0 if mesmo_antes else suave(tl, 0.0, 0.35)) * (1.0 if mesmo_depois or i + 1 == len(cenas)
                                                              else 1 - suave(tl, dur - 0.3, dur))
        if o < 0.999:
            arr = np.array(camada)
            arr[..., 3] = (arr[..., 3] * o).astype(np.uint8)
            camada = Image.fromarray(arr, "RGBA")
        if horizontal:
            img = base_h.copy()
            faixa = camada.crop(RECORTE).resize(COLUNA[2:], Image.BILINEAR)
            img.alpha_composite(faixa, COLUNA[:2])
            txt = Image.new("RGBA", (HW, HH), (0, 0, 0, 0))
            d = Draw(txt)
            painel_capitulos(d, ep, atos[i], cor)
            painel_direito(d, c, tl, cor)
            for f in c["falas_t"]:
                if f["ini"] - 0.08 <= t <= f["fim"] + 0.15:
                    of = suave(t, f["ini"] - 0.08, f["ini"] + 0.08) * (1 - suave(t, f["fim"] + 0.02, f["fim"] + 0.15))
                    caixa_texto(d, f["texto"], f_leg_h, HW / 2, 975, CLARO, (0, 0, 0, 165), of, 1500)
            img.alpha_composite(txt)
            yield img.convert("RGB").tobytes()
            continue
        img.alpha_composite(camada)
        txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = Draw(txt)
        selo(d, ep, cor)
        if ep.get("titulo_fixo"):
            # título-pergunta fixo: fica na tela o vídeo inteiro, para quem chega no meio saber do que se trata
            caixa_texto(d, ep["titulo"], fonte(60), W / 2, 290, CLARO, (10, 14, 22, 200), suave(t, 0.1, 0.6), 920)
        elif i == 0:
            ot = suave(t, 0.2, 0.8) * (1 - suave(t, dur - 0.6, dur))
            d.text((W / 2, 262), ep["titulo"], font=fonte(64), anchor="mm", fill=CLARO + (int(255 * ot),))
        for f in c["falas_t"]:
            if f["ini"] - 0.08 <= t <= f["fim"] + 0.15:
                of = suave(t, f["ini"] - 0.08, f["ini"] + 0.08) * (1 - suave(t, f["fim"] + 0.02, f["fim"] + 0.15))
                caixa_texto(d, f["texto"], f_leg, W / 2, LEG_Y, CLARO, (0, 0, 0, 165), of)
        if ep.get("rodape"):
            d.text((W / 2, 1640), ep["rodape"], font=fonte(26, False), anchor="mm", fill=CINZA + (170,))
        img.alpha_composite(txt)
        yield img.convert("RGB").tobytes()


def capa(ep, cenas):
    """Capa: um quadro do vídeo apagado ao fundo e o título grande no centro (a grade do perfil
    corta em 3:4, então tudo fica entre y=240 e y=1680)."""
    cor = tuple(ep.get("cor", OURO))
    c_info = ep.get("capa", {})
    i = c_info.get("cena", 0)
    c = cenas[i]
    ctx = {"marcas": [f["ini"] - c["ini"] for f in c["falas_t"]] or [0.0]}
    img = fundo()
    camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    VISUAIS[c["visual"]](camada, c, c_info.get("t", 30.0), 60.0, ctx)
    arr = np.array(camada)
    arr[..., 3] = (arr[..., 3] * 0.28).astype(np.uint8)
    img.alpha_composite(Image.fromarray(arr, "RGBA"))
    d = Draw(img)
    selo(d, {**ep, "selo": ep["selo"]}, cor)
    caixa_texto(d, c_info.get("titulo", ep["titulo"]), fonte(118), W / 2, 880, CLARO, (6, 9, 16, 170), 1.0, 900)
    if c_info.get("sub"):
        caixa_texto(d, c_info["sub"], fonte(52, False), W / 2, 1300, cor, (6, 9, 16, 190), 1.0, 900)
    d.text((W / 2, 1560), "Agenda do Mundo", font=fonte(40), anchor="mm", fill=CLARO)
    return img


def capa_h(ep, cenas):
    """Miniatura do YouTube: desenho à direita, título grande à esquerda."""
    cor = tuple(ep.get("cor", OURO))
    c_info = ep.get("capa", {})
    c = cenas[c_info.get("cena", 0)]
    ctx = {"marcas": [f["ini"] - c["ini"] for f in c["falas_t"]] or [0.0]}
    camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    VISUAIS[c["visual"]](camada, c, c_info.get("t", 30.0), 60.0, ctx)
    img = fundo_h()
    faixa = camada.crop(RECORTE).resize((1170, 997), Image.LANCZOS)
    img.alpha_composite(faixa, (760, 40))
    d = Draw(img)
    d.text((70, 110), ep["selo"], font=fonte(40), anchor="lm", fill=cor + (255,))
    f = fonte(112)
    palavras, linhas, lin = c_info.get("titulo", ep["titulo"]).split(), [], ""
    for p in palavras:
        if d.textlength((lin + " " + p).strip(), font=f) <= 900:
            lin = (lin + " " + p).strip()
        else:
            linhas.append(lin); lin = p
    linhas.append(lin)
    y0 = 540 - len(linhas) * 66
    for i, l in enumerate(linhas):
        d.text((70, y0 + i * 132), l, font=f, anchor="lm", fill=CLARO, stroke_width=4, stroke_fill=(6, 9, 16))
    if c_info.get("sub"):
        d.text((70, y0 + len(linhas) * 132 + 40), c_info["sub"], font=fonte(52, False), anchor="lm", fill=cor,
               stroke_width=3, stroke_fill=(6, 9, 16))
    d.text((70, 1000), "Agenda do Mundo", font=fonte(44), anchor="lm", fill=CLARO)
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episodio")
    ap.add_argument("--modelo", default=os.environ.get("VOZ_MODELO"))
    ap.add_argument("--escala", type=float)
    ap.add_argument("--saida", default="video/saida")
    ap.add_argument("--nome")
    ap.add_argument("--capa", action="store_true", help="só desenha a capa (texto grande no centro)")
    ap.add_argument("--quadros", help="só salva PNGs nestes segundos, ex.: 1,10,30 (para conferir)")
    args = ap.parse_args()

    ep = json.load(open(args.episodio, encoding="utf-8"))
    cenas, total = linha_do_tempo(ep, args.modelo, args.escala or ep.get("ritmo", 1.0))
    os.makedirs(args.saida, exist_ok=True)
    nome = args.nome or ep["id"]
    base = os.path.join(args.saida, nome)

    horizontal = ep.get("formato") == "horizontal"
    imersivo = ep.get("formato") == "imersivo"
    LW, LH = (HW, HH) if horizontal or imersivo else (W, H)
    gerar = quadros
    if imersivo:
        import imersivo as mod_imersivo
        gerar = mod_imersivo.quadros

    if args.capa:
        if horizontal:
            capa_h(ep, cenas).convert("RGB").save(base + "_capa.jpg", quality=92)
            print(base + "_capa.jpg")
        else:
            capa(ep, cenas).convert("RGB").save(base + "_capa.png")
            print(base + "_capa.png")
        return

    if args.quadros:
        alvos = {int(float(s) * FPS) for s in args.quadros.split(",")}
        for k, q in zip(sorted(alvos), gerar(ep, cenas, total, alvos)):
            Image.frombytes("RGB", (LW, LH), q).save(f"{base}_{k / FPS:05.1f}s.png")
        print(f"{total:.1f} s; cenas: " + ", ".join(f"{c['visual']}@{c['ini']:.1f}" for c in cenas))
        return

    mix, voz = trilha(cenas, total, ep.get("acorde", "quente"))
    for caminho, dados in ((base + ".wav", mix), (base + "_voz.wav", voz)):
        with wave.open(caminho, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((np.clip(dados, -1, 1) * 32767).astype(np.int16).tobytes())
    open(base + ".srt", "w", encoding="utf-8").write(srt(cenas))

    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{LW}x{LH}",
           "-r", str(FPS), "-i", "-", "-i", base + ".wav", "-c:v", "libx264", "-preset", "medium",
           "-crf", str(ep.get("crf", 20)), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-shortest",
           "-movflags", "+faststart", base + ".mp4"]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for q in gerar(ep, cenas, total):
        p.stdin.write(q)
    p.stdin.close()
    if p.wait() != 0:
        sys.exit("ffmpeg falhou")
    os.remove(base + ".wav")
    if ep.get("capitulos"):
        # capítulos para a descrição do YouTube, com os tempos reais da narração
        linhas, atual = [], None
        for c in cenas:
            if "ato" in c and c["ato"] != atual:
                atual = c["ato"]
                s_ = int(c["ini"])
                linhas.append(f"{s_ // 60}:{s_ % 60:02d} {ep['capitulos'][atual]}")
        open(base + "_capitulos.txt", "w", encoding="utf-8").write("\n".join(linhas) + "\n")
        capa_h(ep, cenas).convert("RGB").save(base + "_capa.jpg", quality=92) if horizontal else None
    print(f"{base}.mp4  ({total:.1f} s)")


if __name__ == "__main__":
    main()
