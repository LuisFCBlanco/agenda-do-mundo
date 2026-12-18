"""Bloco "O mesmo dia no Brasil" com a roupa de cada região (formato imersivo).

O resto do vídeo segue o molde de sempre; só estas cenas mudam. Cada região tem um arquivo de
estilo em video/estilos/<regiao>.json (paleta, textura, palavra local) e a foto e o som livres
que o video/livres.py baixou para video/saida/livres/. Região sem foto cai num fundo da paleta,
então nada trava por falta de mídia.

Cenas:
  regiao          uma região: foto real, faixa de textura, nome, barra de luz do dia, palavra local
  regioes_abre    abertura do bloco: as fotos das regiões em faixas, com o título
  regioes_barras  fecho: as barras de luz das regiões, cada uma na cor da sua paleta
  muse            espaço para cena gerada no Muse; sem o arquivo, mostra o desenho de reserva
"""

import json
import math
import os
import subprocess
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

from montar import CLARO, OURO, FPS, fonte, suave
from serie import CINZA
from imersivo import Draw, HW, HH, gradiente, legenda_local, marca, serif

ESTILOS = "video/estilos"
LIVRES = "video/saida/livres"


def hexa(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


@lru_cache(maxsize=None)
def estilo(nome):
    e = json.load(open(os.path.join(ESTILOS, nome + ".json"), encoding="utf-8"))
    e["cores"] = [hexa(c) for c in e["paleta"]]
    m = os.path.join(LIVRES, nome + ".json")
    e["midia"] = json.load(open(m, encoding="utf-8")) if os.path.exists(m) else {}
    return e


def cobrir(img, w, h):
    s = max(w / img.width, h / img.height)
    img = img.resize((max(w, round(img.width * s)), max(h, round(img.height * s))), Image.LANCZOS)
    x0, y0 = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x0, y0, x0 + w, y0 + h))


@lru_cache(maxsize=None)
def foto(nome, w=HW, h=HH):
    e = estilo(nome)
    caminho = e["midia"].get("foto", {}).get("arquivo")
    if caminho and os.path.exists(caminho):
        return cobrir(Image.open(caminho).convert("RGB"), w, h).convert("RGBA")
    c = e["cores"]
    return gradiente(c[1], c[0], h, w)


@lru_cache(maxsize=None)
def textura(nome, w=150, h=HH):
    """Faixa com o motivo da região, desenhada pelo programa (nenhuma obra copiada)."""
    e = estilo(nome)
    c = e["cores"]
    img = Image.new("RGBA", (w, h), c[0] + (225,))
    d = Draw(img)
    tipo = e.get("textura")
    if tipo == "parreiral":                       # fileiras de videira com cachos
        for y in range(-200, h + 200, 46):
            d.line((0, y, w, y + 60), fill=c[2] + (255,), width=5)
            for x in range(18, w, 44):
                yy = y + 60 * x / w + 14
                for dx, dy in ((0, 0), (8, 6), (-8, 6), (0, 12)):
                    d.ellipse((x + dx - 5, yy + dy - 5, x + dx + 5, yy + dy + 5), fill=c[1] + (255,))
    elif tipo == "serra":                         # perfis de serra em linhas
        for k, y0 in enumerate(range(40, h, 70)):
            pts = [(x, y0 + 26 * math.sin(x / 23 + k) + 14 * math.sin(x / 9 + 2 * k)) for x in range(0, w + 6, 6)]
            d.line(pts, fill=(c[2] if k % 2 else c[3]) + (255,), width=4)
    elif tipo == "chita":                         # flores simples de cinco pétalas
        for j, y in enumerate(range(30, h, 74)):
            for x in range(30 if j % 2 else 66, w, 74):
                for a in range(5):
                    ang = a * 2 * math.pi / 5
                    px, py = x + 15 * math.cos(ang), y + 15 * math.sin(ang)
                    d.ellipse((px - 12, py - 12, px + 12, py + 12), fill=c[2 + (j + a) % 2] + (255,))
                d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=c[4] + (255,))
    elif tipo == "xilo":                          # hachura e raios, no jeito da xilogravura
        for y in range(0, h, 9):
            d.line((0, y, w, y + 4), fill=c[4] + (70,), width=2)
        for k, cy in enumerate(range(90, h, 230)):
            for a in range(12):
                ang = a * math.pi / 6
                d.line((w / 2, cy, w / 2 + 70 * math.cos(ang), cy + 70 * math.sin(ang)), fill=c[2] + (255,), width=5)
            d.ellipse((w / 2 - 30, cy - 30, w / 2 + 30, cy + 30), fill=c[3] + (255,))
    elif tipo == "rio":                           # duas águas que correm juntas sem misturar
        for k, y0 in enumerate(range(0, h, 30)):
            cor = c[1] if k % 4 < 2 else c[4 if k % 2 else 3]
            pts = [(x, y0 + 9 * math.sin(x / 18 + k * 0.7)) for x in range(0, w + 5, 5)]
            d.line(pts, fill=cor + (255,), width=6)
    d.line((w - 3, 0, w - 3, h), fill=c[3] + (255,), width=6)
    return img


def barra_luz(d, x0, x1, y, alt, nasce, poe, rotulo, cor_cheia, cor_vazia, cor_txt, p, o=1.0):
    d.rounded_rectangle((x0, y - alt, x1, y + alt), alt, fill=cor_vazia + (int(235 * o),))
    if p <= 0:
        return
    a, b = nasce / 24, poe / 24
    meio = (a + b) / 2
    aa, bb = meio - (meio - a) * p, meio + (b - meio) * p
    d.rounded_rectangle((x0 + (x1 - x0) * aa, y - alt, x0 + (x1 - x0) * bb, y + alt), alt,
                        fill=cor_cheia + (int(255 * o),))
    if p > 0.6:
        d.text((x0 + (x1 - x0) * meio, y), rotulo, font=fonte(int(alt * 1.15)), anchor="mm",
               fill=cor_txt + (int(255 * o * suave(p, 0.6, 1.0)),))


def credito(d, nome, o=1.0):
    f = estilo(nome)["midia"].get("foto")
    if not f:
        return
    txt = f"Foto: {f['autor'][:60]} · {f['licenca']} · Wikimedia Commons"
    d.text((HW - 150, 120), txt, font=fonte(24, False), anchor="ra", fill=(240, 240, 235, int(225 * o)),
           stroke_width=3, stroke_fill=(0, 0, 0, int(190 * o)))


def h2txt(h):
    return f"{int(h)}h{round((h % 1) * 60):02d}"


def c_regiao(cena, tl, dur, ctx):
    nome = cena["estilo"]
    # primeiro o mapa (Brasil, estado, região); a foto entra depois, com o tempo de leitura contado dali
    M = cena.get("mapa_s", 3.4) if _camadas(nome) else 0.0
    if M and tl < M - 0.5:
        return desenhar_mapa(nome, tl)
    img = _c_regiao_foto(cena, tl - M, dur - M, ctx, M)
    if M and tl < M + 0.1:
        mp = desenhar_mapa(nome, tl)
        return Image.blend(mp, img, suave(tl, M - 0.5, M + 0.1))
    return img


def _c_regiao_foto(cena, tl, dur, ctx, M=0.0):
    nome = cena["estilo"]
    e = estilo(nome)
    c = e["cores"]
    img = foto(nome).copy()
    # escurece embaixo com a cor da região, para o texto ler sobre qualquer foto
    sombra = gradiente(c[0], c[0], HH, HW)
    alfa = np.clip((np.linspace(0, 1, HH) - 0.35) / 0.65, 0, 1) ** 1.3 * 215
    sombra.putalpha(Image.fromarray(np.repeat(alfa[:, None], HW, 1).astype(np.uint8)))
    img.alpha_composite(sombra)
    img.alpha_composite(textura(nome), (0, 0))
    d = Draw(img)
    o = suave(tl, 0.2, 0.9)
    x = 220
    d.text((x, 600), e["nome"], font=serif(96, negrito=True), anchor="ls", fill=c[4] + (int(255 * o),),
           stroke_width=4, stroke_fill=c[0] + (int(200 * o),))
    nasce, poe = cena["nasce"], cena["poe"]
    sub = f"nasce {h2txt(nasce)} · põe {h2txt(poe)}"
    d.text((x, 660), sub, font=fonte(36, False), anchor="ls", fill=CLARO + (int(230 * o),),
           stroke_width=3, stroke_fill=c[0] + (int(200 * o),))
    p = suave(tl, 0.8, 2.4)
    barra_luz(d, x, 1700, 735, 30, nasce, poe, cena["rotulo"], c[3], (20, 22, 30), c[0], p, o)
    for h, rot in ((0, "0h"), (12, "meio-dia"), (24, "24h")):
        d.text((x + (1700 - x) * h / 24, 790), rot, font=fonte(24, False), anchor="mm", fill=CLARO + (int(160 * o),))
    # palavra local, com o sentido quebrado em até duas linhas
    k = cena.get("palavra_na_fala", 1)
    t_card = max(marca(ctx, k) - M + 0.8, 0.9)
    op = suave(tl, t_card, t_card + 0.6)
    if op > 0:
        fw, fs = serif(62, italico=True), fonte(28, False)
        linhas, atual = [], ""
        for pal in e["sentido"].split():
            teste = (atual + " " + pal).strip()
            if d.textlength(teste, font=fs) <= 600 or not atual:
                atual = teste
            else:
                linhas.append(atual); atual = pal
        linhas.append(atual)
        linhas = linhas[:2]
        larg = max([d.textlength(e["palavra"], font=fw)] + [d.textlength(l_, font=fs) for l_ in linhas]) + 70
        x1, y0 = HW - 150, 170
        alt = 110 + 40 * len(linhas)
        d.rounded_rectangle((x1 - larg, y0, x1, y0 + alt), 18, fill=c[0] + (int(205 * op),),
                            outline=c[3] + (int(255 * op),), width=3)
        d.text((x1 - larg + 35, y0 + 60), e["palavra"], font=fw, anchor="lm", fill=c[3] + (int(255 * op),))
        for j, l_ in enumerate(linhas):
            d.text((x1 - larg + 35, y0 + 122 + 40 * j), l_, font=fs, anchor="lm", fill=CLARO + (int(230 * op),))
    credito(d, nome, o)
    legenda_local(d, cena.get("local", ""), 0.3, tl, x=200)
    return img


def c_regioes_abre(cena, tl, dur, ctx):
    nomes = cena["estilos"]
    n = len(nomes)
    larg = HW // n
    img = Image.new("RGBA", (HW, HH), (0, 0, 0, 255))
    for i, nome in enumerate(nomes):
        a = suave(tl, 0.25 * i, 0.25 * i + 0.8)
        faixa = foto(nome).crop((HW // 2 - larg // 2, 0, HW // 2 - larg // 2 + larg, HH)).copy()
        tinta = Image.new("RGBA", faixa.size, estilo(nome)["cores"][1] + (90,))
        faixa.alpha_composite(tinta)
        faixa.putalpha(int(255 * a))
        img.alpha_composite(faixa, (i * larg, 0))
    d = Draw(img)
    d.rectangle((0, 380, HW, 700), fill=(8, 10, 16, 170))
    o = suave(tl, 0.6, 1.3)
    d.text((960, 500), cena.get("titulo", "O mesmo dia no Brasil"), font=serif(104, negrito=True), anchor="mm",
           fill=CLARO + (int(255 * o),))
    d.text((960, 610), cena.get("sub", "21 de dezembro"), font=fonte(42, False), anchor="mm", fill=OURO + (int(255 * o),))
    for i, nome in enumerate(nomes):
        d.text((i * larg + larg / 2, 300), estilo(nome)["nome"], font=fonte(30), anchor="mm",
               fill=CLARO + (int(220 * suave(tl, 0.25 * i + 0.4, 0.25 * i + 1.0)),))
    return img


def c_regioes_barras(cena, tl, dur, ctx):
    img = gradiente((8, 10, 18), (18, 18, 28))
    d = Draw(img)
    o = suave(tl, 0, 0.5)
    d.text((960, 110), cena.get("titulo", "21 de dezembro: horas de Sol"), font=fonte(48), anchor="mm",
           fill=OURO + (int(255 * o),))
    x0, x1 = 660, 1760
    for i, cid in enumerate(cena["cidades"]):
        e = estilo(cid["estilo"])
        c = e["cores"]
        y = 210 + i * 140
        t0 = marca(ctx, cid.get("na_fala", 0)) + 0.25 * i
        oc = suave(tl, t0, t0 + 0.4)
        mini = foto(cid["estilo"], 200, 110)
        m = mini.copy()
        m.putalpha(int(255 * max(oc, 0.25)))
        img.alpha_composite(m, (60, y - 55))
        d = Draw(img)
        d.text((x0 - 30, y), e["nome"], font=fonte(36), anchor="rm", fill=CLARO + (int(255 * max(oc, 0.25)),))
        barra_luz(d, x0, x1, y, 30, cid["nasce"], cid["poe"], cid["rotulo"], c[3], (28, 32, 48),
                  c[0], suave(tl, t0, t0 + 1.2), 1.0)
    for h, rot in ((0, "0h"), (12, "meio-dia"), (24, "24h")):
        d.text((x0 + (x1 - x0) * h / 24, 815), rot, font=fonte(26, False), anchor="mm", fill=CINZA + (int(255 * o),))
    return img


# ---------------------------------------------------------------- mapa de cima para baixo

MAPAS = os.path.join(LIVRES, "mapas")


def _geo(nome):
    caminho = os.path.join(MAPAS, nome + ".json")
    return json.load(open(caminho, encoding="utf-8")) if os.path.exists(caminho) else None


def _aneis(geom):
    if geom["type"] == "Polygon":
        return [np.array(geom["coordinates"][0], dtype=float)]
    if geom["type"] == "MultiPolygon":
        return [np.array(p[0], dtype=float) for p in geom["coordinates"]]
    return []


@lru_cache(maxsize=None)
def _camadas(nome):
    """Contornos prontos para desenhar: estados do Brasil e regiões imediatas do estado da região."""
    info = _geo(nome)
    br = _geo("brasil")
    if not info or not br:
        return None
    estados = [(f["properties"].get("sigla", ""), _aneis(f["geometry"])) for f in br["features"]]
    uf = _geo(info["uf"])
    imediatas = []
    if uf:
        imediatas = [(str(f["properties"].get("codarea")), f["properties"].get("nome", ""), _aneis(f["geometry"]))
                     for f in uf["features"]]
    return info, estados, imediatas


def _caixa(aneis, folga=1.0):
    pts = np.concatenate(aneis)
    x0, y0 = pts.min(0)
    x1, y1 = pts.max(0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return cx, cy, max(x1 - x0, 0.05) * folga, max(y1 - y0, 0.05) * folga


def _vista(caixa, w=HW, h=HH, margem=0.78):
    """Centro e escala (pixels por grau) para a caixa caber na tela; a longitude encolhe com o cosseno da latitude."""
    cx, cy, lw, lh = caixa
    k = math.cos(math.radians(cy))
    esc = min(w * margem / (lw * k), h * margem / lh)
    return cx, cy, esc


def _mistura_vista(a, b, u):
    # a escala anda em log, para a aproximação parecer uma câmera descendo e não um salto no fim
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, math.exp(math.log(a[2]) + (math.log(b[2]) - math.log(a[2])) * u))


def _tela(aneis_pts, vista, k):
    cx, cy, esc = vista
    xs = HW / 2 + (aneis_pts[:, 0] - cx) * esc * k
    ys = HH / 2 - (aneis_pts[:, 1] - cy) * esc
    return list(zip(xs.tolist(), ys.tolist()))


def desenhar_mapa(nome, tl):
    """Brasil com o estado aceso, depois o estado com a região acesa e o ponto da cidade."""
    cam = _camadas(nome)
    if not cam:
        return None
    info, estados, imediatas = cam
    c = estilo(nome)["cores"]
    meu_uf = [a for s, an in estados if s == info["uf"] for a in an]
    acesas = [a for cod, _, an in imediatas if cod in info["imediatas"] for a in an]
    v_br = _vista(_caixa([a for _, an in estados for a in an]))
    v_uf = _vista(_caixa(meu_uf or [np.array([[info["lon"], info["lat"]]])], 1.05))
    v_rg = _vista(_caixa(acesas or meu_uf, 2.4), margem=0.62)
    if tl < 1.0:
        v = v_br
    elif tl < 1.8:
        v = _mistura_vista(v_br, v_uf, suave(tl, 1.0, 1.8))
    elif tl < 2.3:
        v = v_uf
    else:
        v = _mistura_vista(v_uf, v_rg, suave(tl, 2.3, 3.1))
    k = math.cos(math.radians(v[1]))
    img = Image.new("RGB", (HW, HH), (10, 14, 24))
    d = ImageDraw.Draw(img)
    luz_uf = suave(tl, 0.2, 0.8)
    cor_uf = tuple(int(46 + (cc - 46) * luz_uf) for cc in c[1])
    for sigla, an in estados:
        for a in an:
            pts = _tela(a, v, k)
            d.polygon(pts, fill=cor_uf if sigla == info["uf"] else (40, 46, 60), outline=(92, 100, 118))
    luz_rg = suave(tl, 2.2, 2.8)
    municipal = info.get("nivel") == "municipio"
    if imediatas and tl >= 1.8:
        for cod, _, an in imediatas:
            for a in an:
                pts = _tela(a, v, k)
                if cod in info["imediatas"]:
                    cor = tuple(int(cu + (cr - cu) * luz_rg) for cu, cr in zip(c[1], c[3]))
                    d.polygon(pts, fill=cor, outline=cor if municipal else c[4])
                elif not municipal:
                    d.polygon(pts, outline=tuple(min(255, cc + 40) for cc in c[1]))
    img = img.convert("RGBA")
    dd = Draw(img)
    # rótulos: o estado primeiro, depois a região e a cidade
    o1 = suave(tl, 0.3, 0.8)
    dd.text((150, 170), "Brasil", font=fonte(34, False), anchor="ls", fill=CLARO + (int(200 * o1),),
            stroke_width=2, stroke_fill=(0, 0, 0, int(160 * o1)))
    dd.text((150, 240), info["uf_nome"], font=serif(68, negrito=True), anchor="ls", fill=CLARO + (int(255 * o1),),
            stroke_width=3, stroke_fill=(0, 0, 0, int(180 * o1)))
    o2 = suave(tl, 2.5, 3.0)
    if o2 > 0:
        dd.text((150, 320), estilo(nome)["nome"], font=serif(68, negrito=True), anchor="ls",
                fill=c[3] + (int(255 * o2),), stroke_width=3, stroke_fill=(0, 0, 0, int(180 * o2)))
        x, y = _tela(np.array([[info["lon"], info["lat"]]]), v, k)[0]
        dd.ellipse((x - 12, y - 12, x + 12, y + 12), fill=c[4] + (int(255 * o2),), outline=(0, 0, 0, int(255 * o2)), width=3)
        dd.text((x + 22, y), info["cidade"], font=fonte(34), anchor="lm", fill=CLARO + (int(255 * o2),),
                stroke_width=3, stroke_fill=(0, 0, 0, int(200 * o2)))
        dd.text((150, HH - 70), "contorno: regiões imediatas do IBGE", font=fonte(22, False), anchor="ls",
                fill=CINZA + (int(200 * o2),))
    return img


def c_mapa_brasil(cena, tl, dur, ctx):
    """O Brasil inteiro com o ponto de cada região, na ordem da fala, para situar antes de descer."""
    br = _geo("brasil")
    img = Image.new("RGB", (HW, HH), (10, 14, 24))
    if not br:
        return img.convert("RGBA")
    estados = [(f["properties"].get("sigla", ""), _aneis(f["geometry"])) for f in br["features"]]
    v = _vista(_caixa([a for _, an in estados for a in an]), margem=0.86)
    k = math.cos(math.radians(v[1]))
    d = ImageDraw.Draw(img)
    for _, an in estados:
        for a in an:
            d.polygon(_tela(a, v, k), fill=(40, 46, 60), outline=(92, 100, 118))
    img = img.convert("RGBA")
    dd = Draw(img)
    o = suave(tl, 0.1, 0.6)
    dd.text((120, 130), cena.get("titulo", "Onde fica cada um"), font=serif(64, negrito=True), anchor="ls",
            fill=CLARO + (int(255 * o),))
    for i, nome in enumerate(cena["estilos"]):
        info = _geo(nome)
        if not info:
            continue
        c = estilo(nome)["cores"]
        t0 = 0.5 + i * cena.get("passo_s", 0.6)
        oi = suave(tl, t0, t0 + 0.4)
        x, y = _tela(np.array([[info["lon"], info["lat"]]]), v, k)[0]
        dd.ellipse((x - 14, y - 14, x + 14, y + 14), fill=c[3] + (int(255 * oi),), outline=(0, 0, 0, int(255 * oi)), width=3)
        lado = 1 if x < HW * 0.62 else -1
        dd.text((x + lado * 26, y), estilo(nome)["nome"], font=fonte(34), anchor="lm" if lado > 0 else "rm",
                fill=CLARO + (int(255 * oi),), stroke_width=3, stroke_fill=(0, 0, 0, int(200 * oi)))
    return img


def c_ilha_nevoa(cena, tl, dur, ctx):
    """Reserva da cena do Muse para Hy-Brasil: mar escuro, faixas de névoa e uma ilha que aparece e some."""
    img = gradiente((14, 20, 32), (6, 10, 16))
    d = Draw(img)
    d.rectangle((0, 640, HW, HH), fill=(10, 22, 30, 255))
    for y in range(650, HH, 14):
        d.line((0, y, HW, y + 3), fill=(40, 70, 84, 120), width=2)
    vis = suave(tl, 1.0, 2.6) * (1 - suave(tl, dur - 2.0, dur - 0.6))
    pts = [(620, 650), (700, 600), (790, 570), (900, 540), (1010, 556), (1120, 586), (1240, 612), (1320, 650)]
    d.polygon(pts, fill=(30, 46, 44, int(255 * vis)))
    for k in range(6):
        y = 520 + k * 34
        x = (tl * (24 + 9 * k) + k * 310) % (HW + 900) - 900
        d.rounded_rectangle((x, y, x + 900, y + 46), 23, fill=(200, 210, 214, 46))
    o = suave(tl, 0.4, 1.0)
    d.text((960, 230), cena.get("titulo", "Hy-Brasil"), font=serif(88, negrito=True), anchor="mm", fill=CLARO + (int(255 * o),),
           stroke_width=3, stroke_fill=(0, 0, 0, int(180 * o)))
    d.text((960, 320), cena.get("sub", "nos mapas de 1325 a 1873"), font=fonte(38, False), anchor="mm",
           fill=OURO + (int(240 * o),), stroke_width=3, stroke_fill=(0, 0, 0, int(180 * o)))
    return img


# ---------------------------------------------------------------- cena do Muse

_QUADROS = {}


def _video(caminho):
    """Decodifica o vídeo do Muse uma vez para um arquivo bruto em disco e lê quadro a quadro."""
    if caminho in _QUADROS:
        return _QUADROS[caminho]
    bruto = caminho + ".rgb"
    if not os.path.exists(bruto):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", caminho, "-vf",
                        f"scale={HW}:{HH}:force_original_aspect_ratio=increase,crop={HW}:{HH},fps={FPS}",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", bruto], check=True)
    arr = np.memmap(bruto, dtype=np.uint8, mode="r").reshape(-1, HH, HW, 3)
    _QUADROS[caminho] = arr
    return arr


def c_muse(cena, tl, dur, ctx):
    arquivos = [a for a in cena.get("arquivos", []) if os.path.exists(a)]
    if arquivos:
        # os clipes dividem a cena em partes iguais; cada um toca do começo e congela no último quadro
        parte = dur / len(arquivos)
        i = min(int(tl // parte), len(arquivos) - 1)
        q = _video(arquivos[i])
        k = min(int((tl - i * parte) * FPS), len(q) - 1)
        img = Image.fromarray(np.ascontiguousarray(q[k])).convert("RGBA")
        d = Draw(img)
        d.rounded_rectangle((HW - 330, 90, HW - 40, 136), 10, fill=(0, 0, 0, 150))
        d.text((HW - 185, 113), "cena gerada por IA", font=fonte(24, False), anchor="mm", fill=CLARO + (230,))
        legenda_local(d, cena.get("local", ""), 0.4, tl)
        return img
    # sem o arquivo ainda: o desenho de sempre, com a marca do espaço reservado
    from imersivo import CENAS
    img = CENAS[cena.get("reserva", "newgrange")](cena, tl, dur, ctx)
    d = Draw(img)
    d.rounded_rectangle((HW - 520, 90, HW - 40, 136), 10, fill=(120, 40, 40, 200))
    d.text((HW - 280, 113), "espaço para a cena do Muse", font=fonte(24), anchor="mm", fill=CLARO + (240,))
    return img


REGIONAIS = {"regiao": c_regiao, "mapa_brasil": c_mapa_brasil, "ilha_nevoa": c_ilha_nevoa, "regioes_abre": c_regioes_abre, "regioes_barras": c_regioes_barras,
             "muse": c_muse}
