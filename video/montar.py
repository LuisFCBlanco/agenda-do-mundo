"""Monta um episódio da Agenda do Mundo em vídeo vertical (1080x1920), sem rosto.

O roteiro vem de video/episodios/<id>.json. O céu é desenhado com as posições
reais calculadas pelo ephem para o local e a hora do episódio; a voz é sintética
(Piper, modelo aberto, roda no próprio computador ou no GitHub Actions); grilos e
sintetizador são gerados aqui mesmo, sem arquivo de som de terceiros.

Uso:
    python video/montar.py video/episodios/ceu-01.json --modelo vozes/pt_BR-faber-medium.onnx
Sem --modelo, monta com silêncio no lugar da voz (só para conferir imagem e tempos).
"""

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import wave
from datetime import datetime, timedelta

import ephem
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS, SR = 1080, 1920, 30, 44100

# Cores do site (docs/index.html)
FUNDO = (15, 21, 18)
OURO = (239, 193, 90)
VERDE = (98, 194, 163)
CLARO = (242, 245, 241)

# Janela do céu: azimute da borda esquerda e largura em graus; altura máxima mostrada
AZ_ESQ, AZ_LARG = 290.0, 180.0
HORIZONTE_Y = 1500
ALT_MAX = 72.0
ESCALA_ALT = (HORIZONTE_Y - 300) / ALT_MAX

PLANETAS = {
    "Vênus": (ephem.Venus, (255, 247, 225), 1.0),
    "Júpiter": (ephem.Jupiter, (255, 236, 200), 0.75),
    "Marte": (ephem.Mars, (255, 150, 95), 0.55),
    "Saturno": (ephem.Saturn, (240, 220, 170), 0.45),
}


# ---------------------------------------------------------------- fontes

def fonte(tam, negrito=True):
    nomes = (["Inter-Bold.otf", "DejaVuSans-Bold.ttf"] if negrito
             else ["Inter-Medium.otf", "DejaVuSans.ttf"])
    pastas = ["/usr/share/fonts/opentype/inter", "/usr/share/fonts/truetype/dejavu",
              "/usr/share/fonts/truetype"]
    for n in nomes:
        for p in pastas:
            caminho = os.path.join(p, n)
            if os.path.exists(caminho):
                return ImageFont.truetype(caminho, tam)
    return ImageFont.load_default(tam)


# ---------------------------------------------------------------- céu real

def observador(ep, quando):
    o = ephem.Observer()
    o.lat, o.lon = str(ep["local"]["lat"]), str(ep["local"]["lon"])
    o.elevation = ep["local"].get("altitude_m", 0)
    local = datetime.strptime(quando, "%Y-%m-%d %H:%M")
    o.date = local - timedelta(hours=ep["fuso"])  # hora local -> UTC
    o.pressure = 0
    return o


def tela(alt_graus, az_graus):
    dx = (az_graus - AZ_ESQ) % 360
    x = dx / AZ_LARG * W
    y = HORIZONTE_Y - alt_graus * ESCALA_ALT
    return x, y


def posicoes(ep, quando):
    o = observador(ep, quando)
    out = {}
    for nome, (cls, _, _) in PLANETAS.items():
        b = cls(); b.compute(o)
        out[nome] = (math.degrees(b.alt), math.degrees(b.az), b.mag)
    lua = ephem.Moon(); lua.compute(o)
    sol = ephem.Sun(); sol.compute(o)
    out["Lua"] = (math.degrees(lua.alt), math.degrees(lua.az), lua.phase / 100.0)
    out["Sol"] = (math.degrees(sol.alt), math.degrees(sol.az), 0)
    return out


def estrelas_reais(ep, quando):
    from ephem import stars
    o = observador(ep, quando)
    pontos = []
    for nome in stars.stars:
        s = ephem.star(nome); s.compute(o)
        alt = math.degrees(s.alt)
        if alt > 2:
            x, y = tela(alt, math.degrees(s.az))
            if -20 < x < W + 20 and y > 120:
                pontos.append((x, y, s.mag))
    return pontos


# ---------------------------------------------------------------- desenho

def fundo_ceu(brilho_aurora):
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    topo = np.array([4, 6, 14], float)
    baixo = np.array([16, 26, 48], float)
    img = topo + (baixo - topo) * (y[..., None] ** 1.6)
    img = np.broadcast_to(img, (H, W, 3)).copy()
    # brilho do amanhecer: o Sol está abaixo do horizonte, a leste-sudeste (à direita)
    dx, dy = x - 1.05, (y - HORIZONTE_Y / H) * 1.9
    d = np.sqrt(dx ** 2 + dy ** 2)
    aura = np.exp(-(d / 0.55) ** 2)[..., None]
    img += aura * np.array([70, 62, 52]) * brilho_aurora
    img += np.exp(-(d / 0.25) ** 2)[..., None] * np.array([60, 40, 10]) * brilho_aurora
    return np.clip(img, 0, 255)


def silhueta():
    rng = np.random.default_rng(7)
    xs = np.arange(W)
    perfil = np.zeros(W)
    for k, amp in [(2, 26), (5, 14), (11, 7), (29, 3)]:
        fase = rng.uniform(0, 2 * math.pi)
        perfil += amp * np.sin(xs / W * k * math.pi + fase)
    topo = (HORIZONTE_Y - 10 + perfil).astype(int)
    camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    pts = [(int(i), int(topo[i])) for i in xs] + [(W, H), (0, H)]
    d.polygon(pts, fill=FUNDO + (255,))
    return camada


def sprite_brilho(raio_nucleo, cor, intensidade):
    tam = int(raio_nucleo * 14) | 1
    c = tam // 2
    yy, xx = np.mgrid[0:tam, 0:tam]
    r = np.sqrt((xx - c) ** 2 + (yy - c) ** 2)
    a = np.exp(-(r / raio_nucleo) ** 2) + 0.35 * intensidade * np.exp(-(r / (raio_nucleo * 4.5)) ** 2)
    a = np.clip(a, 0, 1) * np.clip(1 - r / c, 0, 1) ** 2  # some antes da borda do quadrado
    rgba = np.zeros((tam, tam, 4), np.uint8)
    rgba[..., :3] = cor
    rgba[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def sprite_lua(raio, fracao, angulo_sol):
    """Disco da Lua com a parte iluminada virada para o Sol (fração 0 a 1)."""
    tam = raio * 6
    c = tam / 2
    yy, xx = np.mgrid[0:tam, 0:tam].astype(float)
    x, y = xx - c, yy - c
    # gira para o eixo +x apontar para o Sol
    ca, sa = math.cos(-angulo_sol), math.sin(-angulo_sol)
    xr = x * ca - y * sa
    yr = x * sa + y * ca
    r = np.sqrt(x ** 2 + y ** 2)
    dentro = r <= raio
    meia_corda = np.sqrt(np.clip(raio ** 2 - yr ** 2, 0, None))
    acesa = dentro & (xr > (1 - 2 * fracao) * meia_corda)
    rng = np.random.default_rng(3)
    textura = 1 - 0.12 * (rng.random((tam, tam)) > 0.985)
    mares = np.exp(-(((xr + raio * 0.2) / (raio * 0.35)) ** 2 + ((yr + raio * 0.25) / (raio * 0.3)) ** 2))
    tom = 0.92 - 0.12 * mares
    rgba = np.zeros((tam, tam, 4), float)
    rgba[..., 0] = 250 * tom * textura
    rgba[..., 1] = 246 * tom * textura
    rgba[..., 2] = 232 * tom * textura
    alfa = np.where(acesa, 1.0, np.where(dentro, 0.10, 0.0))
    halo = 0.28 * np.exp(-((r - raio).clip(0) / (raio * 0.9)) ** 2) * (~dentro)
    rgba[..., 3] = np.clip(alfa + halo, 0, 1) * 255
    rgba[~dentro, :3] = (235, 240, 255)
    return Image.fromarray(rgba.clip(0, 255).astype(np.uint8), "RGBA")


def colar(base, sprite, x, y, opacidade=1.0):
    if opacidade <= 0:
        return
    s = sprite
    if opacidade < 1:
        s = sprite.copy()
        a = np.asarray(s.getchannel("A"), float) * opacidade
        s.putalpha(Image.fromarray(a.astype(np.uint8)))
    base.alpha_composite(s, (int(x - s.width / 2), int(y - s.height / 2)))


def caixa_texto(draw, texto, f, cx, cy, cor=CLARO, fundo=(0, 0, 0, 150), opac=1.0, larg_max=900):
    if opac <= 0.01:
        return  # desenhar transparente apagaria o que já está na camada
    palavras, linhas, atual = texto.split(), [], ""
    for p in palavras:
        teste = (atual + " " + p).strip()
        if draw.textlength(teste, font=f) <= larg_max:
            atual = teste
        else:
            linhas.append(atual); atual = p
    linhas.append(atual)
    alt_l = f.size * 1.25
    total = alt_l * len(linhas)
    larg = max(draw.textlength(l, font=f) for l in linhas)
    if fundo:
        pad = 26
        draw.rounded_rectangle((cx - larg / 2 - pad, cy - total / 2 - pad * 0.6,
                                cx + larg / 2 + pad, cy + total / 2 + pad * 0.6), 28,
                               fill=fundo[:3] + (int(fundo[3] * opac),))
    for i, l in enumerate(linhas):
        draw.text((cx, cy - total / 2 + alt_l * (i + 0.5)), l, font=f, anchor="mm",
                  fill=cor + (int(255 * opac),))


def etiqueta(draw, nome, x, y, opac, lado=1, f=None, cor=OURO):
    if opac <= 0:
        return
    f = f or fonte(40)
    lx = x + lado * 70
    ly = y - 60
    draw.line((x + lado * 22, y - 18, lx, ly + 10), fill=cor + (int(200 * opac),), width=3)
    larg = draw.textlength(nome, font=f)
    x0 = lx if lado > 0 else lx - larg - 32
    x0 = max(12, min(W - larg - 44, x0))
    draw.rounded_rectangle((x0, ly - 28, x0 + larg + 32, ly + 28), 20,
                           fill=(10, 14, 22, int(190 * opac)), outline=cor + (int(230 * opac),), width=2)
    draw.text((x0 + 16 + larg / 2, ly), nome, font=f, anchor="mm", fill=CLARO + (int(255 * opac),))


def suave(t, a, b):
    if t <= a:
        return 0.0
    if t >= b:
        return 1.0
    u = (t - a) / (b - a)
    return u * u * (3 - 2 * u)


# ---------------------------------------------------------------- voz

def sintetizar(texto, modelo, escala):
    if not modelo:
        dur = len(texto.split()) / 2.6 + 0.2
        return np.zeros(int(dur * SR), np.float32)
    with tempfile.TemporaryDirectory() as tmp:
        bruto = os.path.join(tmp, "v.wav")
        subprocess.run([sys.executable, "-m", "piper", "-m", modelo, "-f", bruto,
                        "--length-scale", str(escala), "--sentence-silence", "0"],
                       input=texto.encode("utf-8"), check=True, capture_output=True)
        pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", bruto, "-ac", "1", "-ar", str(SR),
                              "-f", "f32le", "-"], check=True, capture_output=True).stdout
    a = np.frombuffer(pcm, np.float32).copy()
    # corta silêncio das pontas
    limiar = 0.01 * np.abs(a).max()
    idx = np.where(np.abs(a) > limiar)[0]
    if len(idx):
        a = a[max(0, idx[0] - 800): idx[-1] + 2400]
    return a


# ---------------------------------------------------------------- sons

def grilos(dur, rng):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for _ in range(4):
        f = rng.uniform(4300, 5200)
        periodo = rng.uniform(0.45, 0.8)
        inicio = rng.uniform(0, periodo)
        amp = rng.uniform(0.25, 1.0)
        env = np.zeros(n)
        k = inicio
        while k < dur:
            for p in range(3):
                c = int((k + p * 0.032) * SR)
                L = int(0.018 * SR)
                if c + L < n:
                    env[c:c + L] += np.hanning(L) * amp
            k += periodo * rng.uniform(0.92, 1.08)
        out += env * np.sin(2 * math.pi * f * t + 0.3 * np.sin(2 * math.pi * 7 * t))
    vento = np.convolve(rng.standard_normal(n), np.ones(400) / 400, "same") * 0.6
    return out * 0.05 + vento * 0.02


def sintetizador(dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    som = np.zeros(n)
    for f, a in [(110, 1.0), (110.4, 0.7), (164.81, 0.6), (220, 0.35), (329.63, 0.18)]:
        som += a * np.sin(2 * math.pi * f * t)
    som *= 0.85 + 0.15 * np.sin(2 * math.pi * 0.2 * t)
    ataque = np.clip(t / 2.5, 0, 1)
    return som * ataque * 0.045


def envelope(n, pontos):
    """pontos = [(segundo, ganho), ...] interpolado linear."""
    xs = [p[0] for p in pontos]
    ys = [p[1] for p in pontos]
    return np.interp(np.arange(n) / SR, xs, ys)


# ---------------------------------------------------------------- linha do tempo

def linha_do_tempo(ep, modelo, escala):
    cenas, t = [], 0.0
    for i, cena in enumerate(ep["cenas"]):
        inicio = t
        cursor = t + (0.35 if i == 0 else 0.45)
        falas = []
        for fala in cena["falas"]:
            cursor += fala.get("pausa_antes_s", 0)
            audio = sintetizar(fala.get("voz", fala["texto"]), modelo, escala)
            d = len(audio) / SR
            falas.append({"texto": fala["texto"], "ini": cursor, "fim": cursor + d, "audio": audio})
            cursor += d + 0.3
        fim = max(inicio + cena["min_s"], cursor + 0.35)
        cenas.append({**cena, "ini": inicio, "fim": fim, "falas_t": falas})
        t = fim
    return cenas, t + 1.2


def trilha(cenas, total, seed=11):
    rng = np.random.default_rng(seed)
    n = int(total * SR) + SR
    voz = np.zeros(n)
    for c in cenas:
        for f in c["falas_t"]:
            i = int(f["ini"] * SR)
            voz[i:i + len(f["audio"])] += f["audio"]
    pico = np.abs(voz).max()
    if pico > 0:
        voz *= 0.8 / pico

    c1, c2, c3, c4 = cenas[0], cenas[1], cenas[2], cenas[3]
    cama = grilos(total + 1, rng)[:n] * envelope(n, [(0, 0.0), (0.4, 1.0), (c2["ini"], 1.0),
                                                     (c2["fim"], 0.25), (c3["fim"], 0.15),
                                                     (c4["ini"] + 2, 0.0), (total + 1, 0.0)])
    ultima = c4["falas_t"][-1]
    sint = np.zeros(n)
    s = sintetizador(total - c3["ini"] + 1)
    i = int(c3["ini"] * SR)
    sint[i:i + len(s)] = s[: n - i]
    sint *= envelope(n, [(0, 1), (ultima["ini"] - 1.0, 1.0), (ultima["ini"] - 0.55, 0.0), (total + 1, 0.0)])
    musica = cama + sint
    # abaixa a música quando a voz fala
    fala_on = (np.convolve(np.abs(voz) > 0.01, np.ones(SR // 5) / (SR // 5), "same") > 0).astype(float)
    duck = 1 - 0.45 * np.convolve(fala_on, np.ones(SR // 10) / (SR // 10), "same")
    mix = voz + musica * duck
    mix *= 0.89 / max(np.abs(mix).max(), 1e-6)
    return mix[: int(total * SR)].astype(np.float32), voz[: int(total * SR)].astype(np.float32)


# ---------------------------------------------------------------- quadros

def quadros(ep, cenas, total):
    pos = posicoes(ep, ep["ceu_hora"])
    visitas = [(v, posicoes(ep, v["quando"])) for v in ep["visitas"]]
    antes = posicoes(ep, (datetime.strptime(ep["visitas"][0]["quando"], "%Y-%m-%d %H:%M")
                          - timedelta(days=2)).strftime("%Y-%m-%d %H:%M"))
    estrelas = estrelas_reais(ep, ep["ceu_hora"])
    rng = np.random.default_rng(5)
    fracas = [(rng.uniform(0, W), rng.uniform(120, HORIZONTE_Y), rng.uniform(0.15, 0.45)) for _ in range(260)]
    morro = silhueta()
    ceu_aurora = [Image.fromarray(fundo_ceu(b).astype(np.uint8)).convert("RGBA") for b in (1.0, 0.0)]

    sprites = {n: sprite_brilho(8 + 8 * k, cor, k) for n, (_, cor, k) in PLANETAS.items()}
    sol = pos["Sol"]
    planeta_xy = {n: tela(pos[n][0], pos[n][1]) for n in ("Vênus", "Júpiter", "Marte")}
    lua_alvos = []
    for v, p in visitas:
        x, y = tela(p["Lua"][0], p["Lua"][1])
        sx, sy = tela(sol[0], sol[1])
        ang = math.atan2(sy - y, sx - x)
        lua_alvos.append((x, y, p["Lua"][2], ang, v))
    lx0, ly0 = tela(antes["Lua"][0], antes["Lua"][1])
    lx0 = min(lx0, -60)

    f_leg = fonte(56)
    f_peq = fonte(34, False)
    f_serie = fonte(36)
    f_grande = fonte(260)
    f_eti = fonte(48)
    c1, c2, c3, c4 = cenas
    lado = {"Vênus": -1, "Júpiter": 1, "Marte": 1}

    n = int(total * FPS)
    for q in range(n):
        t = q / FPS
        escuro = suave(t, c4["ini"] + 0.5, c4["ini"] + 3.5)
        img = Image.blend(ceu_aurora[0], ceu_aurora[1], escuro * 0.8)
        camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(camada)
        entrada = suave(t, 0, 1.2)
        for (x, y, k) in fracas:
            a = k * (0.75 + 0.25 * math.sin(t * 3 + x)) * entrada
            d.point((x, y), fill=(230, 235, 255, int(255 * a)))
        for (x, y, m) in estrelas:
            r = max(1.2, 3.6 - m)
            a = min(1, 0.95 - 0.12 * m) * (0.8 + 0.2 * math.sin(t * 5 + y)) * entrada
            d.ellipse((x - r, y - r, x + r, y + r), fill=(235, 240, 255, int(255 * max(a, 0.2))))
        img.alpha_composite(camada)

        # os três planetas acendem um a um na abertura
        for i, nome in enumerate(("Vênus", "Júpiter", "Marte")):
            x, y = planeta_xy[nome]
            o = suave(t, 0.2 + i * 0.45, 1.0 + i * 0.45)
            colar(img, sprites[nome], x, y, o)

        # lua
        if t >= c3["ini"]:
            f1, f2 = c3["falas_t"][0], c3["falas_t"][-1]
            (jx, jy, jk, ja, jv), (mx, my, mk, ma, mv) = lua_alvos
            if t < f1["fim"]:
                u = suave(t, c3["ini"] + 0.2, f1["ini"] + (f1["fim"] - f1["ini"]) * 0.75)
                x, y = lx0 + (jx - lx0) * u, ly0 + (jy - ly0) * u
                k, a = jk, ja
            else:
                u = suave(t, f2["ini"], f2["ini"] + (f2["fim"] - f2["ini"]) * 0.8)
                x, y = jx + (mx - jx) * u, jy + (my - jy) * u
                k, a = jk + (mk - jk) * u, ja + (ma - ja) * u
            sai = suave(t, c4["ini"] + 0.2, c4["ini"] + 2.6)
            x += sai * 420
            y -= sai * 40
            colar(img, sprite_lua(40, k, a), x, y, 1 - sai)

        camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(camada)
        # etiquetas dos planetas
        if t >= c2["ini"]:
            ate = 1 - suave(t, c3["fim"] - 0.3, c3["fim"] + 0.5)
            for i, nome in enumerate(("Vênus", "Júpiter", "Marte")):
                f = c2["falas_t"][0]
                o = suave(t, f["ini"] + 0.5 + i * 0.55, f["ini"] + 0.9 + i * 0.55) * ate
                x, y = planeta_xy[nome]
                etiqueta(d, nome, x, y, o, lado[nome], f_eti)
        # etiquetas das visitas
        if c3["ini"] <= t < c4["ini"] + 0.6:
            f1, f2 = c3["falas_t"][0], c3["falas_t"][-1]
            o1 = suave(t, f1["ini"] + (f1["fim"] - f1["ini"]) * 0.7, f1["fim"]) * (1 - suave(t, f2["ini"], f2["ini"] + 0.4))
            o2 = suave(t, f2["ini"] + (f2["fim"] - f2["ini"]) * 0.8, f2["fim"] + 0.2) * (1 - suave(t, c4["ini"], c4["ini"] + 0.6))
            for (ax, ay, _, _, v), o in zip(lua_alvos, (o1, o2)):
                caixa_texto(d, v["etiqueta"], f_eti, max(170, min(W - 170, ax)), ay + 105, OURO,
                            (10, 14, 22, 210), o)
        # 6/2
        if t >= c4["ini"]:
            f = c4["falas_t"][0]
            o = suave(t, f["ini"] + 0.6, f["ini"] + 1.4)
            d.text((W / 2, 800), c4.get("texto_grande", ""), font=f_grande, anchor="mm",
                   fill=OURO + (int(255 * o),))
            fim = suave(t, c4["falas_t"][-1]["ini"], c4["falas_t"][-1]["ini"] + 0.6)
            d.text((W / 2, 1010), "Agenda do Mundo", font=fonte(50), anchor="mm", fill=CLARO + (int(255 * fim),))
            d.text((W / 2, 1075), "@Agenda.Mundo", font=f_peq, anchor="mm", fill=VERDE + (int(255 * fim),))
        # topo: série e capítulo
        d.text((W / 2, 250), ep["serie"].split(":")[-1].strip().strip('"').upper(), font=f_serie,
               anchor="mm", fill=OURO + (int(230 * entrada),))
        d.text((W / 2, 300), "capítulo 1: " + ep["titulo"].lower(), font=f_peq, anchor="mm",
               fill=CLARO + (int(200 * entrada),))
        # rodapé honesto: de onde é o céu
        if c2["ini"] - 0.5 < t < c4["ini"] + 0.5:
            o = suave(t, c2["ini"] - 0.5, c2["ini"] + 0.3) * (1 - suave(t, c4["ini"], c4["ini"] + 0.5))
            hh, mm = ep["ceu_hora"][-5:].split(":")
            hora = f"{int(hh)}h{mm}"
            d.text((W / 2, HORIZONTE_Y + 55), f"céu de {ep['local']['nome']}, {hora}, olhando para o norte",
                   font=fonte(30, False), anchor="mm", fill=(151, 166, 157, int(255 * o)))
        img.alpha_composite(morro)
        # pontos cardeais no chão
        for az, rot in ((315, "NO"), (0, "N"), (45, "NE"), (90, "L")):
            x, _ = tela(0, az)
            d.text((x, HORIZONTE_Y + 110), rot, font=fonte(32), anchor="mm",
                   fill=(151, 166, 157, int(180 * entrada * (1 - escuro))))
        # legenda da fala
        for c in cenas:
            for f in c["falas_t"]:
                if f["ini"] - 0.1 <= t <= f["fim"] + 0.25:
                    o = suave(t, f["ini"] - 0.1, f["ini"] + 0.12) * (1 - suave(t, f["fim"] + 0.05, f["fim"] + 0.25))
                    caixa_texto(d, f["texto"], f_leg, W / 2, 1290, CLARO, (0, 0, 0, 160), o)
        img.alpha_composite(camada)
        yield img.convert("RGB").tobytes()


def srt(cenas):
    def ts(s):
        ms = int(round(s * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    linhas, i = [], 1
    for c in cenas:
        for f in c["falas_t"]:
            linhas += [str(i), f"{ts(f['ini'])} --> {ts(f['fim'] + 0.2)}", f["texto"], ""]
            i += 1
    return "\n".join(linhas)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episodio")
    ap.add_argument("--modelo", default=os.environ.get("VOZ_MODELO"))
    ap.add_argument("--escala", type=float, default=1.05, help="ritmo da voz (maior = mais devagar)")
    ap.add_argument("--saida", default="video/saida")
    ap.add_argument("--nome")
    args = ap.parse_args()

    ep = json.load(open(args.episodio, encoding="utf-8"))
    cenas, total = linha_do_tempo(ep, args.modelo, args.escala)
    mix, voz = trilha(cenas, total)
    os.makedirs(args.saida, exist_ok=True)
    nome = args.nome or ep["id"]
    base = os.path.join(args.saida, nome)

    for caminho, dados in ((base + ".wav", mix), (base + "_voz.wav", voz)):
        with wave.open(caminho, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((np.clip(dados, -1, 1) * 32767).astype(np.int16).tobytes())
    open(base + ".srt", "w", encoding="utf-8").write(srt(cenas))

    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", base + ".wav", "-c:v", "libx264", "-preset", "medium",
           "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest",
           "-movflags", "+faststart", base + ".mp4"]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for quadro in quadros(ep, cenas, total):
        p.stdin.write(quadro)
    p.stdin.close()
    if p.wait() != 0:
        sys.exit("ffmpeg falhou")
    os.remove(base + ".wav")
    print(f"{base}.mp4  ({total:.1f} s)")


if __name__ == "__main__":
    main()
