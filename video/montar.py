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

_KOKORO = None


def kokoro(texto, voz):
    """Voz Kokoro (modelo aberto, Apache 2.0), vozes pf_dora, pm_alex e pm_santa em português do Brasil."""
    global _KOKORO
    if _KOKORO is None:
        from kokoro import KPipeline
        _KOKORO = KPipeline(lang_code="p")
    vel = float(os.environ.get("KOKORO_VEL", "1.1"))
    partes = []
    for r in _KOKORO(texto, voice=voz, speed=vel):
        audio = getattr(r, "audio", None)
        if audio is None:
            audio = r[2]
        if audio is not None:
            partes.append(np.asarray(audio.cpu().numpy() if hasattr(audio, "cpu") else audio, np.float32))
    a24 = np.concatenate(partes) if partes else np.zeros(2400, np.float32)
    x = np.arange(int(len(a24) * SR / 24000)) * 24000 / SR
    return np.interp(x, np.arange(len(a24)), a24).astype(np.float32)


def sintetizar(texto, modelo, escala):
    if not modelo:
        dur = len(texto.split()) / (2.6 / escala) + 0.2
        return np.zeros(int(dur * SR), np.float32)
    if modelo.startswith("kokoro:"):
        a = kokoro(texto, modelo.split(":", 1)[1])
        limiar = 0.01 * max(np.abs(a).max(), 1e-6)
        idx = np.where(np.abs(a) > limiar)[0]
        return a[max(0, idx[0] - 800): idx[-1] + 2400] if len(idx) else a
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
        cursor = t + (0.3 if i == 0 else 0.15)
        falas = []
        for fala in cena["falas"]:
            cursor += fala.get("pausa_antes_s", 0)
            audio = sintetizar(fala.get("voz", fala["texto"]), modelo, escala)
            d = len(audio) / SR
            falas.append({"texto": fala["texto"], "ini": cursor, "fim": cursor + d, "audio": audio})
            cursor += d + 0.18
        fim = max(inicio + cena.get("min_s", 0), cursor + 0.1 + cena.get("cauda_s", 0))
        cenas.append({**cena, "ini": inicio, "fim": fim, "falas_t": falas})
        t = fim
    return cenas, t + 1.2


GANHO_GRILO = {"grilos": 1.0, "grilos_baixando": 0.35, "sintetizador": 0.1, "silencio_no_fim": 0.0}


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

    pontos = [(0, 0.0), (0.4, GANHO_GRILO.get(cenas[0]["som"], 0))]
    for c in cenas[1:]:
        g = GANHO_GRILO.get(c["som"], 0)
        pontos += [(c["ini"], pontos[-1][1]), (c["ini"] + 1.5, g)]
    pontos.append((total + 1, pontos[-1][1]))
    cama = grilos(total + 1, rng)[:n] * envelope(n, pontos)

    ultima = cenas[-1]["falas_t"][-1]
    sint = np.zeros(n)
    comeco = next((c["ini"] for c in cenas if c["som"] == "sintetizador"), None)
    if comeco is not None:
        s = sintetizador(total - comeco + 1)
        i = int(comeco * SR)
        sint[i:i + len(s)] = s[: n - i]
        sint *= envelope(n, [(0, 1), (ultima["ini"] - 1.0, 1.0), (ultima["ini"] - 0.45, 0.0), (total + 1, 0.0)])
    musica = cama + sint
    fala_on = (np.convolve(np.abs(voz) > 0.01, np.ones(SR // 5) / (SR // 5), "same") > 0).astype(float)
    duck = 1 - 0.45 * np.convolve(fala_on, np.ones(SR // 10) / (SR // 10), "same")
    mix = voz + musica * duck
    mix *= 0.89 / max(np.abs(mix).max(), 1e-6)
    return mix[: int(total * SR)].astype(np.float32), voz[: int(total * SR)].astype(np.float32)


# ---------------------------------------------------------------- quadros

def painel(draw, linhas, cx, cy, opac, f_tit, f_lin):
    if opac <= 0.01:
        return
    larg = max([draw.textlength(linhas[0], font=f_tit)] + [draw.textlength(l, font=f_lin) for l in linhas[1:]])
    alt = f_tit.size * 1.3 + f_lin.size * 1.35 * (len(linhas) - 1)
    pad = 30
    draw.rounded_rectangle((cx - larg / 2 - pad, cy - pad, cx + larg / 2 + pad, cy + alt + pad), 30,
                           fill=(10, 14, 22, int(215 * opac)), outline=OURO + (int(160 * opac),), width=2)
    draw.text((cx, cy + f_tit.size * 0.65), linhas[0], font=f_tit, anchor="mm", fill=OURO + (int(255 * opac),))
    y = cy + f_tit.size * 1.3
    for l in linhas[1:]:
        draw.text((cx, y + f_lin.size * 0.65), l, font=f_lin, anchor="mm", fill=CLARO + (int(255 * opac),))
        y += f_lin.size * 1.35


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
        lua_alvos.append((x, y, p["Lua"][2], math.atan2(sy - y, sx - x), v))
    lx0, ly0 = tela(antes["Lua"][0], antes["Lua"][1])
    lx0 = min(lx0, -60)
    R_LUA = 40
    sp_lua = {}

    def lua(k, a):
        chave = (round(k, 2), round(a, 2))
        if chave not in sp_lua:
            sp_lua[chave] = sprite_lua(R_LUA, k, a)
        return sp_lua[chave]

    f_leg, f_peq, f_serie = fonte(54), fonte(34, False), fonte(36)
    f_grande, f_eti = fonte(260), fonte(46)
    f_tit, f_lin = fonte(56), fonte(44, False)
    lado = {"Vênus": -1, "Júpiter": -1, "Marte": 1}
    tipo = [c["visual"] for c in cenas]

    def cena(nome, alvo=None):
        for c in cenas:
            if c["visual"] == nome and (alvo is None or c.get("alvo") == alvo):
                return c
        return None

    c_vis, c_passo, c_fim = cena("visita"), cena("passo_lua"), cena("despedida")
    focados_ini = {c["alvo"]: c["ini"] for c in cenas if c["visual"] == "foco"}

    n = int(total * FPS)
    for q in range(n):
        t = q / FPS
        atual = next((c for c in cenas if c["ini"] <= t < c["fim"]), cenas[-1])
        escuro = suave(t, c_fim["ini"] + 0.5, c_fim["ini"] + 3.5)
        img = Image.blend(ceu_aurora[0], ceu_aurora[1], escuro * 0.8)
        camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(camada)
        entrada = suave(t, 0, 1.0)
        em_cint = atual["visual"] == "cintilacao"
        for (x, y, k) in fracas:
            a = k * (0.75 + 0.25 * math.sin(t * 3 + x)) * entrada
            d.point((x, y), fill=(230, 235, 255, int(255 * a)))
        for (x, y, m) in estrelas:
            r = max(1.2, 3.6 - m)
            pisca = (0.45 + 0.55 * abs(math.sin(t * 11 + y * 3))) if em_cint else (0.8 + 0.2 * math.sin(t * 5 + y))
            a = min(1, 0.95 - 0.12 * m) * pisca * entrada
            d.ellipse((x - r, y - r, x + r, y + r), fill=(235, 240, 255, int(255 * max(a, 0.15))))
        img.alpha_composite(camada)

        for i, nome in enumerate(("Vênus", "Júpiter", "Marte")):
            x, y = planeta_xy[nome]
            colar(img, sprites[nome], x, y, suave(t, 0.2 + i * 0.35, 0.8 + i * 0.35))

        # lua
        if c_vis and t >= c_vis["ini"]:
            f1, f2 = c_vis["falas_t"][0], c_vis["falas_t"][-1]
            (jx, jy, jk, ja, _), (mx, my, mk, ma, _) = lua_alvos
            if t < f1["fim"]:
                u = suave(t, c_vis["ini"] + 0.1, f1["ini"] + (f1["fim"] - f1["ini"]) * 0.8)
                x, y, k, a = lx0 + (jx - lx0) * u, ly0 + (jy - ly0) * u, jk, ja
            else:
                u = suave(t, f2["ini"], f2["ini"] + (f2["fim"] - f2["ini"]) * 0.8)
                x, y = jx + (mx - jx) * u, jy + (my - jy) * u
                k, a = jk + (mk - jk) * u, ja + (ma - ja) * u
            # o passo da Lua: fantasmas do caminho, cada um um diâmetro atrás
            if c_passo and c_passo["ini"] <= t < c_fim["ini"] + 0.6:
                dx, dy = jx - mx, jy - my
                dn = math.hypot(dx, dy)
                ux, uy = dx / dn, dy / dn
                some = 1 - suave(t, c_fim["ini"], c_fim["ini"] + 0.6)
                for g in range(1, 5):
                    og = suave(t, c_passo["ini"] + 0.35 * g, c_passo["ini"] + 0.35 * g + 0.3) * some
                    gx, gy = mx + ux * 2 * R_LUA * g, my + uy * 2 * R_LUA * g
                    colar(img, lua(mk, ma), gx, gy, 0.28 * og)
                    camada2 = ImageDraw.Draw(img)
                    camada2.text((gx - ux * R_LUA, gy - uy * R_LUA + 70), "1 h", font=fonte(30),
                                 anchor="mm", fill=OURO + (int(220 * og),))
            sai = suave(t, c_fim["ini"] + 0.2, c_fim["ini"] + 2.6)
            colar(img, lua(k, a), x + sai * 420, y - sai * 40, 1 - sai)

        camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(camada)
        apaga = 1 - suave(t, c_fim["ini"], c_fim["ini"] + 0.5)
        for nome, ini in focados_ini.items():
            x, y = planeta_xy[nome]
            c = cena("foco", nome)
            # anel e painel enquanto o planeta é o assunto
            if c["ini"] <= t < c["fim"] + 0.2:
                o = suave(t, c["ini"], c["ini"] + 0.35) * (1 - suave(t, c["fim"] - 0.1, c["fim"] + 0.2))
                r = 46 + 6 * math.sin(t * 4)
                d.ellipse((x - r, y - r, x + r, y + r), outline=OURO + (int(230 * o),), width=4)
                linhas = list(c["painel"])
                u = 0
                if c.get("luz_min") and len(c["falas_t"]) > 1:
                    f2 = c["falas_t"][1]
                    u = suave(t, f2["ini"], f2["fim"])
                    if u > 0:
                        linhas[-1] = f"a luz leva {int(round(c['luz_min'] * u))} minutos"
                painel(d, linhas, 440, 780, o, f_tit, f_lin)
                if c.get("luz_min") and u > 0:
                    ox, oy = 110, 1160
                    d.line((x, y, ox, oy), fill=OURO + (int(70 * o),), width=2)
                    px, py = x + (ox - x) * u, y + (oy - y) * u
                    d.ellipse((px - 9, py - 9, px + 9, py + 9), fill=(255, 240, 200, int(255 * o * (u > 0))))
                    d.text((ox, oy + 30), "você", font=fonte(32, False), anchor="mm", fill=CLARO + (int(200 * o),))
            # depois de apresentado, o nome fica
            if t >= ini + 0.2:
                o = suave(t, ini + 0.2, ini + 0.6) * apaga
                if not (c["ini"] <= t < c["fim"]) and not (c_passo and c_passo["ini"] <= t):
                    etiqueta(d, nome, x, y, o * 0.85, lado[nome], f_eti)

        if em_cint:
            o = suave(t, atual["falas_t"][-1]["ini"], atual["falas_t"][-1]["ini"] + 0.4) * \
                (1 - suave(t, atual["fim"] - 0.2, atual["fim"] + 0.1))
            if o > 0.01:
                d.rounded_rectangle((120, 760, W - 120, 1070), 30, fill=(10, 14, 22, int(215 * o)),
                                    outline=OURO + (int(160 * o),), width=2)
                b = 0.3 + 0.7 * abs(math.sin(t * 9))
                r = 4 + 4 * b
                d.ellipse((330 - r, 890 - r, 330 + r, 890 + r), fill=(235, 240, 255, int(255 * o * b)))
                d.ellipse((750 - 26, 890 - 26, 750 + 26, 890 + 26), fill=(255, 236, 200, int(255 * o)))
                d.text((330, 1005), "estrela: ponto, pisca", font=fonte(36, False), anchor="mm", fill=CLARO + (int(255 * o),))
                d.text((750, 1005), "planeta: disco, firme", font=fonte(36, False), anchor="mm", fill=CLARO + (int(255 * o),))

        if c_vis and c_vis["ini"] <= t < c_fim["ini"] + 0.6:
            f1, f2 = c_vis["falas_t"][0], c_vis["falas_t"][-1]
            o1 = suave(t, f1["ini"] + (f1["fim"] - f1["ini"]) * 0.7, f1["fim"]) * (1 - suave(t, f2["ini"], f2["ini"] + 0.4))
            o2 = suave(t, f2["ini"] + (f2["fim"] - f2["ini"]) * 0.7, f2["fim"]) * (1 - suave(t, c_passo["ini"], c_passo["ini"] + 0.4) if c_passo else apaga)
            for (ax, ay, _, _, v), o in zip(lua_alvos, (o1, o2)):
                caixa_texto(d, v["etiqueta"], f_eti, max(170, min(W - 170, ax)), ay + 110, OURO,
                            (10, 14, 22, 210), o)

        if t >= c_fim["ini"]:
            f = c_fim["falas_t"][0]
            o = suave(t, f["ini"] + 0.4, f["ini"] + 1.2)
            d.text((W / 2, 760), c_fim.get("texto_grande", ""), font=f_grande, anchor="mm", fill=OURO + (int(255 * o),))
            o2 = suave(t, f["ini"] + (f["fim"] - f["ini"]) * 0.6, f["fim"])
            d.text((W / 2, 930), c_fim.get("texto_sub", ""), font=fonte(44, False), anchor="mm", fill=CLARO + (int(255 * o2),))
            fim = suave(t, c_fim["falas_t"][-1]["ini"], c_fim["falas_t"][-1]["ini"] + 0.5)
            d.text((W / 2, 1050), "Agenda do Mundo", font=fonte(50), anchor="mm", fill=CLARO + (int(255 * fim),))
            d.text((W / 2, 1112), "@Agenda.Mundo", font=f_peq, anchor="mm", fill=VERDE + (int(255 * fim),))

        d.text((W / 2, 250), ep["serie"].split(":")[-1].strip().strip('"').upper(), font=f_serie,
               anchor="mm", fill=OURO + (int(230 * entrada),))
        d.text((W / 2, 298), f"capítulo {ep.get('capitulo', 1)}: " + ep["titulo"].lower(), font=f_peq, anchor="mm",
               fill=CLARO + (int(200 * entrada),))
        img.alpha_composite(morro)
        o = entrada * apaga
        d.text((W / 2, HORIZONTE_Y + 55), ep.get("rodape", ""), font=fonte(30, False), anchor="mm",
               fill=(151, 166, 157, int(255 * o)))
        for az, rot in ((315, "NO"), (0, "N"), (45, "NE"), (90, "L")):
            x, _ = tela(0, az)
            d.text((x, HORIZONTE_Y + 110), rot, font=fonte(32), anchor="mm",
                   fill=(151, 166, 157, int(180 * entrada * (1 - escuro))))
        for c in cenas:
            for f in c["falas_t"]:
                if f["ini"] - 0.08 <= t <= f["fim"] + 0.15:
                    o = suave(t, f["ini"] - 0.08, f["ini"] + 0.08) * (1 - suave(t, f["fim"] + 0.02, f["fim"] + 0.15))
                    caixa_texto(d, f["texto"], f_leg, W / 2, 1290, CLARO, (0, 0, 0, 165), o)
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
    ap.add_argument("--escala", type=float, help="ritmo da voz (maior = mais devagar); padrão vem do episódio")
    ap.add_argument("--saida", default="video/saida")
    ap.add_argument("--nome")
    args = ap.parse_args()

    ep = json.load(open(args.episodio, encoding="utf-8"))
    cenas, total = linha_do_tempo(ep, args.modelo, args.escala or ep.get("ritmo", 1.0))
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
           "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-shortest",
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
