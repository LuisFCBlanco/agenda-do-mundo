"""Cenas em tela cheia do vídeo longo (formato imersivo).

Cada cena recebe (cena, tl, dur, ctx): tl é o tempo dentro da cena, dur a duração e
ctx["marcas"] o início de cada fala, para o desenho acompanhar a narração.
Parâmetros de texto vêm do JSON do episódio, então dá para reaproveitar as cenas genéricas
(palavra, citação, linha do tempo, números, debate, frase) em outros episódios.
"""

import math

import numpy as np
from PIL import Image

from montar import CLARO, OURO, colar, fonte, suave
from serie import CINZA, VERMELHO, chama
from imersivo import Draw, HW, HH, estrelas, gradiente, legenda_local, marca, serif, sprite_brilho

PAPEL = (232, 216, 178)
TINTA = (60, 42, 28)
AZUL = (98, 150, 194)
VERDE = (90, 150, 100)


def na(ctx, item, padrao=0):
    """Momento em que um item aparece: no início da fala indicada em "na_fala"."""
    return marca(ctx, item.get("na_fala", padrao))


def fundo_noite(seed=1, tl=0.0, topo=(6, 10, 22), baixo=(18, 20, 34), n=120):
    img = gradiente(topo, baixo)
    estrelas(img, n, HH * 0.8, seed, tl)
    return img


def quebrar(d, texto, f, larg):
    linhas, atual = [], ""
    for p in texto.split():
        teste = (atual + " " + p).strip()
        if d.textlength(teste, font=f) <= larg:
            atual = teste
        else:
            linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    return linhas


# ---------------------------------------------------------------- genéricas

def c_palavra(cena, tl, dur, ctx):
    """Etimologia: a palavra grande, depois as partes com o significado embaixo."""
    img = gradiente((14, 12, 20), (26, 20, 24))
    colar(img, sprite_brilho(300, (255, 190, 110), 0.5), 960, 380, 0.25)
    d = Draw(img)
    o = suave(tl, 0.0, 0.6)
    d.text((960, 140), cena.get("lingua", ""), font=fonte(36, False), anchor="mm", fill=CINZA + (int(255 * o),))
    d.text((960, 300), cena["palavra"], font=serif(120, negrito=True), anchor="mm", fill=OURO + (int(255 * o),))
    partes = cena.get("partes", [])
    n = len(partes)
    for i, pt in enumerate(partes):
        op = suave(tl, na(ctx, pt) + 0.2 * i, na(ctx, pt) + 0.2 * i + 0.6)
        if op <= 0:
            continue
        x = 960 + (i - (n - 1) / 2) * 520
        d.rounded_rectangle((x - 230, 450, x + 230, 640), 20, fill=(255, 255, 255, int(18 * op)),
                            outline=OURO + (int(160 * op),), width=3)
        d.text((x, 510), pt["txt"], font=serif(60, italico=True), anchor="mm", fill=CLARO + (int(255 * op),))
        d.text((x, 590), pt["sig"], font=fonte(36, False), anchor="mm", fill=CINZA + (int(255 * op),))
        if i < n - 1:
            d.text((x + 260, 545), "+", font=fonte(60), anchor="mm", fill=CINZA + (int(255 * op),))
    if cena.get("resumo"):
        r = cena["resumo"]
        orr = suave(tl, na(ctx, r), na(ctx, r) + 0.7)
        d.text((960, 760), r["txt"], font=fonte(64), anchor="mm", fill=CLARO + (int(255 * orr),))
    return img


def c_citacao(cena, tl, dur, ctx):
    """Pergaminho com linhas que acendem na fala certa (documentos, cartas, versículos)."""
    img = gradiente((18, 14, 12), (30, 24, 18))
    colar(img, sprite_brilho(260, (255, 200, 120), 0.5), 960, 480, 0.35)
    d = Draw(img)
    o = suave(tl, 0.0, 0.8)
    x0, y0, x1, y1 = 360, 120, 1560, 850
    d.rounded_rectangle((x0, y0, x1, y1), 18, fill=PAPEL + (int(255 * o),))
    d.rounded_rectangle((x0 + 18, y0 + 18, x1 - 18, y1 - 18), 10, outline=(170, 140, 96, int(200 * o)), width=3)
    y = 210
    for ln in cena["linhas"]:
        ol = suave(tl, na(ctx, ln), na(ctx, ln) + 0.7)
        tam = ln.get("tam", 50)
        f = serif(tam, italico=ln.get("italico", False), negrito=ln.get("negrito", False))
        cor = (150, 36, 32) if ln.get("vermelho") else TINTA
        for sub in quebrar(d, ln["txt"], f, 1050):
            d.text((960, y), sub, font=f, anchor="mm", fill=cor + (int(255 * o * max(ol, 0.12)),))
            y += int(tam * 1.25)
        if ln.get("trad"):
            ft = fonte(34, False)
            for sub in quebrar(d, ln["trad"], ft, 1050):
                d.text((960, y), sub, font=ft, anchor="mm", fill=(110, 80, 56, int(255 * ol)))
                y += 44
        y += 26
    if cena.get("autor"):
        d.text((960, 790), cena["autor"], font=serif(38), anchor="mm", fill=TINTA + (int(210 * o),))
    legenda_local(d, cena.get("local", ""), 0.4, tl)
    return img


def c_linha(cena, tl, dur, ctx):
    """Linha do tempo: marcos aparecem na fala indicada, com barra que cresce."""
    img = gradiente((10, 12, 22), (20, 22, 30))
    d = Draw(img)
    o = suave(tl, 0.0, 0.6)
    if cena.get("titulo"):
        d.text((960, 150), cena["titulo"], font=fonte(54), anchor="mm", fill=CLARO + (int(255 * o),))
    x0, x1, y = 300, 1620, 520
    d.line((x0, y, x1, y), fill=CINZA + (int(200 * o),), width=4)
    for i, it in enumerate(cena["itens"]):
        oi = suave(tl, na(ctx, it), na(ctx, it) + 0.6)
        if oi <= 0:
            continue
        x = x0 + (x1 - x0) * it["pos"]
        cor = tuple(it.get("cor", OURO))
        acima = i % 2 == 0
        d.ellipse((x - 16, y - 16, x + 16, y + 16), fill=cor + (int(255 * oi),))
        yy = y - 110 if acima else y + 110
        d.line((x, y, x, yy + (40 if acima else -40)), fill=cor + (int(160 * oi),), width=3)
        d.text((x, yy - (10 if acima else -10)), it["ano"], font=fonte(50), anchor="mm", fill=cor + (int(255 * oi),))
        fl = fonte(32, False)
        subs = quebrar(d, it["txt"], fl, 380)
        for k, sub in enumerate(subs):
            dy = (-70 - 40 * (len(subs) - 1 - k)) if acima else (60 + 40 * k)
            d.text((x, yy + dy), sub, font=fl, anchor="mm", fill=CLARO + (int(235 * oi),))
    return img


def c_numeros(cena, tl, dur, ctx):
    """Dois ou três cartões com um número grande cada."""
    img = fundo_noite(5, tl, (8, 12, 26), (22, 26, 40), 60)
    d = Draw(img)
    cs = cena["cartoes"]
    n = len(cs)
    for i, c in enumerate(cs):
        oc = suave(tl, na(ctx, c, i), na(ctx, c, i) + 0.6)
        if oc <= 0:
            continue
        x = 960 + (i - (n - 1) / 2) * 560
        sub = (1 - oc) * 40
        d.rounded_rectangle((x - 250, 260 + sub, x + 250, 760 + sub), 28, fill=(255, 255, 255, int(22 * oc)),
                            outline=tuple(c.get("cor", OURO)) + (int(200 * oc),), width=4)
        d.text((x, 340 + sub), c["titulo"], font=fonte(40), anchor="mm", fill=CINZA + (int(255 * oc),))
        d.text((x, 500 + sub), c["valor"], font=fonte(110), anchor="mm", fill=tuple(c.get("cor", OURO)) + (int(255 * oc),))
        for k, s in enumerate(quebrar(d, c.get("sub", ""), fonte(34, False), 440)):
            d.text((x, 640 + sub + 42 * k), s, font=fonte(34, False), anchor="mm", fill=CLARO + (int(230 * oc),))
    legenda_local(d, cena.get("local", ""), 0.4, tl)
    return img


def c_debate(cena, tl, dur, ctx):
    """Ideias em disputa lado a lado, cada uma com quem defende e de quando é."""
    img = gradiente((16, 14, 22), (26, 22, 30))
    d = Draw(img)
    o = suave(tl, 0.0, 0.6)
    if cena.get("titulo"):
        d.text((960, 120), cena["titulo"], font=fonte(52), anchor="mm", fill=OURO + (int(255 * o),))
    cs = cena["lados"]
    n = len(cs)
    larg = 1600 / n - 40
    for i, c in enumerate(cs):
        oc = suave(tl, na(ctx, c, i), na(ctx, c, i) + 0.6)
        if oc <= 0:
            continue
        x = 160 + (larg + 40) * i + larg / 2
        cor = tuple(c.get("cor", AZUL))
        d.rounded_rectangle((x - larg / 2, 200, x + larg / 2, 740), 24, fill=cor + (int(40 * oc),),
                            outline=cor + (int(220 * oc),), width=4)
        d.text((x, 290), c["titulo"], font=fonte(44), anchor="mm", fill=CLARO + (int(255 * oc),))
        y = 380
        for s in quebrar(d, c["ideia"], fonte(36, False), larg - 60):
            d.text((x, y), s, font=fonte(36, False), anchor="mm", fill=CLARO + (int(235 * oc),))
            y += 48
        d.text((x, 700), c.get("quem", ""), font=fonte(32, False), anchor="mm", fill=CINZA + (int(255 * oc),))
    if cena.get("veredito"):
        v = cena["veredito"]
        ov = suave(tl, na(ctx, v), na(ctx, v) + 0.6)
        if ov > 0:
            d.rounded_rectangle((460, 780, 1460, 850), 16, fill=(0, 0, 0, int(170 * ov)))
            d.text((960, 815), v["txt"], font=fonte(40), anchor="mm", fill=OURO + (int(255 * ov),))
    return img


def c_frase(cena, tl, dur, ctx):
    """Frase de fecho de capítulo, com cabeçalho (ex.: O que eles já sabiam)."""
    img = fundo_noite(21, tl, (6, 8, 18), (20, 18, 30), 160)
    colar(img, sprite_brilho(200, (255, 190, 110), 0.5), 960, 520, 0.2)
    d = Draw(img)
    o = suave(tl, 0.0, 0.8)
    d.text((960, 260), cena.get("cabeca", "O que eles já sabiam"), font=fonte(44), anchor="mm", fill=OURO + (int(255 * o),))
    f = serif(60, italico=True)
    linhas = quebrar(d, cena["frase"], f, 1400)
    y = 520 - (len(linhas) - 1) * 40
    for s in linhas:
        d.text((960, y), s, font=f, anchor="mm", fill=CLARO + (int(255 * o),))
        y += 80
    return img


def c_vela(cena, tl, dur, ctx):
    """Uma vela no escuro, para os momentos de pensar junto."""
    img = gradiente((6, 6, 10), (14, 12, 14))
    acende = suave(tl, 0.2, 1.2)
    colar(img, sprite_brilho(380, (255, 160, 80), 0.5), 960, 560, 0.35 * acende)
    d = Draw(img)
    d.rectangle((0, 860, HW, HH), fill=(20, 16, 14, 255))
    d.rounded_rectangle((900, 520, 1020, 880), 12, fill=(236, 228, 210, 255))
    d.rectangle((900, 520, 922, 880), fill=(250, 246, 236, 130))
    d.line((960, 520, 960, 498), fill=(40, 34, 30, 255), width=4)
    chama(img, 960, 502, 110 * acende, tl, acende, 3)
    if cena.get("texto"):
        ot = suave(tl, 1.0, 1.8)
        Draw(img).text((960, 230), cena["texto"], font=fonte(60), anchor="mm", fill=OURO + (int(255 * ot),))
    return img


# ---------------------------------------------------------------- o céu

def c_terra(cena, tl, dur, ctx):
    """A Terra inclinada com o Sol à esquerda: o norte fica virado para longe dele em dezembro."""
    img = fundo_noite(3, tl, (2, 4, 12), (6, 10, 20), 200)
    colar(img, sprite_brilho(160, (255, 220, 140), 1.0), 160, 540, 1.0)
    d = Draw(img)
    for k in range(9):
        y = 300 + k * 60
        d.line((300, y, 600, y), fill=(255, 220, 140, 40), width=3)
    cx, cy, r = 1140, 540, 330
    inc = math.radians(23.5)
    o_inc = suave(tl, marca(ctx, 0) + 0.3, marca(ctx, 0) + 1.6)
    ang = inc * o_inc
    # oceano e continentes simples que andam com o giro
    disco = Image.new("RGBA", (2 * r, 2 * r))
    dd = Draw(disco)
    dd.ellipse((0, 0, 2 * r, 2 * r), fill=(40, 90, 150, 255))
    rng = np.random.default_rng(7)
    giro = tl * 0.15
    for _ in range(14):
        lon = (rng.uniform(0, 2 * math.pi) + giro) % (2 * math.pi)
        lat = rng.uniform(-1.1, 1.2)
        if math.cos(lon) < 0:
            continue
        x = r + r * math.cos(lat) * math.sin(lon)
        y = r - r * math.sin(lat)
        s = 40 + 60 * math.cos(lon)
        dd.ellipse((x - s, y - s * 0.6, x + s, y + s * 0.6), fill=(80, 140, 90, 255))
    for la in (-60, -30, 0, 30, 60):
        yy = r - r * math.sin(math.radians(la))
        w = r * math.cos(math.radians(la))
        dd.arc((r - w, yy - 8, r + w, yy + 8), 0, 180, fill=(255, 255, 255, 70 if la else 140), width=2)
    disco = disco.rotate(-math.degrees(ang), resample=Image.BICUBIC)
    mask = Image.new("L", (2 * r, 2 * r), 0)
    Draw(mask).ellipse((0, 0, 2 * r, 2 * r), fill=255)
    img.paste(disco, (cx - r, cy - r), mask)
    # lado da noite (direita): o Sol está à esquerda
    noite = Image.new("RGBA", (2 * r, 2 * r))
    Draw(noite).rectangle((r - 10, 0, 2 * r, 2 * r), fill=(0, 0, 10, 170))
    nm = Image.new("L", (2 * r, 2 * r), 0)
    Draw(nm).ellipse((0, 0, 2 * r, 2 * r), fill=255)
    img.paste(noite, (cx - r, cy - r), Image.fromarray((np.asarray(nm) * (np.asarray(noite.getchannel("A")) / 255)).astype(np.uint8)))
    d = Draw(img)
    # eixo
    ex, ey = math.sin(ang) * (r + 90), math.cos(ang) * (r + 90)
    d.line((cx - ex, cy + ey, cx + ex, cy - ey), fill=CLARO + (230,), width=5)
    d.line((cx, cy - r - 90, cx, cy - r - 10), fill=CINZA + (int(160 * o_inc),), width=3)
    if o_inc > 0.5:
        d.text((cx + r + 120, cy - r + 10), "23,5°", font=fonte(52), anchor="mm", fill=OURO + (int(255 * o_inc),))
    on = suave(tl, marca(ctx, 1), marca(ctx, 1) + 0.6)
    if on > 0:
        d.text((480, 140), "dezembro:", font=fonte(44), anchor="mm", fill=OURO + (int(255 * on),))
        d.text((480, 200), "o norte virado", font=fonte(44), anchor="mm", fill=CLARO + (int(255 * on),))
        d.text((480, 255), "para longe do Sol", font=fonte(44), anchor="mm", fill=CLARO + (int(255 * on),))
        d.text((cx + r * 0.25, cy - r * 0.72), "N", font=fonte(54), anchor="mm", fill=CLARO + (int(255 * on),))
        d.text((cx - r * 0.15, cy + r * 0.80), "S", font=fonte(54), anchor="mm", fill=OURO + (int(255 * on),))
    return img


def c_luz_do_dia(cena, tl, dur, ctx):
    """Barras de 24 horas: a parte clara é o tempo de Sol no dia 21 em cada cidade."""
    img = gradiente((8, 10, 22), (16, 18, 30))
    d = Draw(img)
    o = suave(tl, 0.0, 0.5)
    d.text((960, 120), cena.get("titulo", "21 de dezembro"), font=fonte(52), anchor="mm", fill=OURO + (int(255 * o),))
    x0, x1 = 520, 1720
    for i, c in enumerate(cena["cidades"]):
        y = 300 + i * 200
        oc = suave(tl, na(ctx, c, i), na(ctx, c, i) + 0.4)
        d.text((x0 - 40, y), c["nome"], font=fonte(46), anchor="rm", fill=CLARO + (int(255 * max(oc, 0.2)),))
        d.rounded_rectangle((x0, y - 34, x1, y + 34), 34, fill=(30, 36, 60, 255))
        if oc > 0:
            a, b = c["nasce"] / 24, c["poe"] / 24
            meio = (a + b) / 2
            aa = meio - (meio - a) * suave(tl, na(ctx, c, i), na(ctx, c, i) + 1.2)
            bb = meio + (b - meio) * suave(tl, na(ctx, c, i), na(ctx, c, i) + 1.2)
            d.rounded_rectangle((x0 + (x1 - x0) * aa, y - 34, x0 + (x1 - x0) * bb, y + 34), 34,
                                fill=(255, 210, 110, 255))
            d.text((x0 + (x1 - x0) * meio, y), c["rotulo"], font=fonte(40), anchor="mm",
                   fill=(40, 30, 20, int(255 * oc)))
    for h, rot in ((0, "0h"), (12, "meio-dia"), (24, "24h")):
        d.text((x0 + (x1 - x0) * h / 24, 880), rot, font=fonte(30, False), anchor="mm", fill=CINZA + (int(255 * o),))
    return img


def c_cabana(cena, tl, dur, ctx):
    """Cabana na neve: luz pouca, lenha e estoque que diminuem."""
    img = fundo_noite(11, tl, (4, 6, 16), (24, 28, 44), 140)
    d = Draw(img)
    d.rectangle((0, 800, HW, HH), fill=(210, 216, 228, 255))
    rng = np.random.default_rng(4)
    for _ in range(160):
        x = (rng.uniform(0, HW) + tl * rng.uniform(10, 30)) % HW
        y = (rng.uniform(0, HH) + tl * rng.uniform(40, 80)) % HH
        d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(240, 244, 250, 180))
    # cabana
    d.polygon([(560, 820), (560, 560), (900, 400), (1240, 560), (1240, 820)], fill=(70, 50, 40, 255))
    d.polygon([(520, 580), (900, 370), (1280, 580), (1280, 600), (900, 400), (520, 600)], fill=(230, 236, 244, 255))
    colar(img, sprite_brilho(90, (255, 170, 80), 0.9), 760, 650, 0.6)
    d = Draw(img)
    d.rectangle((700, 600, 820, 700), fill=(255, 180, 90, 255))
    d.line((760, 600, 760, 700), fill=(70, 50, 40, 255), width=6)
    d.rectangle((960, 640, 1080, 820), fill=(50, 36, 30, 255))
    # lenha e estoque
    p = suave(tl, marca(ctx, 3), marca(ctx, 3) + 2.5)
    n_lenha = int(9 * (1 - 0.7 * p))
    for k in range(n_lenha):
        x = 1340 + (k % 3) * 70
        y = 790 - (k // 3) * 50
        d.ellipse((x - 32, y - 24, x + 32, y + 24), fill=(120, 80, 46, 255), outline=(80, 54, 30, 255), width=4)
    ob = suave(tl, marca(ctx, 2), marca(ctx, 2) + 0.6)
    if ob > 0:
        d.text((1500, 300), "comida do outono", font=fonte(36), anchor="mm", fill=CLARO + (int(255 * ob),))
        d.rounded_rectangle((1340, 330, 1660, 380), 20, outline=CLARO + (int(200 * ob),), width=3)
        d.rounded_rectangle((1344, 334, 1344 + 312 * (1 - 0.75 * p), 376), 18, fill=(VERMELHO if p > 0.6 else OURO) + (int(255 * ob),))
    oh = suave(tl, marca(ctx, 1), marca(ctx, 1) + 0.6)
    if oh > 0:
        d.text((300, 300), "6 h de luz", font=fonte(64), anchor="mm", fill=OURO + (int(255 * oh),))
    return img


def c_nascente(cena, tl, dur, ctx):
    """Onde o Sol nasce, dia após dia: anda para o sul e, perto do dia 21, para."""
    img = gradiente((14, 20, 44), (120, 80, 70))
    d = Draw(img)
    d.rectangle((0, 760, HW, HH), fill=(20, 24, 20, 255))
    for k in range(16):
        x = k * 130
        d.polygon([(x - 80, 762), (x + 20, 720 - (k * 29) % 40), (x + 110, 762)], fill=(20, 24, 20, 255))
    d.text((300, 820), "nordeste", font=fonte(34, False), anchor="mm", fill=CINZA + (255,))
    d.text((1620, 820), "sudeste", font=fonte(34, False), anchor="mm", fill=CINZA + (255,))
    # pontos do nascer: outono (espaçados) e depois parados
    p = suave(tl, marca(ctx, 1), marca(ctx, 1) + 5.0)
    xs = [420 + 1000 * (1 - math.cos(math.pi / 2 * u)) for u in np.linspace(0, 1, 14)]
    n = int(len(xs) * p)
    for k in range(n):
        colar(img, sprite_brilho(18, (255, 200, 120), 1.0), xs[k], 750, 0.35 + 0.65 * (k == n - 1))
    pare = suave(tl, marca(ctx, 2), marca(ctx, 2) + 0.6)
    if pare > 0:
        x = xs[-1]
        for j in range(7):
            colar(img, sprite_brilho(18, (255, 220, 150), 1.0), x + j * 1.5, 750, 0.5 * pare)
        d = Draw(img)
        d.text((x, 640), "parado", font=fonte(54), anchor="mm", fill=OURO + (int(255 * pare),))
    oc = suave(tl, marca(ctx, 3), marca(ctx, 3) + 0.6)
    if oc > 0:
        d = Draw(img)
        d.rounded_rectangle((560, 130, 1360, 290), 20, fill=(0, 0, 0, int(150 * oc)))
        d.text((960, 180), "Irlanda, 18 a 25 de dezembro", font=fonte(40), anchor="mm", fill=CLARO + (int(255 * oc),))
        d.text((960, 245), "anda menos de 1/5 da largura do Sol", font=fonte(40), anchor="mm", fill=OURO + (int(255 * oc),))
    return img


def c_fogueira(cena, tl, dur, ctx):
    """Vigília: gente em volta do fogo olhando o horizonte."""
    img = fundo_noite(17, tl, (4, 6, 14), (30, 24, 34), 180)
    d = Draw(img)
    d.rectangle((0, 820, HW, HH), fill=(16, 14, 12, 255))
    colar(img, sprite_brilho(220, (255, 140, 60), 0.8), 960, 800, 0.6)
    d = Draw(img)
    for k in range(5):
        d.line((880 + k * 40, 840, 1040 - k * 30, 790), fill=(90, 60, 36, 255), width=16)
    for j, dx in enumerate((-50, -15, 20, 55, 0)):
        chama(img, 960 + dx, 810, 170 if dx == 0 else 110, tl, 1.0, semente=j)
    d = Draw(img)
    for x, h in ((640, 230), (740, 200), (1180, 220), (1290, 240)):
        d.ellipse((x - 34, 820 - h - 70, x + 34, 820 - h), fill=(10, 8, 8, 255))
        d.polygon([(x - 60, 830), (x - 40, 820 - h + 10), (x + 40, 820 - h + 10), (x + 60, 830)], fill=(10, 8, 8, 255))
    q = suave(tl, marca(ctx, 0) + 0.4, marca(ctx, 0) + 1.2) * (1 - suave(tl, marca(ctx, 1), marca(ctx, 1) + 0.5))
    if q > 0:
        d.text((960, 300), "ele vai voltar?", font=serif(80, italico=True), anchor="mm", fill=CLARO + (int(255 * q),))
    return img


# ---------------------------------------------------------------- pista 1

def c_newgrange(cena, tl, dur, ctx):
    """Corte do monte de Newgrange: o corredor, a abertura de cima e a luz que chega à câmara."""
    img = gradiente((30, 30, 60), (200, 130, 90))
    d = Draw(img)
    # Sol nascendo à esquerda
    luz_m = cena.get("luz_na_fala")
    t_luz = marca(ctx, luz_m) if luz_m is not None else 0.0
    sol_y = 760 - 120 * suave(tl, 0, max(t_luz, 0.5))
    colar(img, sprite_brilho(70, (255, 220, 150), 1.0), 140, sol_y, 1.0)
    d = Draw(img)
    d.rectangle((0, 760, HW, HH), fill=(60, 70, 50, 255))
    # monte em corte
    d.pieslice((360, 360, 1760, 1160), 180, 360, fill=(96, 112, 78, 255))
    d.pieslice((420, 420, 1700, 1100), 180, 360, fill=(70, 66, 58, 255))
    # corredor subindo levemente até a câmara
    pts = [(420, 740), (1340, 690), (1340, 720), (420, 770)]
    d.polygon(pts, fill=(24, 22, 22, 255))
    d.ellipse((1300, 600, 1480, 780), fill=(24, 22, 22, 255))
    # abertura de cima (roof-box) e porta
    d.rectangle((420, 690, 470, 718), fill=(24, 22, 22, 255))
    d.rectangle((420, 724, 470, 770), fill=(40, 40, 40, 255))
    if cena.get("fachada", True):
        d.rectangle((360, 650, 430, 780), fill=(236, 236, 230, 255))
    p = suave(tl, t_luz + 0.5, t_luz + 3.0) if luz_m is not None else 0.0
    if p > 0:
        ax, ay = 200, sol_y
        bx, by = 470 + (1390 - 470) * p, 704 - 14 * p
        d.polygon([(ax, ay - 6), (ax, ay + 6), (bx, by + 10), (bx, by - 10)], fill=(255, 220, 140, 150))
        if p > 0.98:
            colar(img, sprite_brilho(70, (255, 220, 150), 1.0), 1390, 690, 0.9)
    ot = suave(tl, t_luz + 3.2, t_luz + 3.8) if luz_m is not None else 0.0
    d = Draw(img)
    if ot > 0:
        d.text((1390, 520), "17 min", font=fonte(62), anchor="mm", fill=OURO + (int(255 * ot),))
    for rot, x, y in cena.get("rotulos", []):
        d.text((x, y), rot, font=fonte(34), anchor="mm", fill=CLARO + (220,))
    legenda_local(d, cena.get("local", ""), 0.4, tl)
    return img


def c_dupla(cena, tl, dur, ctx):
    """Os mortos e a luz que volta, no mesmo lugar e na mesma manhã."""
    img = gradiente((10, 10, 16), (22, 18, 22))
    d = Draw(img)
    o1 = suave(tl, marca(ctx, cena.get("na_fala", 1)), marca(ctx, cena.get("na_fala", 1)) + 0.6)
    o2 = suave(tl, marca(ctx, cena.get("na_fala", 1)) + 0.8, marca(ctx, cena.get("na_fala", 1)) + 1.4)
    if o1 > 0:
        d.rounded_rectangle((470, 330, 730, 680), 120, fill=(120, 116, 110, int(255 * o1)))
        d.rounded_rectangle((470, 560, 730, 680), 0, fill=(120, 116, 110, int(255 * o1)))
        d.line((600, 400, 600, 560), fill=(80, 78, 74, int(255 * o1)), width=12)
        d.line((540, 450, 660, 450), fill=(80, 78, 74, int(255 * o1)), width=12)
        d.text((600, 760), "os mortos", font=fonte(54), anchor="mm", fill=CLARO + (int(255 * o1),))
    if o2 > 0:
        d.text((960, 500), "+", font=fonte(100), anchor="mm", fill=CINZA + (int(255 * o2),))
        colar(img, sprite_brilho(110, (255, 210, 120), 1.0), 1320, 500, o2)
        d = Draw(img)
        d.text((1320, 760), "a luz que volta", font=fonte(54), anchor="mm", fill=OURO + (int(255 * o2),))
    if cena.get("rodape"):
        orr = suave(tl, marca(ctx, cena.get("rodape_na_fala", 2)), marca(ctx, cena.get("rodape_na_fala", 2)) + 0.6)
        d.text((960, 200), cena["rodape"], font=fonte(46), anchor="mm", fill=OURO + (int(255 * orr),))
    return img


# ---------------------------------------------------------------- pista 2

def c_mes(cena, tl, dur, ctx):
    """Dezembro em tira: realça intervalos e dias conforme a narração."""
    img = gradiente((20, 12, 14), (36, 20, 20))
    d = Draw(img)
    o = suave(tl, 0.0, 0.6)
    d.text((960, 160), cena.get("titulo", "dezembro"), font=fonte(60), anchor="mm", fill=CLARO + (int(255 * o),))
    larg = 52
    x0 = 960 - 31 * larg / 2
    marcados = {}
    for f in cena.get("faixas", []):
        of = suave(tl, na(ctx, f), na(ctx, f) + 0.8)
        for dia in range(f["de"], f["ate"] + 1):
            marcados[dia] = (tuple(f.get("cor", OURO)), of)
        if of > 0:
            xa = x0 + (f["de"] - 1) * larg
            xb = x0 + f["ate"] * larg
            d.text(((xa + xb) / 2, 380), f["txt"], font=fonte(46), anchor="mm", fill=tuple(f.get("cor", OURO)) + (int(255 * of),))
    for dia in range(1, 32):
        x = x0 + (dia - 1) * larg
        cor, of = marcados.get(dia, (None, 0))
        fundo = (60, 50, 50) if not cor else tuple(int(60 + (c - 60) * of) for c in cor)
        d.rounded_rectangle((x + 3, 460, x + larg - 3, 560), 8, fill=fundo + (int(255 * o),))
        d.text((x + larg / 2, 510), str(dia), font=fonte(26), anchor="mm", fill=CLARO + (int(255 * o),))
    for f in cena.get("dias", []):
        of = suave(tl, na(ctx, f), na(ctx, f) + 0.6)
        if of > 0:
            x = x0 + (f["dia"] - 0.5) * larg
            d.polygon([(x, 590), (x - 18, 630), (x + 18, 630)], fill=tuple(f.get("cor", OURO)) + (int(255 * of),))
            for k, s in enumerate(f["txt"].split("\n")):
                d.text((x, 680 + 50 * k), s, font=fonte(40), anchor="mm", fill=tuple(f.get("cor", OURO)) + (int(255 * of),))
    return img


def c_almanaque(cena, tl, dur, ctx):
    """O Calendário de 354 aberto: duas entradas no mesmo 25 de dezembro."""
    img = gradiente((16, 12, 10), (30, 22, 16))
    colar(img, sprite_brilho(300, (255, 200, 120), 0.5), 960, 500, 0.3)
    d = Draw(img)
    o = suave(tl, 0.0, 0.8)
    for x0 in (250, 980):
        d.rounded_rectangle((x0, 160, x0 + 690, 860), 14, fill=PAPEL + (int(255 * o),))
        d.rounded_rectangle((x0 + 20, 180, x0 + 670, 840), 8, outline=(170, 140, 96, int(180 * o)), width=3)
    d.line((960, 160, 960, 860), fill=(120, 96, 60, int(255 * o)), width=6)
    for k in range(9):
        y = 260 + k * 60
        a = int(90 * o)
        d.line((300, y, 880, y), fill=(140, 120, 90, a), width=2)
        d.line((1030, y, 1610, y), fill=(140, 120, 90, a), width=2)
    e1 = suave(tl, marca(ctx, cena.get("e1", 1)), marca(ctx, cena.get("e1", 1)) + 0.8)
    e2 = suave(tl, marca(ctx, cena.get("e2", 2)), marca(ctx, cena.get("e2", 2)) + 0.8)
    if e1 > 0:
        d.rectangle((290, 470, 900, 610), fill=(255, 230, 150, int(120 * e1)))
        d.text((595, 515), "VIII KAL IAN · N INVICTI · CM XXX", font=serif(29, negrito=True), anchor="mm", fill=(150, 36, 32, int(255 * e1)))
        d.text((595, 575), "aniversário do Invicto, 30 corridas", font=fonte(32, False), anchor="mm", fill=TINTA + (int(255 * e1),))
    if e2 > 0:
        d.rectangle((1020, 470, 1630, 610), fill=(255, 230, 150, int(120 * e2)))
        d.text((1325, 515), "natus Christus in Betleem Iudeae", font=serif(32, italico=True), anchor="mm", fill=(150, 36, 32, int(255 * e2)))
        d.text((1325, 575), "nasceu Cristo em Belém da Judeia", font=fonte(32, False), anchor="mm", fill=TINTA + (int(255 * e2),))
    o3 = suave(tl, marca(ctx, cena.get("e3", 3)), marca(ctx, cena.get("e3", 3)) + 0.6)
    if o3 > 0:
        d.text((960, 90), "25 de dezembro, ano 354", font=fonte(52), anchor="mm", fill=OURO + (int(255 * o3),))
    legenda_local(d, cena.get("local", ""), 0.4, tl)
    return img


def c_siracusa(cena, tl, dur, ctx):
    """Siracusa à noite: mar, colunas e uma lamparina."""
    img = fundo_noite(31, tl, (6, 10, 26), (30, 40, 70), 160)
    d = Draw(img)
    for k in range(8):
        pts = [(x, 700 + k * 30 + 6 * math.sin(x / 50 + tl * 1.5 + k)) for x in range(0, HW + 10, 20)]
        d.line(pts, fill=(60, 90, 140, 140), width=3)
    d.rectangle((1100, 640, 1800, 690), fill=(200, 190, 170, 255))
    for x in range(1140, 1800, 110):
        d.rectangle((x, 380, x + 50, 640), fill=(220, 210, 190, 255))
    d.polygon([(1080, 380), (1820, 380), (1450, 280)], fill=(200, 190, 170, 255))
    colar(img, sprite_brilho(60, (255, 180, 90), 1.0), 560, 600, 0.9)
    d = Draw(img)
    d.polygon([(520, 620), (600, 620), (580, 600), (540, 600)], fill=(160, 110, 60, 255))
    chama(img, 560, 600, 40, tl, 1.0, 5)
    ot = suave(tl, marca(ctx, cena.get("nome_na_fala", 0)) + 0.4, marca(ctx, cena.get("nome_na_fala", 0)) + 1.2)
    if ot > 0:
        Draw(img).text((560, 300), cena.get("nome", "Lucia"), font=serif(110, italico=True), anchor="mm", fill=OURO + (int(255 * ot),))
        Draw(img).text((560, 400), cena.get("sub", "a que nasce com a luz"), font=fonte(40, False), anchor="mm", fill=CLARO + (int(255 * ot),))
    legenda_local(Draw(img), cena.get("local", ""), marca(ctx, cena.get("local_na_fala", 1)), tl)
    return img


# ---------------------------------------------------------------- pista 3

def c_escorrega(cena, tl, dur, ctx):
    """A noite mais longa escorregando no calendário de César: 21, 20, 19... até 13."""
    img = gradiente((8, 10, 20), (18, 18, 30))
    d = Draw(img)
    o = suave(tl, 0.0, 0.6)
    larg = 120
    dias = list(range(10, 23))
    x0 = 960 - len(dias) * larg / 2
    for i, dia in enumerate(dias):
        x = x0 + i * larg
        cor = (98, 150, 194) if dia == 13 else (60, 60, 76)
        d.rounded_rectangle((x + 6, 470, x + larg - 6, 600), 12, fill=cor + (int(255 * o),))
        d.text((x + larg / 2, 535), str(dia), font=fonte(52), anchor="mm", fill=CLARO + (int(255 * o),))
    d.text((x0 + (13 - 10 + 0.5) * larg, 650), "Luzia", font=fonte(34), anchor="mm", fill=AZUL + (int(255 * o),))
    t0 = marca(ctx, cena.get("anda_na_fala", 3))
    t1 = marca(ctx, cena.get("chega_na_fala", 4)) + 1.0
    p = suave(tl, t0, t1)
    dia_atual = 21 - 8 * p
    ano = int(-46 + (1300 + 46) * p)
    x = x0 + (dia_atual - 10 + 0.5) * larg
    colar(img, sprite_brilho(40, (255, 200, 110), 1.0), x, 420, 1.0)
    d = Draw(img)
    d.text((x, 350), "noite mais longa", font=fonte(36), anchor="mm", fill=OURO + (255,))
    rot = f"{-ano} a.C." if ano < 0 else f"ano {ano}"
    d.text((960, 200), rot, font=fonte(90), anchor="mm", fill=CLARO + (255,))
    oc = suave(tl, marca(ctx, 1), marca(ctx, 1) + 0.6)
    if oc > 0:
        d.text((960, 730), "ano de César: 365 dias e 6 h   ·   ano do Sol: 11 min a menos", font=fonte(40), anchor="mm",
               fill=CINZA + (int(255 * oc),))
    o2 = suave(tl, marca(ctx, 2), marca(ctx, 2) + 0.6)
    if o2 > 0:
        d.text((960, 810), "1 dia a cada 128 anos", font=fonte(52), anchor="mm", fill=OURO + (int(255 * o2),))
    return img


def c_lussi(cena, tl, dur, ctx):
    """Fazenda escandinava na noite de Lussi, com sombras que passam."""
    img = fundo_noite(41, tl, (2, 4, 12), (16, 22, 36), 200)
    d = Draw(img)
    d.rectangle((0, 780, HW, HH), fill=(200, 206, 220, 255))
    d.polygon([(1100, 780), (1100, 560), (1350, 430), (1600, 560), (1600, 780)], fill=(130, 36, 30, 255))
    d.polygon([(1070, 570), (1350, 410), (1630, 570), (1630, 590), (1350, 440), (1070, 590)], fill=(230, 236, 244, 255))
    colar(img, sprite_brilho(50, (255, 180, 90), 0.9), 1250, 640, 0.7)
    d = Draw(img)
    d.rectangle((1210, 610, 1290, 680), fill=(255, 190, 100, 255))
    # sombras atravessando o céu
    ap = suave(tl, marca(ctx, cena.get("sombras_na_fala", 1)), marca(ctx, cena.get("sombras_na_fala", 1)) + 1.0)
    for k in range(6):
        x = (200 + k * 180 + tl * 60) % (HW + 200) - 100
        y = 260 + 40 * math.sin(tl + k)
        d.ellipse((x - 26, y - 70, x + 26, y - 20), fill=(20, 24, 40, int(200 * ap)))
        d.polygon([(x - 40, y + 80), (x - 20, y - 30), (x + 20, y - 30), (x + 60, y + 80)], fill=(20, 24, 40, int(200 * ap)))
    ov = suave(tl, marca(ctx, cena.get("vigia_na_fala", 2)), marca(ctx, cena.get("vigia_na_fala", 2)) + 0.6)
    if ov > 0:
        colar(img, sprite_brilho(30, (255, 200, 120), 1.0), 900, 700, ov)
        d = Draw(img)
        d.ellipse((870, 600, 920, 650), fill=(30, 26, 26, int(255 * ov)))
        d.polygon([(850, 780), (870, 650), (920, 650), (940, 780)], fill=(30, 26, 26, int(255 * ov)))
    legenda_local(d, cena.get("local", ""), 0.4, tl)
    return img


def c_salto(cena, tl, dur, ctx):
    """1753: a Suécia pula 11 dias; a noite mais longa volta ao 21 e a Luzia fica no 13."""
    from imersivo import pagina
    img = gradiente((8, 11, 20), (16, 20, 30))
    d = Draw(img)
    o = suave(tl, 0.0, 0.6)
    pagina(d, 640, 540, 13, "Luzia", AZUL, o)
    pagina(d, 1280, 540, 21, "noite mais longa", VERMELHO, o)
    d.text((960, 140), "Suécia, 1753: o calendário pula 11 dias", font=fonte(52), anchor="mm", fill=CLARO + (int(255 * o),))
    p = suave(tl, marca(ctx, cena.get("pula_na_fala", 1)), marca(ctx, cena.get("pula_na_fala", 1)) + 1.4)
    x = 640 + 640 * p
    y = 260 - 140 * math.sin(math.pi * p)
    colar(img, sprite_brilho(36, (255, 200, 110), 1.0), x, y, 1.0)
    ol = suave(tl, marca(ctx, cena.get("luz_na_fala", 2)), marca(ctx, cena.get("luz_na_fala", 2)) + 0.6)
    if ol > 0:
        Draw(img).text((640, 820), "a luz vem aí", font=fonte(56), anchor="mm", fill=OURO + (int(255 * ol),))
    return img


# ---------------------------------------------------------------- o método

def c_mexico(cena, tl, dur, ctx):
    """O sol guerreiro dos mexicas: disco solar, beija-flor e a Lua que cai."""
    img = fundo_noite(51, tl, (10, 8, 24), (60, 30, 30), 140)
    o = suave(tl, 0.0, 1.0)
    SX = 1180
    colar(img, sprite_brilho(200, (255, 170, 70), 1.0), SX, 560, 0.8 * o)
    d = Draw(img)
    d.ellipse((SX - 160, 400, SX + 160, 720), fill=(240, 170, 60, int(255 * o)), outline=(140, 60, 30, int(255 * o)), width=10)
    for k in range(16):
        a = 2 * math.pi * k / 16 + tl * 0.1
        d.polygon([(SX + 175 * math.cos(a - 0.12), 560 + 175 * math.sin(a - 0.12)),
                   (SX + 240 * math.cos(a), 560 + 240 * math.sin(a)),
                   (SX + 175 * math.cos(a + 0.12), 560 + 175 * math.sin(a + 0.12))], fill=(240, 170, 60, int(255 * o)))
    ob = suave(tl, marca(ctx, cena.get("beija_na_fala", 1)), marca(ctx, cena.get("beija_na_fala", 1)) + 0.8)
    if ob > 0:
        bx, by = 560, 540 + 10 * math.sin(tl * 4)
        a_ = int(255 * ob)
        d.polygon([(bx - 110, by + 10), (bx - 230, by + 70), (bx - 200, by + 20), (bx - 240, by - 10)], fill=(30, 90, 90, a_))
        d.ellipse((bx - 140, by - 45, bx + 80, by + 45), fill=(40, 130, 110, a_))
        d.ellipse((bx + 40, by - 95, bx + 130, by - 5), fill=(40, 130, 110, a_))
        d.ellipse((bx + 92, by - 66, bx + 108, by - 50), fill=(20, 20, 20, a_))
        d.polygon([(bx + 125, by - 58), (bx + 290, by - 40), (bx + 125, by - 40)], fill=(30, 30, 30, a_))
        d.ellipse((bx - 60, by - 10, bx + 40, by + 40), fill=(200, 60, 60, a_))
        asa = 70 * math.sin(tl * 28)
        d.polygon([(bx - 70, by - 20), (bx - 150, by - 200 - asa), (bx + 30, by - 40)], fill=(70, 170, 150, int(220 * ob)))
    ol = suave(tl, marca(ctx, cena.get("lua_na_fala", 2)), marca(ctx, cena.get("lua_na_fala", 2)) + 2.0)
    if ol > 0:
        lx, ly = 1560, 200 + 500 * ol
        d.ellipse((lx - 60, ly - 60, lx + 60, ly + 60), fill=(220, 224, 236, int(255 * (1 - 0.5 * ol))))
    legenda_local(d, cena.get("local", ""), 0.4, tl)
    return img


def c_posadas(cena, tl, dur, ctx):
    """Nove noites, nove portas: uma vela acende a cada noite de 16 a 24 de dezembro."""
    img = fundo_noite(61, tl, (8, 8, 24), (34, 26, 40), 140)
    d = Draw(img)
    d.rectangle((0, 820, HW, HH), fill=(40, 30, 26, 255))
    cores = [(200, 90, 70), (230, 170, 70), (90, 150, 170), (190, 110, 150), (110, 170, 110)]
    t0 = marca(ctx, cena.get("acende_na_fala", 1))
    for k in range(9):
        x = 160 + k * 200
        d.rectangle((x - 90, 520, x + 90, 820), fill=cores[k % 5] + (255,))
        d.rectangle((x - 30, 680, x + 30, 820), fill=(60, 40, 30, 255))
        a = suave(tl, t0 + 0.5 * k, t0 + 0.5 * k + 0.4)
        if a > 0:
            colar(img, sprite_brilho(40, (255, 190, 100), 1.0), x, 600, 0.7 * a)
            chama(img, x, 610, 36, tl, a, k)
            d = Draw(img)
        d.text((x, 485), str(16 + k), font=fonte(34), anchor="mm", fill=CLARO + (220,))
    ot = suave(tl, t0 + 4.6, t0 + 5.2)
    if ot > 0:
        d.text((960, 250), "posada = pouso", font=serif(70, italico=True), anchor="mm", fill=OURO + (int(255 * ot),))
    legenda_local(d, cena.get("local", ""), 0.4, tl)
    return img


def c_yalda(cena, tl, dur, ctx):
    """Mesa da noite de Yalda: romã, melancia, lamparina e o livro de Hafez."""
    img = gradiente((14, 8, 14), (40, 20, 24))
    colar(img, sprite_brilho(300, (255, 170, 90), 0.6), 960, 600, 0.35)
    d = Draw(img)
    d.ellipse((260, 640, 1660, 1040), fill=(120, 40, 40, 255))
    d.ellipse((290, 660, 1630, 1010), fill=(150, 56, 50, 255))
    # melancia
    d.pieslice((420, 600, 760, 940), 180, 360, fill=(40, 120, 60, 255))
    d.pieslice((440, 620, 740, 920), 180, 360, fill=(230, 60, 70, 255))
    for k in range(7):
        d.ellipse((480 + k * 36, 720 + (k % 2) * 30, 490 + k * 36, 734 + (k % 2) * 30), fill=(20, 20, 20, 255))
    # romãs
    for x, y in ((880, 740), (990, 770)):
        d.ellipse((x - 60, y - 60, x + 60, y + 60), fill=(170, 30, 40, 255))
        d.polygon([(x - 14, y - 58), (x, y - 86), (x + 14, y - 58)], fill=(140, 24, 30, 255))
    # livro de Hafez
    d.polygon([(1140, 800), (1300, 760), (1460, 800), (1460, 840), (1300, 800), (1140, 840)], fill=(236, 226, 200, 255))
    d.line((1300, 760, 1300, 800), fill=(120, 90, 60, 255), width=3)
    # lamparina
    colar(img, sprite_brilho(50, (255, 190, 100), 1.0), 1300, 640, 0.9)
    d = Draw(img)
    d.ellipse((1250, 680, 1350, 720), fill=(190, 140, 60, 255))
    chama(img, 1300, 680, 50, tl, 1.0, 2)
    ow = suave(tl, marca(ctx, cena.get("hafez_na_fala", 0)) + 1.5, marca(ctx, cena.get("hafez_na_fala", 0)) + 2.2)
    if ow > 0:
        Draw(img).text((1560, 760), "Hafez", font=serif(48, italico=True), anchor="mm", fill=CLARO + (int(255 * ow),))
    legenda_local(Draw(img), cena.get("local", ""), 0.4, tl)
    return img


# ---------------------------------------------------------------- Brasil e você

def c_luziania(cena, tl, dur, ctx):
    """Cruz no cerrado ao entardecer: Santa Luzia vira Luziânia."""
    img = gradiente((60, 50, 100), (240, 150, 90))
    colar(img, sprite_brilho(90, (255, 210, 140), 1.0), 1500, 640, 1.0)
    d = Draw(img)
    d.rectangle((0, 760, HW, HH), fill=(110, 90, 50, 255))
    for x in range(80, HW, 230):
        d.line((x, 760, x + 10, 640), fill=(60, 50, 30, 255), width=8)
        d.ellipse((x - 50, 590, x + 70, 660), fill=(70, 90, 50, 255))
    d.rectangle((920, 420, 950, 760), fill=(70, 50, 30, 255))
    d.rectangle((860, 480, 1010, 506), fill=(70, 50, 30, 255))
    o1 = suave(tl, marca(ctx, 0) + 0.6, marca(ctx, 0) + 1.2)
    o2 = suave(tl, marca(ctx, cena.get("hoje_na_fala", 1)), marca(ctx, cena.get("hoje_na_fala", 1)) + 0.6)
    d.text((500, 200), "Santa Luzia, 1746", font=fonte(56), anchor="mm", fill=CLARO + (int(255 * o1),))
    if o2 > 0:
        w = d.textlength("Santa Luzia, 1746", font=fonte(56))
        d.line((500 - w / 2, 204, 500 - w / 2 + w * o2, 200), fill=VERMELHO + (255,), width=6)
        d.text((500, 300), "Luziânia, desde 1943", font=fonte(56), anchor="mm", fill=OURO + (int(255 * o2),))
    legenda_local(d, cena.get("local", ""), 0.4, tl, x=1250, y=80)
    return img


def c_orbita(cena, tl, dur, ctx):
    """Órbita (achatada de propósito): perto do Sol no começo de janeiro, a Terra corre mais."""
    img = fundo_noite(71, tl, (2, 4, 12), (8, 10, 22), 220)
    d = Draw(img)
    cx, cy, a, b = 960, 470, 560, 290
    c = 235
    d.ellipse((cx - a, cy - b, cx + a, cy + b), outline=CINZA + (160,), width=3)
    colar(img, sprite_brilho(70, (255, 220, 140), 1.0), cx - c, cy, 1.0)
    # anomalia: anda mais rápido perto do periélio (lado esquerdo, perto do Sol)
    M = 2 * math.pi * (tl / 9.0) + math.pi
    E = M
    e = c / a
    for _ in range(6):
        E = M + e * math.sin(E)
    x, y = cx + a * math.cos(E), cy + b * math.sin(E)
    x = cx - (x - cx)
    colar(img, sprite_brilho(16, (120, 180, 255), 1.0), x, y, 1.0)
    d = Draw(img)
    d.ellipse((x - 14, y - 14, x + 14, y + 14), fill=(80, 140, 220, 255))
    ol = suave(tl, marca(ctx, cena.get("rotulo_na_fala", 1)), marca(ctx, cena.get("rotulo_na_fala", 1)) + 0.6)
    if ol > 0:
        d.text((cx - a + 60, cy + b + 50), "começo de janeiro", font=fonte(40), anchor="mm", fill=OURO + (int(255 * ol),))
        d.text((cx - a + 60, cy + b + 100), "mais perto, mais rápido", font=fonte(36, False), anchor="mm", fill=CLARO + (int(255 * ol),))
        d.text((cx + a - 60, cy + b + 75), "julho: mais longe", font=fonte(36, False), anchor="mm", fill=CINZA + (int(255 * ol),))
    d.text((960, 60), "formato exagerado para dar para ver", font=fonte(28, False), anchor="mm", fill=CINZA + (200,))
    return img


def c_proximo(cena, tl, dur, ctx):
    """Fecho: o gancho do episódio 2 e o pedido de comentário."""
    img = fundo_noite(81, tl, (4, 6, 18), (20, 20, 34), 200)
    d = Draw(img)
    o = suave(tl, 0.0, 0.8)
    d.text((960, 220), cena.get("selo", "FESTAS · episódio 2"), font=fonte(48), anchor="mm", fill=OURO + (int(255 * o),))
    oq = suave(tl, marca(ctx, cena.get("pergunta_na_fala", 1)), marca(ctx, cena.get("pergunta_na_fala", 1)) + 0.7)
    f = serif(64, italico=True)
    y = 400
    for s in quebrar(d, cena.get("pergunta", ""), f, 1500):
        d.text((960, y), s, font=f, anchor="mm", fill=CLARO + (int(255 * oq),))
        y += 84
    d.text((960, y + 40), cena.get("quando", ""), font=fonte(48), anchor="mm", fill=OURO + (int(255 * oq),))
    oc = suave(tl, marca(ctx, cena.get("comenta_na_fala", 2)), marca(ctx, cena.get("comenta_na_fala", 2)) + 0.6)
    if oc > 0:
        d.rounded_rectangle((560, 800, 1360, 880), 20, fill=(255, 255, 255, int(30 * oc)), outline=CLARO + (int(180 * oc),), width=3)
        d.text((960, 840), cena.get("comenta", "conta nos comentários"), font=fonte(40), anchor="mm", fill=CLARO + (int(255 * oc),))
    return img


NOVAS = {
    "palavra": c_palavra, "citacao": c_citacao, "linha": c_linha, "numeros": c_numeros, "debate": c_debate,
    "frase": c_frase, "vela": c_vela, "terra": c_terra, "luz_do_dia": c_luz_do_dia, "cabana": c_cabana,
    "nascente": c_nascente, "fogueira": c_fogueira, "newgrange": c_newgrange, "dupla": c_dupla, "mes": c_mes,
    "almanaque": c_almanaque, "siracusa": c_siracusa, "escorrega": c_escorrega, "lussi": c_lussi,
    "salto": c_salto, "mexico": c_mexico, "posadas": c_posadas, "yalda": c_yalda, "luziania": c_luziania,
    "orbita": c_orbita, "proximo": c_proximo,
}

from descida import DESCIDA   # noqa: E402  (cenas genéricas do formato descida, 21/12/2026)
NOVAS.update(DESCIDA)
