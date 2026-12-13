"""Rascunho da cara de cada série (um quadro de cada), no mesmo estilo do Céu.

Tudo é desenhado por programa a partir de dado ou de cálculo: globo com a linha do dia e
da noite (ephem + mapa Natural Earth, domínio público), sombra do meio-dia calculada,
números da semana e redes cristalinas do carbono. Gera video/saida/moldes/<serie>.png.

Uso: python video/moldes.py
"""

import math
import os
import sys
from datetime import datetime, timedelta

import ephem
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from montar import (CLARO, FUNDO, H, OURO, VERDE, W, caixa_texto, fonte, sprite_brilho)  # noqa: E402

SAIDA = "video/saida/moldes"
CINZA = (151, 166, 157)


def base(serie, capitulo, cor=OURO):
    y = np.linspace(0, 1, H)[:, None, None]
    topo, baixo = np.array([6, 9, 16]), np.array([14, 22, 30])
    arr = np.broadcast_to(topo + (baixo - topo) * y, (H, W, 3)).astype(np.uint8)
    img = Image.fromarray(arr).convert("RGBA")
    d = ImageDraw.Draw(img)
    d.text((W / 2, 250), serie.upper(), font=fonte(36), anchor="mm", fill=cor)
    d.text((W / 2, 298), capitulo, font=fonte(34, False), anchor="mm", fill=CLARO)
    return img, d


def legenda(img, texto, rodape=None):
    camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    caixa_texto(d, texto, fonte(54), W / 2, 1290, CLARO, (0, 0, 0, 165))
    if rodape:
        d.text((W / 2, 1555), rodape, font=fonte(30, False), anchor="mm", fill=CINZA)
    img.alpha_composite(camada)


# ---------------------------------------------------------------- globo

def mundo():
    import warnings
    warnings.filterwarnings("ignore")
    import geopandas as gpd
    try:
        caminho = gpd.datasets.get_path("naturalearth_lowres")
    except Exception:
        caminho = "https://naciscdn.org/naturalearth/110m/cultural/ne_110m_admin_0_countries.zip"
    return gpd.read_file(caminho)


def subsolar(quando_utc):
    s = ephem.Sun(); s.compute(ephem.Date(quando_utc))
    gst = ephem.Observer(); gst.date = ephem.Date(quando_utc); gst.lon = "0"
    lon = math.degrees(s.ra - gst.sidereal_time())
    lon = (lon + 180) % 360 - 180
    return math.degrees(s.dec), lon


def globo(img, cx, cy, R, lat0, lon0, quando_utc, paises, pinos=(), noite_forte=0.75):
    """Projeção ortográfica com o lado da noite escurecido de verdade para o instante dado."""
    la0, lo0 = math.radians(lat0), math.radians(lon0)

    def proj(lat, lon):
        la, lo = np.radians(lat), np.radians(lon)
        cosc = np.sin(la0) * np.sin(la) + np.cos(la0) * np.cos(la) * np.cos(lo - lo0)
        x = np.cos(la) * np.sin(lo - lo0)
        y = np.cos(la0) * np.sin(la) - np.sin(la0) * np.cos(la) * np.cos(lo - lo0)
        return cx + R * x, cy - R * y, cosc

    camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    d.ellipse((cx - R, cy - R, cx + R, cy + R), fill=(18, 40, 62, 255))
    for geom in paises.geometry:
        polys = getattr(geom, "geoms", [geom])
        for p in polys:
            lon, lat = np.array(p.exterior.coords.xy)
            x, y, c = proj(lat, lon)
            if (c > 0).sum() < 3:
                continue
            pts = [(xi, yi) for xi, yi, ci in zip(x, y, c) if ci > 0]
            if len(pts) >= 3:
                d.polygon(pts, fill=(52, 92, 78, 255), outline=(98, 194, 163, 120))
    # noite: para cada pixel do disco, ângulo até o ponto subsolar
    dec, slon = subsolar(quando_utc)
    yy, xx = np.mgrid[0:H, 0:W]
    X, Y = (xx - cx) / R, (cy - yy) / R
    dentro = X ** 2 + Y ** 2 <= 1
    Z = np.sqrt(np.clip(1 - X ** 2 - Y ** 2, 0, 1))
    # coordenadas do pixel na esfera (inverso da ortográfica)
    lat = np.arcsin(np.clip(Z * math.sin(la0) + Y * math.cos(la0), -1, 1))
    lon = lo0 + np.arctan2(X, Z * math.cos(la0) - Y * math.sin(la0))
    cosz = (np.sin(lat) * math.sin(math.radians(dec)) +
            np.cos(lat) * math.cos(math.radians(dec)) * np.cos(lon - math.radians(slon)))
    escuro = np.clip(0.5 - cosz * 6, 0, 1) * noite_forte * dentro
    sombra = np.zeros((H, W, 4), np.uint8)
    sombra[..., 2] = 12
    sombra[..., 3] = (escuro * 255).astype(np.uint8)
    camada.alpha_composite(Image.fromarray(sombra, "RGBA"))
    img.alpha_composite(camada)
    d = ImageDraw.Draw(img)
    d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=(98, 194, 163, 180), width=3)
    vela = sprite_brilho(9, (255, 196, 110), 1.0)
    for pino in pinos:
        nome, la, lo, lado = pino[:4]
        dy = pino[4] if len(pino) > 4 else 0
        x, y, c = proj(la, lo)
        if c <= 0:
            continue
        img.alpha_composite(vela, (int(x - vela.width / 2), int(y - vela.height / 2)))
        f = fonte(38)
        larg = d.textlength(nome, font=f)
        x0 = x + 26 if lado > 0 else x - 26 - larg - 28
        x0 = max(12, min(W - larg - 40, x0))
        ly = y + dy
        if dy:
            d.line((x, y, x0 + (larg + 28 if lado < 0 else 0), ly), fill=OURO, width=2)
        d.rounded_rectangle((x0, ly - 26, x0 + larg + 28, ly + 26), 18, fill=(10, 14, 22, 215), outline=OURO, width=2)
        d.text((x0 + 14 + larg / 2, ly), nome, font=f, anchor="mm", fill=CLARO)


# ---------------------------------------------------------------- séries

def festas(paises):
    img, d = base("A volta ao mundo em festas", "capítulo 1: dezembro acende")
    quando = datetime(2026, 12, 13, 21, 0)  # 18h de Brasília, domingo de Santa Luzia
    globo(img, W / 2, 740, 350, 25, -10, quando, paises,
          [("Estocolmo", 59.33, 18.07, 1), ("Oslo", 59.91, 10.75, -1),
           ("Siracusa", 37.08, 15.29, 1), ("Rio", -22.91, -43.17, 1)])
    d = ImageDraw.Draw(img)
    d.text((W / 2, 1125), "13/12 · Santa Luzia · noite e dia calculados para as 18h de Brasília",
           font=fonte(28, False), anchor="mm", fill=CINZA)
    legenda(img, "Domingo foi Santa Luzia: velas na Suécia, na Noruega, em Siracusa e missa no Rio.")
    return img


def culturas(paises):
    img, d = base("Os relógios do mundo", "capítulo 1: uma noite, três nomes", VERDE)
    quando = datetime(2026, 12, 21, 20, 49)  # solstício, 17h49 de Brasília
    globo(img, W / 2, 800, 320, 5, 30, quando, paises,
          [("Shab-e Yalda · Irã", 32.4, 53.7, -1, 70), ("Dongzhi · China", 34.3, 108.9, -1, -70),
           ("Litha · Sul", -22.9, -43.2, 1, 0)], noite_forte=0.8)
    d = ImageDraw.Draw(img)
    d.text((W / 2, 400), "21/12 · 17h49 de Brasília", font=fonte(46), anchor="mm", fill=OURO)
    d.text((W / 2, 1140), "o mesmo instante: noite longa no norte, dia longo no sul",
           font=fonte(30, False), anchor="mm", fill=CINZA)
    legenda(img, "Mas é o mesmo instante: 17h49 em Brasília. O que muda é de que lado da Terra você olha.")
    return img


def natureza():
    img, d = base("O verão por dentro", "capítulo 1: o verão chegou antes", VERDE)
    lat = -15.8  # Brasília
    chao, px = 1080, W / 2
    alt_poste = 330
    d.line((60, chao, W - 60, chao), fill=CINZA, width=3)
    d.text((90, chao + 40), "sul", font=fonte(34), anchor="lm", fill=CINZA)
    d.text((W - 90, chao + 40), "norte", font=fonte(34), anchor="rm", fill=CINZA)
    for dec, nome, cor in ((-23.44, "dezembro", OURO), (23.44, "junho", (120, 170, 220))):
        z = lat - dec                      # distância zenital ao meio-dia (graus, + = Sol ao sul)
        alt = 90 - abs(z)
        comp = alt_poste / math.tan(math.radians(alt))
        sentido = 1 if z < 0 else -1       # sombra vai para o lado oposto ao Sol: Sol ao norte -> sombra ao sul
        sentido = -sentido
        x2 = px + sentido * comp
        d.line((px, chao, x2, chao), fill=cor, width=14)
        d.text((x2 + sentido * 20, chao - 40), f"{nome}: {comp / alt_poste:.2f} × a altura".replace(".", ","),
               font=fonte(34), anchor="lm" if sentido > 0 else "rm", fill=cor)
        sx = px - sentido * 560 * math.cos(math.radians(alt))
        sy = chao - 560 * math.sin(math.radians(alt))
        # raio de sol que passa rente ao topo do poste e marca a ponta da sombra
        d.line((sx, sy, x2, chao), fill=cor + (110,), width=2)
        img.alpha_composite(sprite_brilho(14, (255, 230, 160) if cor == OURO else (190, 215, 245), 1.0),
                            (int(sx - 98), int(sy - 98)))
        d = ImageDraw.Draw(img)
        d.text((sx, sy - 70), f"Sol {nome}: {alt:.0f}°", font=fonte(32, False), anchor="mm", fill=cor)
    d.rectangle((px - 8, chao - alt_poste, px + 8, chao), fill=CLARO)
    d.text((W / 2, 400), "sombra do meio-dia em Brasília", font=fonte(44), anchor="mm", fill=OURO)
    legenda(img, "Então o que o calendário marca? O instante em que o Sol do meio-dia chega mais ao sul e começa a voltar.",
            "Sol ao meio-dia calculado para a latitude de Brasília")
    return img


def economia():
    img, d = base("O preço da semana", "capítulo 1: o tomate e a Selic")
    cartas = [("IPCA de novembro", "0,36%", "o tomate puxou", (225, 90, 70)),
              ("Selic", "13,75%", "mantida por unanimidade em 9/12", OURO),
              ("Dólar", "R$ 5,74", "fechamento da última semana", VERDE)]
    y = 420
    for tit, valor, sub, cor in cartas:
        d.rounded_rectangle((110, y, W - 110, y + 218), 32, fill=(10, 14, 22, 235), outline=cor, width=3)
        d.text((160, y + 55), tit, font=fonte(40, False), anchor="lm", fill=CLARO)
        d.text((160, y + 122), valor, font=fonte(84), anchor="lm", fill=cor)
        d.text((160, y + 192), sub, font=fonte(30, False), anchor="lm", fill=CINZA)
        y += 240
    legenda(img, "Na quarta passada, o Copom manteve a Selic em 13,75%, todos de acordo. Hoje sai a ata.",
            "números da pauta da semana da Agenda do Mundo (IBGE e Banco Central)")
    return img


def rede(tipo, n=3):
    pts = []
    if tipo == "grafite":
        a, c = 1.42, 3.35
        for camada in range(3):
            dx = 0 if camada % 2 == 0 else a
            for i in range(-3, 4):
                for j in range(-3, 4):
                    base_x = i * 1.5 * a + dx
                    base_y = j * math.sqrt(3) * a + (i % 2) * math.sqrt(3) / 2 * a
                    for ox in (0, a):
                        x, y = base_x + ox, base_y
                        if abs(x) < 3.6 and abs(y) < 3.6:
                            pts.append((x, y, (camada - 1) * c))
        lig = 1.5
    else:
        a = 3.567
        bases = [(0, 0, 0), (0, .5, .5), (.5, 0, .5), (.5, .5, 0)]
        for i in range(-1, 2):
            for j in range(-1, 2):
                for k in range(-1, 2):
                    for b in bases:
                        for e in ((0, 0, 0), (.25, .25, .25)):
                            p = np.array([i + b[0] + e[0], j + b[1] + e[1], k + b[2] + e[2]]) * a
                            if np.all(np.abs(p) <= a * 1.01):
                                pts.append(tuple(p))
        lig = 1.6
    return np.array(pts), lig


def desenha_rede(img, pts, lig, cx, cy, escala, rot):
    ry, rx = rot
    Ry = np.array([[math.cos(ry), 0, math.sin(ry)], [0, 1, 0], [-math.sin(ry), 0, math.cos(ry)]])
    Rx = np.array([[1, 0, 0], [0, math.cos(rx), -math.sin(rx)], [0, math.sin(rx), math.cos(rx)]])
    q = pts @ (Rx @ Ry).T
    d = ImageDraw.Draw(img)
    dist = np.linalg.norm(pts[:, None] - pts[None], axis=2)
    for i, j in zip(*np.where((dist > 0.1) & (dist < lig))):
        if i < j:
            d.line((cx + q[i, 0] * escala, cy - q[i, 1] * escala, cx + q[j, 0] * escala, cy - q[j, 1] * escala),
                   fill=(120, 140, 150, 160), width=3)
    for k in np.argsort(q[:, 2]):
        x, y, z = cx + q[k, 0] * escala, cy - q[k, 1] * escala, q[k, 2]
        r = 11 + 1.2 * z
        luz = int(np.clip(150 + 18 * z, 90, 235))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(luz, luz, luz + 10), outline=(30, 30, 40))


def ciencia():
    img, d = base("Aconteceu nesta semana", "capítulo 1: o diamante de fábrica")
    g, lg = rede("grafite")
    dm, ld = rede("diamante")
    desenha_rede(img, g, lg, 270, 740, 34, (0.5, 1.2))
    desenha_rede(img, dm, ld, 820, 740, 40, (0.6, 0.45))
    d = ImageDraw.Draw(img)
    d.text((270, 1010), "grafite", font=fonte(44), anchor="mm", fill=CLARO)
    d.text((270, 1058), "camadas planas", font=fonte(32, False), anchor="mm", fill=CINZA)
    d.text((820, 1010), "diamante", font=fonte(44), anchor="mm", fill=CLARO)
    d.text((820, 1058), "rede 3D", font=fonte(32, False), anchor="mm", fill=CINZA)
    d.text((W / 2, 470), "16/12/1954", font=fonte(64), anchor="mm", fill=OURO)
    d.text((545, 700), "→", font=fonte(80), anchor="mm", fill=OURO)
    d.text((545, 790), "pressão", font=fonte(30, False), anchor="mm", fill=OURO)
    d.text((545, 830), "+ calor", font=fonte(30, False), anchor="mm", fill=OURO)
    legenda(img, "O carbono não muda de arranjo por vontade: precisa de pressão e calor enormes.",
            "redes desenhadas com as distâncias reais entre os átomos")
    return img


def main():
    os.makedirs(SAIDA, exist_ok=True)
    paises = mundo()
    quadros = {"festas": festas(paises), "culturas": culturas(paises), "natureza": natureza(),
               "economia": economia(), "ciencia": ciencia()}
    for nome, im in quadros.items():
        im.convert("RGB").save(os.path.join(SAIDA, nome + ".png"))
    miniaturas = [im.convert("RGB").resize((360, 640)) for im in quadros.values()]
    folha = Image.new("RGB", (360 * len(miniaturas) + 20 * (len(miniaturas) - 1), 640), FUNDO)
    for i, m in enumerate(miniaturas):
        folha.paste(m, (i * 380, 0))
    folha.save(os.path.join(SAIDA, "todas.png"))
    print("ok")


if __name__ == "__main__":
    main()
