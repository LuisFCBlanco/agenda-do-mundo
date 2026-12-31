"""Agenda do Mundo: gera calendários assináveis (.ics) por região e área.

Roda todo dia no GitHub Actions. Áreas calculadas (Lua, céu, sol, feriados) não
precisam de internet; áreas com dados ao vivo (economia, clima, aves) buscam a
fonte e, se ela falhar, mantêm os eventos que já estavam publicados.
"""
import json, math, os, re, sys, unicodedata, urllib.error, urllib.request, urllib.parse
from datetime import datetime, date, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import ephem, holidays
from inercia import em_andamento
from icalendar import Calendar, Event

import validar

RAIZ = Path(__file__).parent
CFG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
FUSO_BR = "America/Sao_Paulo"
TZ = ZoneInfo(FUSO_BR)  # trocado a cada cidade em main(), para os horários do texto saírem no fuso dela
SAIDA = RAIZ / "docs" / "feeds"
AGORA = datetime.now(timezone.utc)
HOJE = AGORA.astimezone(TZ).date()
INI = HOJE - timedelta(days=CFG["janela_dias_passado"])
FIM = HOJE + timedelta(days=CFG["janela_dias_futuro"])
FIM_ANO = HOJE + timedelta(days=370)  # festas anuais: um ano à frente, para o calendário nunca ficar vazio
LOG = []


def log(msg):
    LOG.append(msg)
    print(msg, file=sys.stderr)


# ---------------------------------------------------------------- utilidades
def hm(dt):
    dt = dt + timedelta(seconds=30)  # minuto mais próximo, igual ao horário do evento
    return f"{dt.hour}h{dt.minute:02d}"


def br(n, casas=2):
    return f"{n:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def local(ed):
    """ephem.Date (UTC) -> datetime no fuso da região."""
    return ephem.Date(ed).datetime().replace(tzinfo=timezone.utc).astimezone(TZ)


def ev(uid, titulo, inicio, fim=None, descricao="", dia_todo=False):
    if dia_todo:
        d = inicio if isinstance(inicio, date) and not isinstance(inicio, datetime) else inicio.date()
        return {"uid": uid, "titulo": titulo, "dia_todo": True, "inicio": d.isoformat(),
                "fim": (d + timedelta(days=1)).isoformat(), "descricao": descricao}
    arred = lambda t: (t + timedelta(seconds=30)).replace(second=0, microsecond=0)  # minuto mais próximo, não o de baixo
    inicio = arred(inicio)
    fim = arred(fim) if fim else inicio + timedelta(minutes=15)
    return {"uid": uid, "titulo": titulo, "dia_todo": False, "inicio": inicio.isoformat(),
            "fim": fim.isoformat(), "descricao": descricao}


def dias(fim=None):
    d, fim = INI, fim or FIM
    while d <= fim:
        yield d
        d += timedelta(days=1)


RUMOS = ["norte", "nordeste", "leste", "sudeste", "sul", "sudoeste", "oeste", "noroeste"]


def rumo(az_rad):
    return RUMOS[int((math.degrees(az_rad) + 22.5) % 360 // 45)]


def altura_txt(alt_graus):
    if alt_graus < 15:
        return "bem baixo"
    if alt_graus < 35:
        return "baixo"
    if alt_graus < 60:
        return "a meia altura"
    return "alto"


def observador(reg, horizonte="0"):
    o = ephem.Observer()
    o.lat, o.lon, o.elevation = str(reg["lat"]), str(reg["lon"]), reg.get("alt", 0)
    o.horizon = horizonte
    if horizonte != "0":  # o horizonte pedido já traz a refração (-0:34) ou é altura geométrica (-6, -12, -18)
        o.pressure = 0    # sem isto o PyEphem soma a refração de novo
    return o


def por_do_sol(reg, d):
    """Pôr do sol do dia d na cidade reg (borda de cima do Sol no horizonte, com refração, como nas tabelas), no fuso dela."""
    o = observador(reg, "-0:34")
    o.date = meio_dia_utc(d)
    return local(o.next_setting(ephem.Sun()))


def ao_por_do_sol(reg, uid, titulo, d, descricao, base):
    """Festa de tradição em que o dia começa ao anoitecer: o evento começa no pôr do sol da véspera, na cidade."""
    v = d - timedelta(days=1)
    try:
        q = por_do_sol(reg, v)
    except (ephem.AlwaysUpError, ephem.NeverUpError):
        return ev(uid, titulo, d, dia_todo=True, descricao=f"{descricao}\n\n{base}")
    return ev(uid, titulo, q, q + timedelta(hours=1), descricao=
              f"{descricao}\nComeça ao pôr do sol de {v:%d/%m}, às {hm(q)} aqui, e vai até o pôr do sol de {d:%d/%m}.\n\n{base}")


def meio_dia_utc(d):
    return datetime(d.year, d.month, d.day, 12, tzinfo=TZ).astimezone(timezone.utc)


def crepusculo(reg, d, tarde=True):
    """Fim do crepúsculo civil à tarde (ou começo, de manhã): sol 6° abaixo do horizonte."""
    o = observador(reg, "-6")
    o.date = meio_dia_utc(d)
    sol = ephem.Sun()
    try:
        return o.next_setting(sol, use_center=True) if tarde else o.previous_rising(sol, use_center=True)
    except (ephem.AlwaysUpError, ephem.NeverUpError):
        return None


ESTRELA = {"Ashvini": "as estrelas Sheratan e Mesarthim, na cabeça de Áries", "Bharani": "três estrelas fracas de Áries", "Krittika": "as Plêiades, em Touro",
           "Rohini": "Aldebarã, o olho vermelho de Touro", "Mrigashira": "a cabeça de Órion", "Ardra": "Betelgeuse, o ombro de Órion", "Punarvasu": "Castor e Pólux, em Gêmeos",
           "Pushya": "o centro de Câncer, perto do aglomerado do Presépio", "Ashlesha": "a cabeça da Hidra", "Magha": "Régulo, o coração de Leão",
           "Purva Phalguni": "Zosma e Chertan, nas ancas de Leão", "Uttara Phalguni": "Denébola, a cauda de Leão", "Hasta": "a constelação do Corvo", "Chitra": "Espiga, em Virgem",
           "Swati": "Arcturo, no Boieiro", "Vishakha": "as estrelas de Libra", "Anuradha": "a testa do Escorpião", "Jyeshtha": "Antares, o coração do Escorpião",
           "Mula": "o ferrão do Escorpião, na direção do centro da Via Láctea", "Purva Ashadha": "o arco de Sagitário", "Uttara Ashadha": "as estrelas do leste de Sagitário",
           "Shravana": "Altair, na Águia", "Dhanishta": "a constelação do Delfim", "Shatabhisha": "Sadachbia, em Aquário", "Purva Bhadrapada": "Markab e Scheat, no quadrado de Pégaso",
           "Uttara Bhadrapada": "Algenib e Alpheratz, no quadrado de Pégaso", "Revati": "as estrelas fracas de Peixes"}

# ---------------------------------------------------------------- Lua
FASES = [
    ("Lua nova", ephem.next_new_moon,
     "Noite sem Lua: a semana mais escura do mês, a melhor para ver estrelas fracas e a Via Láctea longe das luzes. "
     "A Lua está entre a Terra e o Sol, com o lado iluminado virado para longe de nós."),
    ("Quarto crescente", ephem.next_first_quarter_moon,
     "A Lua aparece meio iluminada à tarde e no começo da noite e se põe por volta da meia-noite. "
     "Com binóculo, a linha entre luz e sombra mostra as crateras em relevo, porque ali o sol bate rasante."),
    ("Lua cheia", ephem.next_full_moon,
     "A Lua nasce no leste quando o Sol se põe e atravessa a noite inteira. "
     "A Terra está entre os dois, então vemos o lado iluminado de frente; a claridade apaga as estrelas fracas."),
    ("Quarto minguante", ephem.next_last_quarter_moon,
     "A Lua nasce por volta da meia-noite e fica no céu de manhã. Quem acorda cedo vê a metade iluminada a oeste."),
]


def area_lua(reg):
    out = []
    for nome, fn, texto in FASES:
        t = ephem.Date(datetime.combine(INI, datetime.min.time()))
        while True:
            t = fn(t)
            quando = local(t)
            if quando.date() > FIM:
                break
            o = observador(reg)
            lua, sol = ephem.Moon(), ephem.Sun()
            # hora boa de olhar: cheia e minguante quando a Lua nasce (o nascer mais próximo do momento da fase);
            # crescente no pôr do sol; nova quando o céu fica totalmente escuro (Sol 18° abaixo do horizonte)
            try:
                if nome in ("Lua cheia", "Quarto minguante"):
                    o.date = ephem.Date(t - 0.5)
                    ver = local(o.next_rising(lua))
                    dica = f"Nasce às {hm(ver)} de {ver:%d/%m}, a {rumo(lua.az)}."
                elif nome == "Quarto crescente":
                    o.date = meio_dia_utc(quando.date())
                    o.date = o.next_setting(sol)
                    ver = local(o.date)
                    lua.compute(o)
                    dica = f"Ao pôr do sol ({hm(ver)}) ela já está {altura_txt(math.degrees(lua.alt))}, a {rumo(lua.az)}."
                else:
                    o.horizon, o.pressure = "-18", 0
                    o.date = meio_dia_utc(quando.date())
                    ver = local(o.next_setting(sol, use_center=True))
                    dica = f"Céu totalmente escuro a partir das {hm(ver)}."
            except (ephem.AlwaysUpError, ephem.NeverUpError):
                ver, dica = quando, ""
            desc = f"{texto}\n\n{dica}\nMomento exato da fase: {quando.strftime('%d/%m')} às {hm(quando)}.\n\nBase: posição calculada com a biblioteca PyEphem para {reg['nome']}."
            out.append(ev(f"lua-{nome}-{quando:%Y%m%d}", nome, ver, ver + timedelta(minutes=30), desc))
            t = ephem.Date(t + 1)
    return out


# ---------------------------------------------------------------- Céu
PLANETAS = [("Mercúrio", ephem.Mercury), ("Vênus", ephem.Venus), ("Marte", ephem.Mars),
            ("Júpiter", ephem.Jupiter), ("Saturno", ephem.Saturn)]

# Longitude do Sol (J2000) no máximo de cada chuva, pelo calendário de chuvas de meteoros da IMO para 2027 (conferido em 21/12/2026).
CHUVAS_LAMBDA = {"Líridas": 32.32, "Eta Aquáridas": 45.5, "Delta Aquáridas do Sul": 128.0, "Perseidas": 140.0,
                 "Oriônidas": 208.0, "Leônidas": 235.27, "Geminídeas": 262.2}


def lon_sol_j2000(t):
    s = ephem.Sun(); s.compute(ephem.Date(t))
    return math.degrees(ephem.Ecliptic(s, epoch=ephem.J2000).lon)


def pico_chuva(lam, d):
    """Instante em que o Sol chega à longitude lam (J2000) perto do dia d: é como a IMO dá o máximo de cada chuva."""
    a, b = float(ephem.Date(datetime(d.year, d.month, d.day) - timedelta(days=4))), float(ephem.Date(datetime(d.year, d.month, d.day) + timedelta(days=4)))
    for _ in range(40):
        m = (a + b) / 2
        if (lon_sol_j2000(m) - lam + 180) % 360 - 180 < 0:
            a = m
        else:
            b = m
    return local(ephem.Date(b))


CHUVAS = [
    (4, 22, "Líridas", "Melhor no hemisfério norte; no hemisfério sul o radiante fica baixo no norte e aparecem poucos meteoros. Melhor depois das 3h."),
    (5, 6, "Eta Aquáridas", "Uma das melhores chuvas do hemisfério sul. Olhe para o leste nas duas horas antes do amanhecer. São grãos deixados pelo cometa Halley."),
    (7, 30, "Delta Aquáridas do Sul", "Favorecida no hemisfério sul. Melhor depois da meia-noite, com o radiante alto."),
    (8, 12, "Perseidas", "A grande chuva do verão do hemisfério norte; no hemisfério sul o radiante fica muito baixo e se vê pouco."),
    (10, 21, "Oriônidas", "Outra chuva de grãos do cometa Halley. Melhor depois da meia-noite, olhando para o leste."),
    (11, 17, "Leônidas", "O radiante nasce de madrugada a leste. A taxa costuma ser baixa, mas os meteoros são rápidos."),
    (12, 14, "Geminídeas", "A chuva mais forte do ano. O radiante nasce no nordeste por volta das 22h; o melhor é depois da meia-noite. Vem do asteroide Faetonte, não de um cometa."),
]


def visiveis(reg, quando_ed):
    o = observador(reg)
    o.date = quando_ed
    vis = []
    for nome, cls in PLANETAS:
        p = cls()
        p.compute(o)
        alt = math.degrees(p.alt)
        if alt > 8:
            vis.append((nome, alt, rumo(p.az), p.mag, p))
    return o, vis


def area_ceu(reg):
    out = []
    for d in dias():
        tarde = crepusculo(reg, d, True)
        manha = crepusculo(reg, d, False)
        # resumo semanal às segundas
        if d.weekday() == 0:
            for quando, rot, chave in ((tarde, "ao anoitecer", "noite"), (manha, "antes do amanhecer", "manha")):
                if quando is None:
                    continue
                _, vis = visiveis(reg, quando)
                hora = local(quando)
                if vis:
                    linhas = [f"{n}: {altura_txt(a)} ({a:.0f}°), a {r}, brilho {br(m,1)}" for n, a, r, m, _ in sorted(vis, key=lambda x: x[3])]
                    titulo = f"Planetas {rot}: " + ", ".join(v[0] for v in sorted(vis, key=lambda x: x[3]))
                    desc = (f"Às {hm(hora)} desta semana:\n" + "\n".join(linhas) +
                            "\n\nBrilho em magnitude: quanto menor o número, mais brilhante (Vênus chega perto de -4, as estrelas mais fracas a olho nu ficam em torno de 6). "
                            "Planeta não pisca como estrela porque é um disco, não um ponto.")
                else:
                    titulo = f"Nenhum planeta brilhante {rot} esta semana"
                    desc = "Os cinco planetas visíveis a olho nu estão perto demais do Sol ou abaixo do horizonte neste horário."
                out.append(ev(f"ceu-planetas-{chave}-{d:%Y%m%d}", titulo, hora, hora + timedelta(minutes=30),
                              desc + f"\n\nBase: posições calculadas com PyEphem para {reg['nome']}."))
        # Lua perto de planeta
        for quando, rot in ((tarde, "ao anoitecer"), (manha, "antes do amanhecer")):
            if quando is None:
                continue
            o, vis = visiveis(reg, quando)
            lua = ephem.Moon(); lua.compute(o)
            if math.degrees(lua.alt) < 8:
                continue
            for nome, alt, r, m, p in vis:
                sep = math.degrees(ephem.separation(lua, p))
                if sep < 6:
                    hora = local(quando)
                    out.append(ev(f"ceu-conj-{nome}-{hora:%Y%m%d%H}", f"Lua perto de {nome}", hora, hora + timedelta(minutes=30),
                                  f"{rot.capitalize()}, {nome} fica a {br(sep,1)}° da Lua, a {r}, {altura_txt(alt)}. "
                                  f"Um punho fechado com o braço esticado cobre uns 10° de céu, então os dois cabem dentro dele.\n\n"
                                  f"A Lua anda cerca de 13° por noite contra as estrelas; amanhã ela já estará longe.\n\nBase: PyEphem."))
    # chuvas de meteoros
    for ano in {INI.year, FIM.year}:
        for mes, dia, nome, texto in CHUVAS:
            d = date(ano, mes, dia)
            if not (INI <= d <= FIM):
                continue
            t2 = datetime(ano, mes, dia, 2, tzinfo=TZ) + timedelta(days=1)
            lua = ephem.Moon(); lua.compute(ephem.Date(t2.astimezone(timezone.utc)))
            ilum = round(lua.phase)
            cond = "Lua quase ausente, boa noite para ver." if ilum < 30 else ("Lua forte atrapalha bastante." if ilum > 70 else "Lua atrapalha um pouco.")
            q = pico_chuva(CHUVAS_LAMBDA[nome], d)
            out.append(ev(f"ceu-chuva-{nome}-{ano}", f"Chuva de meteoros {nome}", q, q + timedelta(minutes=30), descricao=
                          f"{texto}\n\nLua {ilum}% iluminada na madrugada seguinte: {cond}\n"
                          f"Pico previsto: {q:%d/%m} às {hm(q)} aqui, quando o Sol chega à longitude {br(CHUVAS_LAMBDA[nome], 2).rstrip('0').rstrip(',')}°. "
                          "A taxa fica alta por algumas horas antes e depois, e vale olhar na madrugada mais próxima, com o radiante alto.\n\n"
                          "Base: longitude solar do máximo no calendário de chuvas de meteoros da International Meteor Organization; Sol e Lua calculados com PyEphem."))
    return out + area_eclipses(reg) + area_paradas(reg)


# ---------------------------------------------------------------- Eclipses, paradas dos planetas e periélio
UA_KM = 149597870.7
R_TERRA = 6378.14


def _paralaxe(corpo):
    return math.asin(R_TERRA / (corpo.earth_distance * UA_KM))


def _geo(t):
    s, l = ephem.Sun(), ephem.Moon()
    s.compute(ephem.Date(t)); l.compute(ephem.Date(t))
    return s, l


def _minimo(f, t, janela=0.6, passo=1 / 144):
    """Instante (ephem) em que f é mínima perto de t: varredura de 10 em 10 minutos e refino de 20 em 20 segundos."""
    xs = [t - janela + i * passo for i in range(int(2 * janela / passo) + 1)]
    m = min(xs, key=f)
    xs = [m - passo + i * passo / 30 for i in range(61)]
    m = min(xs, key=f)
    return m, f(m)


def _vertice(f, t):
    """Instante em que f é mínima perto de t, por uma curva ajustada a quatro dias de pontos, com margem de uns 30 minutos.
    A distância do PyEphem anda em degraus de uns 9 km: no periélio ela fica igual por horas, e o menor valor não diz a hora."""
    m = _minimo(f, t, janela=1.2, passo=1 / 24)[0]
    xs = [i / 48 for i in range(-96, 97)]
    s = {k: sum(x**k for x in xs) for k in (0, 2, 4, 6)}
    for _ in range(4):
        ys = [f(m + x) for x in xs]
        soma = lambda k: sum(x**k * y for x, y in zip(xs, ys))
        a = (s[0] * soma(2) - s[2] * soma(0)) / (s[0] * s[4] - s[2]**2)
        b = (s[6] * soma(1) - s[4] * soma(3)) / (s[2] * s[6] - s[4]**2)
        m -= b / (2 * a)
    return m, f(m)


def eclipses_entre(ini, fim):
    """Eclipses do Sol e da Lua entre duas datas, vistos do centro da Terra. Devolve dicionários com tipo e números."""
    out = []
    t = ephem.Date(datetime.combine(ini, datetime.min.time()))
    fim_ed = float(ephem.Date(datetime.combine(fim, datetime.min.time())))
    while True:
        lua_nova = float(ephem.next_new_moon(t))
        cheia = float(ephem.next_full_moon(t))
        prox = min(lua_nova, cheia)
        if prox > fim_ed:
            break
        if prox == lua_nova:
            def sep(x):
                s, l = _geo(x)
                return float(ephem.separation(s, l))
            m, d = _minimo(sep, lua_nova)
            s, l = _geo(m)
            pl, ps = _paralaxe(l), _paralaxe(s)
            if d < float(s.radius) + float(l.radius) + pl - ps:
                razao = float(l.radius) / float(s.radius)
                central = d < pl - ps
                tipo = ("total" if razao >= 1 else "anular") if central else "parcial"
                out.append({"corpo": "sol", "tipo": tipo, "max": m, "razao": razao, "sep_graus": math.degrees(d)})
        else:
            def sep_anti(x):
                s, l = _geo(x)
                return math.pi - float(ephem.separation(s, l))
            m, d = _minimo(sep_anti, cheia)
            s, l = _geo(m)
            pl, ps, rs, rl = _paralaxe(l), _paralaxe(s), float(s.radius), float(l.radius)
            umbra, penumbra = 1.02 * (pl + ps - rs), 1.02 * (pl + ps + rs)
            if d < penumbra + rl:
                tipo = "total" if d < umbra - rl else ("parcial" if d < umbra + rl else "penumbral")
                mag = (umbra + rl - d) / (2 * rl) if tipo != "penumbral" else (penumbra + rl - d) / (2 * rl)
                out.append({"corpo": "lua", "tipo": tipo, "max": m, "magnitude": mag, "sep_graus": math.degrees(d)})
        t = ephem.Date(prox + 1)
    return out


def eclipse_solar_local(reg, ecl):
    """Como o eclipse do Sol aparece de uma cidade: início, máximo, fim e quanto do Sol a Lua cobre. None se não dá para ver."""
    o = observador(reg)
    pontos = []
    for i in range(-240, 241, 2):
        o.date = ephem.Date(ecl["max"] + i / 1440)
        s, l = ephem.Sun(), ephem.Moon()
        s.compute(o); l.compute(o)
        if math.degrees(s.alt) < -0.8:
            continue
        d, rs, rl = float(ephem.separation(s, l)), float(s.radius), float(l.radius)
        if d < rs + rl:
            pontos.append((float(o.date), (rs + rl - d) / (2 * rs), d < abs(rl - rs), math.degrees(s.alt)))
    if not pontos:
        return None
    pico = max(pontos, key=lambda x: x[1])
    return {"inicio": pontos[0][0], "fim": pontos[-1][0], "max": pico[0], "fracao": min(pico[1], 1.0),
            "central": any(p[2] for p in pontos), "alt": pico[3]}


ECL_TXT = {
    ("sol", "anular"): "A Lua passa bem na frente do Sol, mas está longe da Terra e parece menor que ele: sobra um anel de fogo em volta. O anel só aparece numa faixa estreita; fora dela, o eclipse é parcial.",
    ("sol", "total"): "A Lua cobre o Sol inteiro numa faixa estreita da Terra, e o dia vira noite por alguns minutos. Fora da faixa, o eclipse é parcial.",
    ("sol", "parcial"): "A Lua passa raspando na frente do Sol e cobre só uma parte dele, como uma mordida no disco.",
    ("lua", "total"): "A Lua entra inteira na sombra da Terra e fica avermelhada: é a luz do Sol filtrada por todos os nasceres e pores do sol do planeta ao mesmo tempo.",
    ("lua", "parcial"): "Uma parte da Lua entra na sombra escura da Terra e parece mordida.",
    ("lua", "penumbral"): "A Lua passa só pela meia-sombra da Terra. Ela escurece pouco, e muita gente nem percebe; com foto lado a lado, a borda fica mais cinzenta.",
}
SEGURANCA_SOL = "Nunca olhe para o Sol sem filtro próprio para eclipse (ISO 12312-2): óculos escuros comuns e filme de raio X não protegem. Um furinho num papelão projetando o Sol no chão funciona e é seguro."


def area_eclipses(reg):
    out = []
    for e in eclipses_entre(INI, FIM_ANO):
        quando = local(ephem.Date(e["max"]))
        nome = f"Eclipse {e['tipo']} do {'Sol' if e['corpo'] == 'sol' else 'da Lua'}"
        base = ECL_TXT[(e["corpo"], e["tipo"])]
        if e["corpo"] == "sol":
            loc = eclipse_solar_local(reg, e)
            if loc:
                ini, mx, fim = (local(ephem.Date(x)) for x in (loc["inicio"], loc["max"], loc["fim"]))
                pct = round(loc["fracao"] * 100)
                como = ("o anel completo" if e["tipo"] == "anular" else "a fase total") if loc["central"] else f"parcial, com a Lua cobrindo cerca de {pct}% do diâmetro do Sol"
                titulo = f"{nome}: visível daqui, {('anel completo' if e['tipo'] == 'anular' else 'total') if loc['central'] else f'a Lua cobre {pct}% da largura do Sol'}"
                desc = (f"{base}\n\nEm {reg['nome']}: começa às {hm(ini)}, chega ao máximo às {hm(mx)} e termina às {hm(fim)}, "
                        f"{como}, com o Sol a {loc['alt']:.0f}° de altura no máximo. Quem está mais perto da faixa central vê mais Sol coberto.\n\n{SEGURANCA_SOL}")
                out.append(ev(f"eclipse-sol-{quando:%Y%m%d}", titulo, ini, fim, desc + "\n\nBase: posições do Sol e da Lua calculadas com PyEphem para esta cidade; a borda da faixa varia alguns quilômetros com o relevo, então confira num mapa de eclipse antes de viajar."))
            else:
                desc = f"{base}\n\nDe {reg['nome']} ele não aparece: aqui o Sol está abaixo do horizonte ou a sombra da Lua passa longe. Máximo para a Terra às {hm(quando)} de {quando:%d/%m}."
                out.append(ev(f"eclipse-sol-{quando:%Y%m%d}", f"{nome} (não visível daqui)", quando, quando + timedelta(minutes=15),
                              descricao=desc + "\n\nBase: PyEphem."))
        else:
            o = observador(reg); o.date = ephem.Date(e["max"])
            l = ephem.Moon(); l.compute(o)
            alt = math.degrees(l.alt)
            onde = (f"Em {reg['nome']} a Lua está a {alt:.0f}° de altura no momento máximo, a {rumo(l.az)}: dá para ver." if alt > 0
                    else f"Em {reg['nome']} a Lua está abaixo do horizonte no momento máximo; não dá para ver daqui.")
            out.append(ev(f"eclipse-lua-{quando:%Y%m%d}", nome + ("" if alt > 0 else " (não visível daqui)"), quando, quando + timedelta(minutes=60),
                          f"{base}\n\nMáximo às {hm(quando)} de {quando:%d/%m}. {onde}\nEclipse da Lua não tem perigo: pode olhar a olho nu.\n\nBase: sombra da Terra e posições calculadas com PyEphem."))
    return out


PARADAS_TXT = {
    "interno": "Mercúrio e Vênus andam por dentro da órbita da Terra. Quando passam entre nós e o Sol, eles nos ultrapassam por dentro e parecem andar para trás contra as estrelas.",
    "externo": "A Terra anda mais rápido que os planetas de fora. Quando ela ultrapassa um deles, ele parece parar e andar para trás contra as estrelas, como um carro mais lento visto da janela de um carro que passa.",
}


def area_paradas(reg):
    """Planetas que param e mudam de sentido contra as estrelas (começo e fim do movimento retrógrado)."""
    out = []
    t0 = float(ephem.Date(datetime.combine(INI, datetime.min.time())))
    t1 = float(ephem.Date(datetime.combine(FIM_ANO, datetime.min.time())))
    for nome, cls in PLANETAS:
        def lon(t):
            p = cls(); p.compute(ephem.Date(t))
            return math.degrees(ephem.Ecliptic(p).lon)

        def anda(t):
            return ((lon(t + 0.5) - lon(t - 0.5) + 180) % 360 - 180) > 0
        t, ant = t0, anda(t0)
        while t < t1:
            t += 1
            agora = anda(t)
            if agora != ant:
                q = local(_bissecao(anda, t - 1, t))
                if agora:
                    tit, frase = f"{nome} volta a andar para a frente no céu", f"{nome} termina o movimento retrógrado e volta a andar para leste contra as estrelas."
                else:
                    tit, frase = f"{nome} para e começa a andar para trás no céu", f"{nome} começa o movimento retrógrado: por algumas semanas ele anda para oeste contra as estrelas."
                tipo = "interno" if nome in ("Mercúrio", "Vênus") else "externo"
                out.append(ev(f"ceu-parada-{nome}-{q:%Y%m%d}", tit, q, descricao=
                              f"{frase} Nada muda no planeta: o que muda é o ponto de vista daqui.\n\n{PARADAS_TXT[tipo]}\n\n"
                              f"Os astrônomos antigos levaram séculos para explicar esse laço: Ptolomeu usou círculos dentro de círculos; Copérnico mostrou que basta pôr o Sol no centro.\n\n"
                              f"Momento exato: {q:%d/%m} às {hm(q)}.\n\nBase: longitude eclíptica de {nome} calculada com PyEphem."))
            ant = agora
    return out


def area_perielio(reg):
    """Periélio e afélio: a Terra mais perto e mais longe do Sol."""
    out = []
    t0 = float(ephem.Date(datetime.combine(INI, datetime.min.time())))
    t1 = float(ephem.Date(datetime.combine(FIM_ANO, datetime.min.time())))

    def dist(t):
        s = ephem.Sun(); s.compute(ephem.Date(t))
        return s.earth_distance

    t = t0 + 1
    while t < t1:
        a, b, c = dist(t - 1), dist(t), dist(t + 1)
        if (b < a and b <= c) or (b > a and b >= c):
            perto = b < a
            f = dist if perto else (lambda x: -dist(x))
            m, _ = _vertice(f, t)
            q, km = local(ephem.Date(round(m * 48) / 48)), dist(m) * UA_KM  # meia hora mais próxima
            if INI <= q.date() <= FIM_ANO:
                out.append(ev(f"sol-{'perielio' if perto else 'afelio'}-{q:%Y%m%d}",
                              f"{'Periélio: a Terra no ponto mais perto do Sol' if perto else 'Afélio: a Terra no ponto mais longe do Sol'}",
                              q, descricao=
                              f"Por volta das {hm(q)} de {q:%d/%m}, a Terra passa a {br(km / 1e6, 1)} milhões de km do Sol. "
                              + ("É em janeiro, no meio do verão do sul e do inverno do norte: prova de que a estação não vem da distância, e sim da inclinação do eixo. "
                                 "Perto do Sol a Terra também anda mais rápido, e por isso o verão do sul é uns quatro dias mais curto que o do norte."
                                 if perto else "É em julho, no inverno do sul e no verão do norte. A diferença de distância ao longo do ano é de uns 3%, pequena demais para fazer estação.")
                              + "\n\nBase: distância Terra-Sol calculada com PyEphem."))
            t += 20
        t += 1
    return out


# ---------------------------------------------------------------- Sol e estações
RUMOS16 = ["norte", "norte-nordeste", "nordeste", "leste-nordeste", "leste", "leste-sudeste", "sudeste", "sul-sudeste",
           "sul", "sul-sudoeste", "sudoeste", "oeste-sudoeste", "oeste", "oeste-noroeste", "noroeste", "norte-noroeste"]


def rumo16(az_rad):
    return RUMOS16[int((math.degrees(az_rad) + 11.25) % 360 // 22.5)]


def lat_txt(x):
    return f"{br(abs(x), 1)}° {'S' if x < 0 else 'N'}"


def ceu_no_instante(reg, t):
    """O que está no céu num instante: a Lua (ou quando ela nasce) e os planetas acima de 8°."""
    o = observador(reg)
    o.date = t
    lua = ephem.Moon(); lua.compute(o)
    if math.degrees(lua.alt) > 2:
        txt = f"a Lua, {lua.phase:.0f}% iluminada, está {altura_txt(math.degrees(lua.alt))} a {rumo16(lua.az)}"
    else:
        try:
            txt = f"a Lua está abaixo do horizonte e nasce às {hm(local(o.next_rising(ephem.Moon())))}"
        except (ephem.AlwaysUpError, ephem.NeverUpError):
            txt = "a Lua está abaixo do horizonte"
    _, vis = visiveis(reg, t)
    if vis:
        txt += "; " + ", ".join(f"{n} {altura_txt(a)} a {r}" for n, a, r, m, _ in sorted(vis, key=lambda x: x[3]))
    else:
        txt += "; nenhum planeta brilhante acima do horizonte"
    return txt


def proximo_marco(t):
    cands = [(ephem.next_solstice(t), "solstício"), (ephem.next_equinox(t), "equinócio")]
    q, nome = min(cands, key=lambda x: float(x[0]))
    return int(float(q) - float(t)), nome


def dados_sol(reg, d):
    o = observador(reg, "-0:34")
    o.date = meio_dia_utc(d) - timedelta(hours=12)
    sol = ephem.Sun()
    nasce = o.next_rising(sol)
    o.date = nasce; sol.compute(o); az_n = sol.az
    o.horizon = "0"
    tr = o.next_transit(ephem.Sun())
    o.date = tr; sol.compute(o)
    alt_noon, dec, dist = math.degrees(sol.alt), math.degrees(sol.dec), sol.earth_distance * 149.5978707
    o.horizon = "-0:34"
    poe = o.next_setting(ephem.Sun())
    o.date = poe; sol.compute(o); az_p = sol.az
    crep = {}
    for nome, hz in (("civil", "-6"), ("nautico", "-12"), ("astronomico", "-18")):
        o2 = observador(reg, hz); o2.date = poe
        try:
            crep[nome] = o2.next_setting(ephem.Sun(), use_center=True)
        except (ephem.AlwaysUpError, ephem.NeverUpError):
            crep[nome] = None
    return {"nasce": nasce, "poe": poe, "az_n": az_n, "az_p": az_p, "transito": tr, "alt": alt_noon, "dec": dec, "dist": dist, "crep": crep}


def area_sol(reg):
    out = []
    lat = reg["lat"]
    hist = {}
    for d in [INI - timedelta(days=7 + i) for i in range(1)] + [INI - timedelta(days=1)] + list(dias()):
        try:
            hist[d] = dados_sol(reg, d)
        except (ephem.AlwaysUpError, ephem.NeverUpError):
            continue
    for d in dias():
        x, ont = hist.get(d), hist.get(d - timedelta(days=1))
        if not x:
            continue
        n, p, tr = local(x["nasce"]), local(x["poe"]), local(x["transito"])
        dur = (p - n).total_seconds() / 60
        h, m = divmod(round(dur), 60)
        frases = [f"Nascer às {hm(n)}, a {math.degrees(x['az_n']):.0f}° ({rumo16(x['az_n'])})"]
        if ont:
            dn = (n - local(ont["nasce"])).total_seconds() / 60 - 1440
            daz = math.degrees(x["az_n"] - ont["az_n"])
            frases[0] += (f", {br(abs(dn), 1)} min {'mais cedo' if dn < 0 else 'mais tarde'} que ontem" if abs(dn) >= 0.05 else ", no mesmo minuto de ontem")
            frases[0] += f" e {br(abs(daz), 2)}° mais {'ao sul' if daz > 0 else 'ao norte'} no horizonte"
            ddur = dur - (local(ont["poe"]) - local(ont["nasce"])).total_seconds() / 60
            frases.append(f"Dia de {h}h{m:02d}, {br(abs(ddur), 1)} min {'mais longo' if ddur >= 0 else 'mais curto'} que ontem")
        else:
            frases.append(f"Dia de {h}h{m:02d}")
        sub = x["dec"]
        if ont and (sub - lat) * (ont["dec"] - lat) <= 0:  # a declinação do Sol cruzou a latitude da cidade desde ontem
            frases.append(f"Ao meio-dia solar ({hm(tr)}) o Sol passa a pino sobre {reg['nome']}: um poste não faz sombra nenhuma. Isso só acontece entre os trópicos, duas vezes por ano")
        else:
            sombra = 100 / math.tan(math.radians(x["alt"]))
            lado = "sul" if sub > lat else "norte"
            frases.append(f"Ao meio-dia solar ({hm(tr)}) o Sol sobe a {x['alt']:.0f}° e está a pino sobre a latitude {lat_txt(sub)}; "
                          f"aqui, um bastão de 1 metro faz sombra de {br(sombra, 0)} cm apontando para o {lado}")
        sem = hist.get(d - timedelta(days=7)) or next((hist[k] for k in sorted(hist) if k < d), None)
        dd = x["dist"] - sem["dist"] if sem else 0
        frases.append(f"A Terra está a {br(x['dist'], 2)} milhões de km do Sol" +
                      (f", {br(abs(dd) * 1000, 0)} mil km {'mais perto' if dd < 0 else 'mais longe'} que há uma semana" if sem and abs(dd) > 0.001 else ""))
        dias_m, marco = proximo_marco(x["transito"])
        frases.append(f"Faltam {dias_m} dias para o próximo {marco}" if dias_m > 1 else f"O {marco} é {'amanhã' if dias_m == 1 else 'hoje'}")
        out.append(ev(f"sol-nasce-{d:%Y%m%d}", f"Sol nasce · dia de {h}h{m:02d}", n, n + timedelta(minutes=10),
                      ".\n".join(frases) + ".\n\nBase: posições do Sol calculadas com PyEphem para esta cidade, com refração atmosférica padrão."))
        c = x["crep"]
        fr = [f"Pôr às {hm(p)}, a {math.degrees(x['az_p']):.0f}° ({rumo16(x['az_p'])})"]
        if ont:
            dp = (p - local(ont["poe"])).total_seconds() / 60 - 1440
            fr[0] += f", {br(abs(dp), 1)} min {'mais tarde' if dp > 0 else 'mais cedo'} que ontem" if abs(dp) >= 0.05 else ", no mesmo minuto de ontem"
        if c["civil"] and c["nautico"] and c["astronomico"]:
            ca = local(c["astronomico"])
            fr.append(f"Crepúsculo civil até {hm(local(c['civil']))}, náutico até {hm(local(c['nautico']))} e astronômico até {hm(ca)}: "
                      f"{round((ca - p).total_seconds() / 60)} minutos de lusco-fusco até o céu ficar escuro de verdade")
            fr.append("Ao escurecer, " + ceu_no_instante(reg, c["civil"]))
        out.append(ev(f"sol-poe-{d:%Y%m%d}", "Pôr do sol", p, p + timedelta(minutes=10),
                      ".\n".join(fr) + ".\n\nBase: PyEphem, para esta cidade."))
    return out


def area_estacoes(reg):
    out = []
    sul = reg.get("lat", -1) < 0
    nomes = (["outono", "inverno", "primavera", "verão"] if sul else ["primavera", "verão", "outono", "inverno"])
    marcos = [(ephem.next_vernal_equinox, "Equinócio: começa o outono" if sul else "Equinócio: começa a primavera",
               "Dia e noite com quase a mesma duração. Daqui em diante os dias " + ("encurtam" if sul else "crescem") + " até o solstício de junho."),
              (ephem.next_summer_solstice, f"Solstício: começa o {nomes[1]}",
               ("Noite mais longa" if sul else "Dia mais longo") + " do ano nesta cidade. O Sol do meio-dia fica no ponto " + ("mais baixo" if sul else "mais alto") + " do ano."),
              (ephem.next_autumnal_equinox, "Equinócio: começa a primavera" if sul else "Equinócio: começa o outono",
               "Dia e noite com quase a mesma duração. Daqui em diante os dias " + ("crescem" if sul else "encurtam") + " até o solstício de dezembro."),
              (ephem.next_winter_solstice, f"Solstício: começa o {nomes[3]}",
               ("Dia mais longo" if sul else "Noite mais longa") + " do ano nesta cidade. O Sol do meio-dia fica no ponto " + ("mais alto" if sul else "mais baixo") + " do ano; no Trópico de Capricórnio ele passa a pino.")]
    for fn, titulo, texto in marcos:
        t = fn(ephem.Date(datetime.combine(INI, datetime.min.time())))
        q = local(t)
        if q.date() <= FIM_ANO:
            out.append(ev(f"sol-marco-{q:%Y%m%d}", titulo, q, q + timedelta(minutes=30),
                          f"{texto}\nMomento exato: {q.strftime('%d/%m/%Y')} às {hm(q)}.\n\nA causa é a inclinação de 23,4° do eixo da Terra, não a distância ao Sol: a Terra fica mais perto do Sol em janeiro, quando é verão no hemisfério sul e inverno no norte.\n\nBase: PyEphem."))
    return out + area_perielio(reg)


# ---------------------------------------------------------------- Feriados
def area_feriados(reg):
    anos = list(range(INI.year, FIM_ANO.year + 1))
    pais = reg.get("pais", "BR")
    cls = holidays.country_holidays(pais).__class__
    langs = getattr(cls, "supported_languages", ())
    lang = next((l for l in ("pt_BR", "pt_PT", "en_US") if l in langs), None)
    kw = {"language": lang} if lang else {}
    sub = reg.get("uf") if pais == "BR" and reg.get("uf") else None
    est = holidays.country_holidays(pais, subdiv=sub, years=anos, **kw)
    nac = holidays.country_holidays(pais, years=anos)
    mun = feriados_municipais(reg, anos)
    aviso = "" if mun else " Os feriados municipais desta cidade ainda não entram nesta agenda."
    out = []
    for d, nome in sorted(est.items()):
        if INI <= d <= FIM_ANO:
            tipo = f"Feriado nacional ({reg.get('pais_nome', pais)})" if d in nac else f"Feriado estadual ({sub})"
            out.append(ev(f"feriado-{d:%Y%m%d}", nome, d, descricao=f"{tipo}.{aviso}\n\nBase: biblioteca holidays (python-holidays).", dia_todo=True))
    for d, nome, fonte in mun:
        if INI <= d <= FIM_ANO and d not in est:
            out.append(ev(f"feriado-mun-{d:%Y%m%d}", nome, d, descricao=f"Feriado municipal ({reg['nome']}).\n\nFonte: {fonte}.", dia_todo=True))
    return out


def feriados_municipais(reg, anos):
    """Feriados da própria cidade, listados em config.json como "MM-DD" (data fixa) ou "pascoa+N" (móvel, ex.: Corpus Christi = pascoa+60)."""
    from dateutil.easter import easter
    out = []
    for f in reg.get("feriados_municipais", []):
        for ano in anos:
            try:
                regra = str(f["data"])
                if regra.startswith("pascoa"):
                    d = easter(ano) + timedelta(days=int(regra[6:] or 0))
                else:
                    mes, dia = regra.split("-")
                    d = date(ano, int(mes), int(dia))
            except (ValueError, KeyError) as ex:
                log(f"[{reg['id']}/feriados] feriado municipal ignorado {f!r}: {ex}")
                break
            out.append((d, f.get("nome", "Feriado municipal"), f.get("fonte", "prefeitura")))
    return out




# ---------------------------------------------------------------- calendários de outras tradições
def _primeiro_dia(h, nomes_pt, desc_extra, prefixo):
    """Um evento por festa (primeiro dia de cada sequência com o mesmo nome)."""
    out, vistos = [], set()
    for d, nome in sorted(h.items()):
        base = nome.split(" (")[0].strip()
        ant = h.get(d - timedelta(days=1))
        if base.lower().endswith("eve") or (ant and ant.split(" (")[0].strip() == base):
            continue
        if not (INI <= d <= FIM_ANO):
            continue
        chave = next((k for k in nomes_pt if re.search(rf"\b{re.escape(k.lower())}\b", base.lower())), None)
        if chave is None:
            continue
        titulo, texto = nomes_pt[chave]
        vistos.add(base)
        out.append(ev(f"{prefixo}-{d:%Y%m%d}-{chave[:12]}", titulo, d, dia_todo=True, descricao=f"{texto}\n\n{desc_extra}"))
    return out


JUDAICO = [  # (mês hebraico, dia, título, texto) — Nisan=1 ... Tishrei=7, Kislev=9, Shevat=11, Adar=12 (Adar II=13 em ano bissexto)
    (7, 1, "Rosh Hashaná", "Ano-novo judaico. Abre os Dez Dias de Arrependimento; o shofar, um chifre de carneiro, é tocado na sinagoga."),
    (7, 10, "Yom Kipur", "Dia do Perdão, o mais solene do ano: 25 horas de jejum e oração."),
    (7, 15, "Sucot", "Festa das Cabanas: sete dias morando ou comendo em cabanas de teto aberto, lembrando os 40 anos no deserto e a colheita de outono em Israel."),
    (7, 22, "Simchat Torá", "Fim e recomeço da leitura anual da Torá, com dança nas sinagogas."),
    (9, 25, "Chanucá", "Festa das Luzes, oito noites acendendo uma vela a mais por noite, lembrando a reconsagração do Templo de Jerusalém no século 2 a.C."),
    (11, 15, "Tu BiShvat", "Ano-novo das árvores: no inverno de Israel, a seiva volta a subir nas amendoeiras, as primeiras a florir."),
    (1, 15, "Pessach", "Páscoa judaica, a saída do Egito. Oito dias sem pão fermentado; começa com o jantar do Sêder."),
    (3, 6, "Shavuot", "Festa das Semanas, 50 dias depois de Pessach: a entrega da Torá no Sinai e a colheita do trigo."),
]


def area_judaico(reg):
    from convertdate import hebrew
    out = []
    for ano_g in range(INI.year, FIM_ANO.year + 1):
        for ano_h in (ano_g + 3760, ano_g + 3761):
            itens = list(JUDAICO)
            purim_mes = 13 if hebrew.leap(ano_h) else 12
            itens.append((purim_mes, 14, "Purim", "Lembra a rainha Ester e a salvação dos judeus da Pérsia. Leitura do Livro de Ester, fantasias e troca de presentes de comida."))
            for mes, dia, titulo, texto in itens:
                try:
                    d = date(*hebrew.to_gregorian(ano_h, mes, dia))
                except ValueError:
                    continue
                if INI <= d <= FIM_ANO:
                    out.append(ao_por_do_sol(reg, f"jud-{titulo}-{d:%Y}", titulo, d,
                                             f"{texto}\n\nO calendário é lunissolar: os meses seguem a Lua e um 13º mês entra 7 vezes a cada 19 anos para manter as festas na estação certa. "
                                             "O dia judaico começa ao anoitecer.",
                                             "Base: conversão do calendário hebraico (convertdate); pôr do sol da cidade calculado com PyEphem."))
    return list({e["uid"]: e for e in out}.values())


ISLAMICO = [(1, 1, "Ano-novo islâmico", "Primeiro de Muharram, que marca a Hégira, a ida de Maomé de Meca para Medina em 622."),
            (1, 10, "Ashura", "Dia de jejum voluntário para sunitas; para xiitas, luto pela morte de Hussein em Karbala."),
            (3, 12, "Mawlid", "Nascimento do profeta Maomé, celebrado em boa parte do mundo muçulmano."),
            (9, 1, "Começa o Ramadã", "Mês de jejum do nascer ao pôr do sol. A refeição que quebra o jejum ao anoitecer se chama iftar."),
            (9, 27, "Laylat al-Qadr, a Noite do Destino", "A noite em que, para a tradição, o Alcorão começou a ser revelado a Maomé; a surata 97 diz que ela vale mais que mil meses. "
             "O texto não fixa a data: os ditos do profeta a põem numa das noites ímpares dos últimos dez dias do Ramadã, e a 27ª é a mais observada. "
             "Como o dia islâmico começa ao pôr do sol, a vigília é a noite que abre esse dia."),
            (10, 1, "Eid al-Fitr", "Festa do fim do Ramadã: oração da manhã, roupas novas, visitas e doações."),
            (12, 10, "Eid al-Adha", "Festa do Sacrifício, no auge da peregrinação a Meca, lembrando Abraão."),]


def area_islamico(reg):
    from convertdate import islamic
    out = []
    a0 = islamic.from_gregorian(INI.year, INI.month, INI.day)[0]
    for ano_h in (a0, a0 + 1, a0 + 2):
        for mes, dia, titulo, texto in ISLAMICO:
            d = date(*islamic.to_gregorian(ano_h, mes, dia))
            if INI <= d <= FIM_ANO:
                out.append(ao_por_do_sol(reg, f"isl-{mes}-{dia}-{ano_h}", titulo, d,
                                         f"{texto}\n\nO calendário islâmico é puramente lunar: 12 meses de 29 ou 30 dias, cerca de 11 dias mais curto que o nosso ano, "
                                         "então cada festa anda pelas estações ao longo de 33 anos. O dia islâmico começa ao anoitecer.\n"
                                         "Data estimada pelo calendário tabular: o início real depende de avistar a Lua crescente e pode variar um ou dois dias conforme o país.",
                                         "Base: calendário hijri tabular (convertdate); pôr do sol da cidade calculado com PyEphem."))
    return out


TERMOS = ["Equinócio da primavera (Chunfen)", "Claridade pura (Qingming)", "Chuva dos grãos (Guyu)", "Início do verão (Lixia)",
          "Grão pequeno (Xiaoman)", "Grão com espiga (Mangzhong)", "Solstício de verão (Xiazhi)", "Calor pequeno (Xiaoshu)",
          "Calor grande (Dashu)", "Início do outono (Liqiu)", "Fim do calor (Chushu)", "Orvalho branco (Bailu)",
          "Equinócio de outono (Qiufen)", "Orvalho frio (Hanlu)", "Descida da geada (Shuangjiang)", "Início do inverno (Lidong)",
          "Neve pequena (Xiaoxue)", "Neve grande (Daxue)", "Solstício de inverno (Dongzhi)", "Frio pequeno (Xiaohan)",
          "Frio grande (Dahan)", "Início da primavera (Lichun)", "Água da chuva (Yushui)", "Despertar dos insetos (Jingzhe)"]


def lon_sol(t):
    """Longitude eclíptica aparente do Sol (com aberração e nutação), a que dá o instante oficial de solstícios e equinócios."""
    s = ephem.Sun(); s.compute(ephem.Date(t))
    return math.degrees(ephem.Ecliptic(ephem.Equatorial(s.g_ra, s.g_dec, epoch=ephem.Date(t))).lon)


def cruzamentos(passo, desloc=0.0, ate=None):
    """Instantes em que a longitude do Sol (menos desloc) cruza múltiplos de 'passo' graus, na janela."""
    t, fim = ephem.Date(datetime.combine(INI, datetime.min.time())), ephem.Date(datetime.combine(ate or FIM, datetime.min.time()))
    out = []
    ant = int(((lon_sol(t) - desloc) % 360) // passo)
    while t < fim:
        t2 = ephem.Date(t + 0.5)
        k = int(((lon_sol(t2) - desloc) % 360) // passo)
        if k != ant:
            a, b = float(t), float(t2)
            for _ in range(30):
                m = (a + b) / 2
                if int(((lon_sol(m) - desloc) % 360) // passo) == ant:
                    a = m
                else:
                    b = m
            out.append((ephem.Date(b), k))
            ant = k
        t = t2
    return out


CHINA = {"Chinese New Year": ("Ano-novo chinês (Festa da Primavera)", "A maior festa da China: reuniões de família, envelopes vermelhos e fogos. Abre o novo ano do calendário lunissolar, na segunda Lua nova depois do solstício de dezembro."),
         "Tomb-Sweeping": ("Qingming, dia de varrer os túmulos", "Famílias limpam os túmulos dos antepassados e fazem passeios ao ar livre na primavera chinesa."),
         "Dragon Boat": ("Festa do Barco-Dragão", "Corridas de barcos e bolinhos de arroz em folha de bambu, no 5º dia do 5º mês lunar."),
         "Mid-Autumn": ("Festa do Meio do Outono", "Noite de Lua cheia de outono no hemisfério norte: famílias olham a Lua e comem bolos da Lua.")}


def area_chines(reg):
    out = []
    for t, k in cruzamentos(15, ate=FIM_ANO):
        q = local(t)
        nome = TERMOS[k]
        out.append(ev(f"chi-termo-{q:%Y%m%d}", nome, q, q + timedelta(minutes=30), descricao=
                      f"Começa uma das 24 estações solares do calendário chinês, a cada 15° que o Sol avança na eclíptica (agora em {k*15}°). "
                      "Os nomes descrevem o clima e o trabalho do campo na planície do rio Amarelo, no hemisfério norte; aqui no Brasil as estações estão invertidas. "
                      "Em 2016 a UNESCO reconheceu o sistema como patrimônio imaterial.\n"
                      f"Momento exato: {q:%d/%m} às {hm(q)}.\n\nBase: longitude do Sol calculada com PyEphem."))
    anos = list(range(INI.year, FIM_ANO.year + 1))
    out += _primeiro_dia(holidays.China(years=anos, language="en_US"), CHINA,
                         "Data oficial do calendário de feriados da China.\n\nBase: python-holidays.", "chi")
    return out


HINDU = {"Diwali": ("Diwali, a festa das luzes", "Lamparinas acesas em casas e templos celebram a vitória da luz sobre a escuridão; cai na Lua nova do mês de Kartika."),
         "Holi": ("Holi, a festa das cores", "Pó colorido e água jogados nas ruas celebram a chegada da primavera indiana, na Lua cheia de Phalguna."),
         "Maha Shivaratri": ("Maha Shivaratri", "A grande noite de Shiva: jejum e vigília noturna nos templos."),
         "Makar Sankranti": ("Makar Sankranti", "O Sol entra em Capricórnio sideral; festa da colheita com pipas no céu de vários estados indianos."),
         "Ram Navami": ("Rama Navami", "Nascimento de Rama, herói do Ramayana."),
         "Janmashtami": ("Krishna Janmashtami", "Nascimento de Krishna, celebrado à meia-noite."),
         "Ganesh Chaturthi": ("Ganesh Chaturthi", "Festa de Ganesha, o deus que remove obstáculos; estátuas levadas em procissão até a água."),
         "Dussehra": ("Dussehra", "Vitória de Rama sobre Ravana, o bem sobre o mal; encerra os nove dias de Navaratri."),
         "Navratri": ("Navaratri", "Nove noites dedicadas à deusa Durga, com danças em roda."),
         "Raksha Bandhan": ("Raksha Bandhan", "Irmãs amarram um fio no pulso dos irmãos, um laço de proteção mútua."),
         "Onam": ("Onam", "Festa da colheita em Kerala, com tapetes de flores."),
         "Pongal": ("Pongal", "Festa da colheita no sul da Índia, com arroz cozido no leite até transbordar."),
         "Guru Nanak": ("Aniversário de Guru Nanak", "Fundador do sikhismo; a data mais importante do calendário sikh."),
         "Chhath": ("Chhath Puja", "Oferendas ao Sol nascente e poente às margens dos rios.")}


IST = timezone(timedelta(hours=5, minutes=30))
try:  # homilias lidas e aprovadas por Luís (18/12/2026): camadas do dia, chave interior, outras tradições e homilia
    HOMILIAS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "textos", "homilias", "homilias.json"), encoding="utf-8"))
except Exception:
    HOMILIAS = {}


def gita_jayanti():
    """Mokshada Ekadashi: 11º tithi da quinzena clara do mês Margashirsha (amanta: Lua nova com o Sol sideral em Escorpião), pelo nascer do sol em Nova Délhi."""
    delhi = {"lat": 28.6139, "lon": 77.2090}
    out, t = [], ephem.Date(datetime.combine(INI - timedelta(days=20), datetime.min.time()))
    while True:
        nm = ephem.next_new_moon(t)
        t = ephem.Date(nm + 1)
        if ephem.Date(nm).datetime().date() > FIM_ANO:
            break
        if int(((lon_sol(nm) - ayanamsa(nm)) % 360) // 30) != 7:  # 7 = Vrishchika (Escorpião)
            continue
        d0 = ephem.Date(nm).datetime().replace(tzinfo=timezone.utc).astimezone(IST).date()
        for k in range(8, 15):
            d = d0 + timedelta(days=k)
            o = observador(delhi, "-0:34")
            o.date = datetime(d.year, d.month, d.day, 0, tzinfo=IST).astimezone(timezone.utc)
            if tithi(o.next_rising(ephem.Sun())) >= 11:
                if INI <= d <= FIM_ANO:
                    out.append(ev(f"hin-gita-{d:%Y}", "Gita Jayanti: o dia da Bhagavad Gita", d, dia_todo=True, descricao=
                                  "Lembra o dia em que, pela tradição, Krishna ensinou a Bhagavad Gita a Arjuna no campo de batalha de Kurukshetra, antes da guerra do Mahabharata. "
                                  "Gita quer dizer canção; Bhagavad, do Senhor. São 700 versos em 18 capítulos, dentro do livro 6 do Mahabharata, compostos entre os séculos 2 a.C. e 2 d.C., segundo a maioria dos estudiosos. "
                                  "Cai no Mokshada Ekadashi, o 11º dia da Lua crescente do mês Margashirsha; moksha é libertação. "
                                  "Em Kurukshetra, no estado de Haryana, há leitura contínua do texto, e muitos devotos jejuam.\n\n"
                                  "Data pelo nascer do sol em Nova Délhi; algumas tradições contam um dia depois.\n\n"
                                  + (HOMILIAS["gita"] + "\n\n" + ceu_completo("gita", d) + "\n\n" if HOMILIAS.get("gita") else "") + "Base: posições do Sol e da Lua com PyEphem, ayanamsa de Lahiri aproximado."))
                break
    return out


def area_hindu(reg):
    anos = list(range(INI.year, FIM_ANO.year + 1))
    h = holidays.India(years=anos, language="en_US")
    try:
        h.update(holidays.India(years=anos, language="en_US", categories=("optional",)))
    except Exception:
        pass
    h = {d: n for d, n in h.items() if not re.search(r"\((Saptami|Mahashtami|Mahanavami)\)", n)}  # Dussehra é o 10º dia
    return gita_jayanti() + _primeiro_dia(h, HINDU, "O calendário hindu é lunissolar, com meses que seguem a Lua; por isso a data muda a cada ano no nosso calendário. "
                         "Data do calendário oficial de feriados da Índia.\n\nBase: python-holidays.", "hin")


# ---------------------------------------------------------------- Festas da Ásia (lote 1: Leste e Sudeste; lote 2: Sul)
# Datas: calendários oficiais de feriados de cada país, via python-holidays. Textos próprios, conferidos na UNESCO
# (Songkran, Naadam, culto aos reis Hùng), no Instituto Nacional da Língua Coreana (Hangeul), no Ministério da Cultura
# coreano (Chuseok), na autoridade de turismo da Tailândia (Loy Krathong) e em imprensa local (Nyepi, Tsagaan Sar).
ASIA_BASE = ("Estas festas seguem calendários lunissolares, de meses lunares acertados ao Sol, ou o Sol sideral, por isso mudam de data no nosso calendário. "
             "A data aqui é a do calendário oficial de feriados do país.")
ASIA = [
    ("KR", "Korean New Year", "Seollal, ano-novo lunar na Coreia",
     "Primeiro dia do ano lunar coreano. Famílias voltam à cidade de origem, fazem o charye, a mesa de oferendas aos antepassados, "
     "e os mais novos se curvam diante dos mais velhos no sebae, recebendo bênçãos e dinheiro. Come-se tteokguk, sopa de bolinho de arroz: "
     "terminar a tigela é ganhar um ano de idade. A data pode cair um dia depois do ano-novo chinês porque a Coreia conta a Lua nova pelo horário de Seul, uma hora à frente de Pequim."),
    ("VN", "Lunar New Year", "Tết Nguyên Đán, ano-novo lunar no Vietnã",
     "Tết Nguyên Đán quer dizer festa do primeiro amanhecer. É a maior festa do Vietnã: limpar a casa, pagar dívidas, visitar os túmulos e receber o ano em família. "
     "Na mesa vai o bánh chưng, bolo quadrado de arroz glutinoso com feijão e porco embrulhado em folha. A lenda conta que o príncipe Lang Liêu o criou "
     "para o rei Hùng: quadrado como a Terra, enquanto o bánh giầy, redondo, é o céu. O Vietnã conta a Lua nova pelo horário de Hanói, uma hora atrás de Pequim, "
     "e em alguns anos o Tết cai num dia diferente do ano-novo chinês."),
    ("MN", "Lunar New Year", "Tsagaan Sar, o mês branco da Mongólia",
     "Tsagaan Sar, o mês branco, abre o ano no calendário mongol, de origem tibetana; por isso às vezes cai um mês longe do ano-novo chinês. "
     "Nos dias antes, as famílias fazem centenas de buuz, bolinhos de carne no vapor. No primeiro dia, vestidos com roupa tradicional, "
     "os mongóis visitam parentes e amigos, dos mais velhos para os mais novos. O branco é a cor do leite, da pureza e do recomeço."),
    ("ID", "Day of Silence", "Nyepi, o dia do silêncio em Bali",
     "Ano-novo do calendário Saka dos hindus de Bali. Na véspera, procissões queimam os ogoh-ogoh, bonecos gigantes de demônios, para limpar a ilha. "
     "Depois vêm 24 horas, das 6h às 6h, sem fogo nem luz, sem trabalho, sem sair de casa e sem diversão. A regra vale também para turistas: "
     "o aeroporto internacional de Bali fecha e as balsas param. Com as luzes apagadas, muita gente vê a Via Láctea pela primeira vez."),
    ("TH", "Songkran Festival", "Songkran: ano-novo da Tailândia, Laos, Camboja e Mianmar",
     "Songkran vem do sânscrito sankranti, a passagem do Sol para um novo signo: aqui, a entrada em Áries no zodíaco sideral, que abre o ano. "
     "Na Tailândia se derrama água nas mãos dos mais velhos e nas imagens de Buda, e a rua vira guerra de água, num dos meses mais quentes do ano. "
     "No mesmo meio de abril o Laos festeja o Pi Mai, o Camboja o Choul Chnam Thmey e Mianmar o Thingyan, todos com água e templos. "
     "A UNESCO inscreveu o Songkran tailandês como patrimônio imaterial em 2023."),
    ("VN", "Hung Kings' Commemoration Day", "Dia dos reis Hùng no Vietnã",
     "No começo do 3º mês lunar, o Vietnã homenageia os reis Hùng, fundadores lendários do primeiro reino. A lenda diz que descendem do dragão Lạc Long Quân "
     "e da fada Âu Cơ, cujo saco de cem ovos deu origem aos povos do país. A cerimônia maior é no templo do monte Nghĩa Lĩnh, em Phú Thọ, "
     "e pede chuva na hora certa, boa colheita e saúde. A UNESCO inscreveu o culto como patrimônio imaterial em 2012."),
    ("MN", "07-11", "Naadam, os três jogos da Mongólia",
     "De 11 a 13 de julho a Mongólia inteira para para os três jogos: luta, corrida de cavalos e arco e flecha, heranças da vida na estepe. "
     "Na corrida, os jóqueis são crianças e as provas atravessam dezenas de quilômetros de estepe; na luta, não há categoria de peso nem limite de tempo. "
     "A data coincide com o aniversário da revolução de 1921. A UNESCO inscreveu o Naadam como patrimônio imaterial em 2010."),
    ("KR", "Chuseok", "Chuseok, a colheita da Lua cheia na Coreia",
     "Chuseok cai no 15º dia do 8º mês lunar, a Lua cheia da colheita. Famílias visitam e limpam os túmulos dos antepassados, fazem o charye "
     "e moldam juntas o songpyeon, bolinho de arroz em forma de meia-lua cozido sobre folhas de pinheiro. À noite as mulheres dançavam o ganggangsullae, "
     "de mãos dadas em roda, patrimônio da UNESCO desde 2009. É a mesma Lua do Meio do Outono chinês."),
    ("KR", "Hangul Day", "Dia do Hangeul, o alfabeto coreano",
     "Lembra o Hunminjeongeum, os sons corretos para instruir o povo: o alfabeto que o rei Sejong criou em 1443 para que gente comum pudesse ler e escrever, "
     "num país que escrevia em caracteres chineses. As letras desenham a posição da boca e da língua ao falar. "
     "O dia 9 de outubro vem do prefácio do texto que explica o alfabeto, concluído em setembro de 1446 no calendário lunar."),
    ("TH", "Loy Krathong", "Loy Krathong, as luzes no rio na Tailândia",
     "Na Lua cheia do 12º mês lunar tailandês, solta-se nos rios e lagos o krathong, barquinho de tronco de bananeira e folhas com vela, incenso e flores, "
     "em gratidão e respeito à água. As maiores festas são no parque histórico de Sukhothai, a antiga capital, e em Chiang Mai, "
     "onde o Yi Peng enche o céu de lanternas. Hoje muitos lugares pedem krathong de material que se desfaz na água."),

    # lote 2: Sul da Ásia (Nepal, Butão, Sri Lanka, Bangladesh). Conferido no Nepal Tourism Board (Dashain, Tihar),
    # no Rubin Museum (Losar), na UNESCO (Mangal Shobhajatra), na ONU (Dia da Língua Materna) e no Sunday Times do Sri Lanka (Poson).
    ("NP", "Gyalpo Lhosar", "Losar, ano-novo tibetano no Nepal e no Butão",
     "Losar vem do tibetano lo, ano, e sar, novo. O Gyalpo Losar, o Losar real, é o dos tibetanos e sherpas e o mais festejado no Nepal; o Butão também para. "
     "Os mosteiros fazem retiros e danças cham para afastar obstáculos, as famílias oferecem agradecimento e pedem perdão pelo ano que passou, "
     "joga-se tsampa, farinha de cevada torrada, para o alto e se trocam as bandeiras de oração. "
     "Não existe um Losar só: tamangs e gurungs têm os seus, em outras datas, porque cada povo do Himalaia faz a conta do calendário tibetano do seu jeito. "
     "O calendário mongol do Tsagaan Sar vem da mesma raiz."),
    ("BD", "Martyrs' Day and International Mother Language Day", "Ekushey: Dia dos Mártires da Língua em Bangladesh",
     "Em 21 de fevereiro de 1952, quando Bangladesh ainda era parte do Paquistão, estudantes da Universidade de Daca protestaram contra a ordem de fazer do urdu a única língua oficial. "
     "A polícia atirou e houve mortos. O movimento venceu: em 1956 o bengali virou língua oficial. "
     "A data, chamada Ekushey, vinte e um em bengali, é lembrada com flores no Shaheed Minar, o monumento aos mártires, e com a canção que pergunta se é possível esquecer o 21 de fevereiro. "
     "Em 1999 Bangladesh levou a UNESCO a criar no mesmo dia o Dia Internacional da Língua Materna, que a ONU reconheceu em 2008."),
    ("LK", "Sinhala and Tamil New Year", "Ano-novo do Sol em Áries no Sul da Ásia",
     "Quando o Sol entra em Áries no zodíaco sideral, metade do Sul da Ásia vira o ano. No Sri Lanka, cingaleses e tâmeis festejam juntos o Aluth Avurudda e o Puthandu, "
     "com horários de bom agouro marcados pelos astrólogos para acender o fogo, cozinhar o arroz de leite e fazer a primeira transação do ano. "
     "Em Bangladesh é o Pohela Boishakh, primeiro dia do mês Boishakh; em Daca, alunos e professores da faculdade de Belas Artes saem com máscaras e carros alegóricos "
     "no Mangal Shobhajatra, criado em 1989 contra o governo militar e inscrito pela UNESCO em 2016. No Nepal começa o ano do calendário Vikram Sambat. "
     "Na véspera, a Tailândia e seus vizinhos já abriram o ano com o Songkran."),
    ("LK", "Poson Full Moon Poya Day", "Poson: a chegada do budismo ao Sri Lanka",
     "Na Lua cheia de Poson, o Sri Lanka lembra o dia em que o monge Mahinda, filho do imperador indiano Ashoka, chegou ao monte de Mihintale, perto de Anuradhapura, no século 3 antes de Cristo. "
     "O rei Devanampiya Tissa caçava ali; Mahinda o testou com enigmas, pregou para ele e o rei se converteu. Com o budismo vieram a escrita de textos, a arte e a arquitetura dos estupas, "
     "e depois a irmã de Mahinda, Sangamitta, trouxe uma muda da árvore sob a qual o Buda se iluminou. "
     "Multidões sobem as escadarias de Mihintale, e pela ilha se montam dansal, barracas que servem comida e bebida de graça."),
    ("NP", "Bijaya Dashami", "Dashain: o dia da tika no Nepal",
     "Dashain é a festa mais longa do Nepal, uns quinze dias. Começa no Ghatasthapana, quando se planta cevada no escuro, dentro de casa, para brotar o jamara amarelo. "
     "No décimo dia, Bijaya Dashami, a vitória da deusa Durga sobre o demônio búfalo Mahishasura, os mais velhos põem na testa dos mais novos a tika, "
     "pasta de arroz, iogurte e vermelhão, com o jamara na orelha e uma bênção. Katmandu esvazia, porque todo mundo volta à terra da família; o céu se enche de pipas e as vilas armam balanços de bambu. "
     "Na Índia, o mesmo dia é o Dussehra."),
    ("NP", "Gai Tihar", "Tihar: as cinco noites de luz do Nepal",
     "Tihar homenageia Yama, o deus da morte, e Lakshmi, a deusa da fartura, em cinco dias. No primeiro se alimentam os corvos, mensageiros de Yama; no segundo, o Kukur Tihar, "
     "os cães, guardas de Yama, ganham guirlanda, tika e comida, e isso vale para os de rua também. No terceiro se honra a vaca e, à noite, Lakshmi: casas cheias de lamparinas, "
     "portas abertas e pegadas desenhadas no chão para a deusa entrar. Depois vêm os bois e, para os newares, o Mha Puja, uma oferenda ao próprio corpo. "
     "No último, o Bhai Tika, as irmãs pintam a tika dos irmãos e pedem a Yama vida longa para eles. A noite de Lakshmi é a mesma do Diwali indiano."),
]


def area_asia(reg):
    """Um evento no primeiro dia de cada festa; "MM-DD" na chave é data fixa (o Naadam, 11 de julho)."""
    out, anos = [], list(range(INI.year, FIM_ANO.year + 1))
    cal = {}
    for pais in {p for p, *_ in ASIA}:
        cls = holidays.country_holidays(pais).__class__
        kw = {"language": "en_US"} if "en_US" in getattr(cls, "supported_languages", ()) else {}
        cal[pais] = holidays.country_holidays(pais, years=anos, categories=getattr(cls, "supported_categories", ("public",)), **kw)

    def tem(nome, chave):
        return chave.lower() in [p.strip().lower() for p in (nome or "").split(";")]

    for pais, chave, titulo, texto in ASIA:
        if chave[:2].isdigit():
            dias_festa = [date(a, int(chave[:2]), int(chave[3:])) for a in anos]
        else:
            h = cal[pais]
            dias_festa = [d for d, nome in sorted(h.items()) if tem(nome, chave) and not tem(h.get(d - timedelta(days=1)), chave)]
        for d in dias_festa:
            if INI <= d <= FIM_ANO:
                out.append(ev(f"asia-{pais.lower()}-{d:%Y%m%d}", titulo, d, dia_todo=True, descricao=
                              f"{texto}\n\n{ASIA_BASE}\n\nBase: calendário oficial de feriados ({pais}), via python-holidays."))
    return out


# ---------------------------------------------------------------- Eventos de tecnologia (Agenda Tech Brasil)
# A lista comunitária Agenda Tech Brasil (github.com/agenda-tech-brasil) traz data, nome, cidade, formato e site de
# cada evento. Usamos só esses fatos, com texto nosso. Presenciais vão para a região do estado; online e híbridos,
# para todo mundo. Quando a lista ainda não tem o ano seguinte, a área fica só com os textos da semana.
ATB_URL = "https://raw.githubusercontent.com/agenda-tech-brasil/agenda-tech-brasil/main/README.md"
MESES_PT = {m: i for i, m in enumerate(["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
                                        "setembro", "outubro", "novembro", "dezembro"], 1)}
_ATB = None


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()).strip("-")


def agenda_tech():
    global _ATB
    if _ATB is None:
        with urllib.request.urlopen(urllib.request.Request(ATB_URL, headers={"User-Agent": "agenda-do-mundo"}), timeout=30) as r:
            _ATB = ler_agenda_tech(r.read().decode("utf-8"))
    return _ATB


def ler_agenda_tech(md):
    linha_re = re.compile(r"^-\s*([\d ,e]+):\s*\[(.+?)\]\((https?://[^)\s]+)\)\s*(?:-\s*_([^_]+?)_)?\s*!\[(presencial|online|híbrido)\]", re.I)
    ano = mes = None
    out = []
    for l in md.splitlines():
        l = l.strip()
        if m := re.match(r"##\s+Eventos em (\d{4})", l):
            ano, mes = int(m.group(1)), None
        elif l.startswith("## "):
            ano = mes = None
        elif l.startswith("### ") and ano:
            mes = MESES_PT.get(l[4:].strip().lower())
        elif ano and mes and (m := linha_re.match(l)):
            dias_ = [int(x) for x in re.findall(r"\d+", m.group(1))]
            try:
                ini, fim = date(ano, mes, dias_[0]), date(ano, mes, max(dias_))
            except ValueError:
                continue
            local_ = (m.group(4) or "").strip()
            uf = local_.rsplit("/", 1)[-1].strip().upper() if "/" in local_ else ""
            url = urllib.parse.urlsplit(m.group(3))
            out.append({"inicio": ini, "fim": fim, "nome": m.group(2).strip(), "url": f"{url.scheme}://{url.netloc}{url.path}",
                        "local": local_, "uf": uf, "modo": m.group(5).lower()})
    return out


def area_tecnologia(reg):
    uf_macro = {r["uf"]: r["macro"] for r in CFG["regioes"] if r.get("uf")}
    out = []
    for x in agenda_tech():
        if not (INI <= x["fim"] and x["inicio"] <= FIM_ANO):
            continue
        aberto = x["modo"] in ("online", "híbrido")
        if reg["id"] != "brasil" and not aberto and uf_macro.get(x["uf"]) != reg["id"]:
            continue
        onde = {"online": "online", "híbrido": f"em {x['local']} e online"}.get(x["modo"], f"em {x['local']}" if x["local"] else "presencial")
        titulo = f"{x['nome']} ({x['local'] or 'online'})" if x["modo"] != "online" else f"{x['nome']} (online)"
        dias_txt = f"de {x['inicio']:%d/%m} a {x['fim']:%d/%m}" if x["fim"] != x["inicio"] else f"em {x['inicio']:%d/%m}"
        e = ev(f"atb-{x['inicio']:%Y%m%d}-{slug(x['nome'])[:40]}", titulo, x["inicio"], dia_todo=True, descricao=
               f"Evento de tecnologia {onde}, {dias_txt}. Programação, preço e inscrição no site do evento: {x['url']}\n\n"
               "Base: lista comunitária Agenda Tech Brasil, conferida a cada geração.")
        e["fim"] = (x["fim"] + timedelta(days=1)).isoformat()
        out.append(e)
    return out


# ---------------------------------------------------------------- Védico e Ayurveda
NAKSHATRAS = ["Ashvini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra", "Punarvasu", "Pushya", "Ashlesha", "Magha",
              "Purva Phalguni", "Uttara Phalguni", "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha", "Jyeshtha", "Mula",
              "Purva Ashadha", "Uttara Ashadha", "Shravana", "Dhanishta", "Shatabhisha", "Purva Bhadrapada", "Uttara Bhadrapada", "Revati"]
TITHIS = ["Pratipada", "Dvitiya", "Tritiya", "Chaturthi", "Panchami", "Shashthi", "Saptami", "Ashtami", "Navami", "Dashami",
          "Ekadashi", "Dvadashi", "Trayodashi", "Chaturdashi"]
RASHIS = ["Mesha (Áries)", "Vrishabha (Touro)", "Mithuna (Gêmeos)", "Karka (Câncer)", "Simha (Leão)", "Kanya (Virgem)",
          "Tula (Libra)", "Vrischika (Escorpião)", "Dhanu (Sagitário)", "Makara (Capricórnio)", "Kumbha (Aquário)", "Meena (Peixes)"]
RITUS = {9: "Shishira", 11: "Vasanta", 1: "Grishma", 3: "Varsha", 5: "Sharad", 7: "Hemanta"}  # rashi de entrada -> ritu
RITU_TXT = {"Shishira": "fim do inverno indiano, frio e seco", "Vasanta": "primavera indiana", "Grishma": "verão quente e seco da Índia",
            "Varsha": "monção, a estação das chuvas na Índia", "Sharad": "outono indiano, depois das chuvas", "Hemanta": "começo do inverno indiano"}


def ayanamsa(t):
    """Lahiri, aproximação linear: 23,853° em 2000 + 50,29\" por ano."""
    anos = (ephem.Date(t).datetime() - datetime(2000, 1, 1)).days / 365.25
    return 23.853 + anos * 50.29 / 3600


def lon_lua(t):
    m = ephem.Moon(); m.compute(ephem.Date(t))
    return math.degrees(ephem.Ecliptic(m, epoch=ephem.Date(t)).lon)


def tithi(t):
    return int(((lon_lua(t) - lon_sol(t)) % 360) // 12) + 1  # 1..30


def nome_tithi(n):
    if n == 15:
        return "Purnima (Lua cheia)"
    if n == 30:
        return "Amavasya (Lua nova)"
    return ("Shukla " if n < 15 else "Krishna ") + TITHIS[(n - 1) % 15]


def nascer(reg, d):
    o = observador(reg, "-0:34")
    o.date = meio_dia_utc(d) - timedelta(hours=12)
    return o.next_rising(ephem.Sun())


def fim_tithi(t):
    """Instante em que termina o tithi vigente em t (busca por bisseção, passos de 1 hora)."""
    t0, k = float(t), tithi(t)
    a = t0
    while tithi(a + 1 / 24) == k and a < t0 + 1.6:
        a += 1 / 24
    b = a + 1 / 24
    for _ in range(20):
        m = (a + b) / 2
        a, b = (m, b) if tithi(m) == k else (a, m)
    return ephem.Date(b)


def panchang_dia(reg, d, n, tt, nk):
    q = local(n)
    fim = local(fim_tithi(n))
    o = observador(reg); o.date = n
    lua = ephem.Moon(); lua.compute(o)
    km = lua.earth_distance * 149597870.7
    perto = " Está perto do perigeu, o ponto da órbita mais próximo da Terra: aparece um pouco maior e as marés ficam mais fortes." if km < 362000 else \
            (" Está perto do apogeu, o ponto mais distante: aparece um pouco menor." if km > 404000 else "")
    o.date = meio_dia_utc(d) - timedelta(hours=12)
    try:
        nl, pl = local(o.next_rising(ephem.Moon())), local(o.next_setting(ephem.Moon()))
        horas = f"Em {reg['nome']} a Lua nasce às {hm(nl)} e se põe às {hm(pl)}{' do dia seguinte' if pl.date() > d else ''}."
    except (ephem.AlwaysUpError, ephem.NeverUpError):
        horas = ""
    quando = f"às {hm(fim)}" + ("" if fim.date() == d else f" de {fim:%d/%m}")
    return (f"No nascer do sol ({hm(q)}) vale {nome_tithi(tt)}, que termina {quando}. A Lua está no nakshatra {nk} ({ESTRELA.get(nk, 'estrelas dessa faixa do céu')}), "
            f"{lua.phase:.0f}% iluminada e a {br(km / 1000, 0)} mil km da Terra.{perto}\n{horas}\n\n")


def area_vedico(reg):
    out, ant = [], None
    for d in [INI - timedelta(days=1)] + list(dias()):
        n = nascer(reg, d)
        tt = tithi(n)
        if d >= INI:
            nk = NAKSHATRAS[int(((lon_lua(n) - ayanamsa(n)) % 360) // (360 / 27))]
            q = local(n)
            out.append(ev(f"ved-dia-{d:%Y%m%d}", f"{nome_tithi(tt)} · {nk}", d, dia_todo=True, descricao=
                          panchang_dia(reg, d, n, tt, nk) +
                          "Base: posições do Sol e da Lua calculadas com PyEphem; zodíaco sideral com ayanamsa de Lahiri aproximado."))
            for alvo, lado in ((11, "Shukla"), (26, "Krishna")):
                if tt == alvo and ant != alvo or (ant is not None and ant < alvo < tt and tt - ant < 3):
                    out.append(ev(f"ved-ekadashi-{d:%Y%m%d}", f"Ekadashi ({lado})", q, q + timedelta(minutes=30), descricao=
                                  f"O jejum vai do nascer do sol de hoje, às {hm(q)} aqui, ao nascer do sol de amanhã.\n"
                                  "Décimo primeiro dia de cada metade do mês lunar, dia de jejum para muitos hindus, sobretudo devotos de Vishnu: "
                                  "a tradição evita grãos e feijões e reserva o dia para oração e quietude. Acontece duas vezes por mês.\n\n"
                                  "A ciência estudou o jejum intermitente em geral, com efeitos sobre a sensibilidade à insulina descritos em ensaios clínicos; "
                                  "não há estudo que ligue a fase da Lua a esses efeitos.\n\nBase: tithi no nascer do sol calculado com PyEphem."))
        ant = tt
    for t, k in cruzamentos(30, desloc=ayanamsa(datetime.combine(HOJE, datetime.min.time()))):
        q = local(t)
        ritu = RITUS.get(k)
        txt = f"O Sol entra em {RASHIS[k]} no zodíaco sideral, a Sankranti do mês. "
        if ritu:
            txt += f"Começa também o ritu {ritu}, {RITU_TXT[ritu]}, uma das seis estações do Ayurveda. "
        out.append(ev(f"ved-sankranti-{q:%Y%m%d}", f"Sankranti: Sol em {RASHIS[k].split(' ')[0]}", q, q + timedelta(minutes=30), descricao=
                      txt + "O zodíaco sideral é medido pelas estrelas fixas; o tropical, usado no Ocidente, pelos equinócios. "
                      "Hoje os dois estão cerca de 24° defasados por causa da precessão do eixo da Terra.\n"
                      f"Momento exato: {q:%d/%m} às {hm(q)}.\n\nBase: PyEphem, ayanamsa de Lahiri aproximado."))
    return out


def area_ayurveda(reg):
    out = []
    for d in dias():
        try:
            n = local(nascer(reg, d))
        except (ephem.AlwaysUpError, ephem.NeverUpError):
            continue
        ini = n - timedelta(minutes=96)
        try:
            ontem = local(nascer(reg, d - timedelta(days=1))) - timedelta(minutes=96) + timedelta(days=1)
            dm = (ini - ontem).total_seconds() / 60
            desloc = f", {br(abs(dm), 1)} min {'mais cedo' if dm < 0 else 'mais tarde'} que ontem" if abs(dm) >= 0.05 else ", no mesmo minuto de ontem"
        except (ephem.AlwaysUpError, ephem.NeverUpError):
            desloc = ""
        t_ini = ephem.Date(ini.astimezone(timezone.utc))
        o = observador(reg); o.date = t_ini
        sol = ephem.Sun(); sol.compute(o)
        alt = math.degrees(sol.alt)
        fase = "noite fechada" if alt < -18 else ("crepúsculo astronômico, o céu mal começa a clarear no leste" if alt < -12 else "crepúsculo náutico, o horizonte leste já clareia")
        out.append(ev(f"ayu-brahma-{d:%Y%m%d}", "Brahma muhurta", ini, ini + timedelta(minutes=48), descricao=
                      f"Das {hm(ini)} às {hm(ini + timedelta(minutes=48))}, 96 minutos antes do nascer do sol ({hm(n)}){desloc}.\n"
                      f"O Sol está {abs(alt):.0f}° abaixo do horizonte: {fase}. No céu, {ceu_no_instante(reg, t_ini)}.\n\n"
                      "Base: nascer do sol e posições calculados com PyEphem; horário tradicional do Ashtanga Hridaya."))
        if d.weekday() == 0:
            t6 = datetime(d.year, d.month, d.day, 6, tzinfo=TZ)
            out.append(ev(f"ayu-doshas-{d:%Y%m%d}", "Os doshas ao longo do dia", t6, t6 + timedelta(minutes=15), descricao=
                          "O Brahma muhurta, que aparece todo dia nesta agenda, é 'a hora de Brahma': os 48 minutos que começam 96 minutos antes do nascer do sol, "
                          "que o Ayurveda e o yoga reservam para meditação, estudo e pranayama. Um muhurta é a trigésima parte do dia. A fisiologia mede nessa faixa o começo da subida do cortisol, "
                          "que prepara o corpo para acordar; a hora exata não foi testada contra outras.\n\n"
                          "Para o Ayurveda, três forças regem o corpo e também as horas do dia: Kapha (terra e água, estabilidade) das 6h às 10h, "
                          "Pitta (fogo, digestão e foco) das 10h às 14h e Vata (ar, movimento e criatividade) das 14h às 18h; o ciclo se repete à noite. "
                          "Daí a recomendação tradicional de fazer a refeição principal perto do meio-dia, quando Pitta, o fogo digestivo, está no auge.\n\n"
                          "A cronobiologia confirma que digestão, temperatura do corpo e atenção variam ao longo do dia de forma previsível; "
                          "estudos de refeição em horário restrito indicam melhor resposta à glicose em refeições mais cedo. Os doshas em si não têm equivalente medido.\n\n"
                          "Base: Ashtanga Hridaya (Sutrasthana); Jakubowicz e colegas, Obesity (2013), sobre horário das refeições."))
    for d in (date(a, 6, 21) for a in range(INI.year, FIM_ANO.year + 1)):
        if INI <= d <= FIM_ANO:
            out.append(ev(f"ayu-yoga-{d:%Y}", "Dia Internacional do Yoga", d, dia_todo=True, descricao=
                          "Instituído pela ONU em 2014, a pedido da Índia, na data do solstício de junho.\n\nBase: Resolução 69/131 da Assembleia Geral da ONU."))
    return out


# ---------------------------------------------------------------- Saúde pública
# ---------------------------------------------------------------- Jyotish (trânsitos védicos)
GRAHAS = [("Budha", "Mercúrio", ephem.Mercury, "Budha vem de budh, despertar, conhecer: na tradição é o graha do intelecto, da fala e do comércio."),
          ("Shukra", "Vênus", ephem.Venus, "Shukra quer dizer brilhante, claro: na tradição é o graha do prazer, da arte e das relações."),
          ("Mangala", "Marte", ephem.Mars, "Mangala quer dizer auspicioso, um nome que suaviza o graha da força, da coragem e do conflito."),
          ("Guru", "Júpiter", ephem.Jupiter, "Guru quer dizer pesado, venerável, e daí mestre: na tradição é o graha da sabedoria e da expansão."),
          ("Shani", "Saturno", ephem.Saturn, "Shani vem de shanaishchara, o que anda devagar: na tradição é o graha da disciplina, do esforço e do tempo.")]
JYO_BASE = ("\n\nNo Jyotish (de jyotis, luz, astro), a astrologia védica, os grahas (de grah, agarrar: os que agarram a vida) passam pelos 12 rashis, "
            "os signos siderais, contados a partir das estrelas fixas. O zodíaco ocidental é contado a partir do equinócio e hoje está cerca de 24° à frente, "
            "por isso o mesmo planeta costuma estar um signo atrás no mapa védico. Os astrólogos leem cada trânsito (gochara) a partir do signo da Lua de cada pessoa.\n\n"
            "O que a ciência diz: testes controlados, como o de Narlikar com 27 astrólogos indianos (Current Science, 2009), não encontraram acerto acima do acaso. "
            "O valor que fica é o de calendário: saber onde cada planeta está no céu.")


def lon_sid(corpo, t):
    corpo.compute(ephem.Date(t))
    return (math.degrees(ephem.Ecliptic(corpo, epoch=ephem.Date(t)).lon) - ayanamsa(t)) % 360


def rahu_sid(t):
    """Nodo lunar ascendente médio (Meeus), no zodíaco sideral."""
    T = (ephem.julian_date(ephem.Date(t)) - 2451545.0) / 36525
    return (125.0445479 - 1934.1362891 * T + 0.0020754 * T * T - ayanamsa(t)) % 360


def _bissecao(f, a, b, n=30):
    """f(a) e f(b) com sinais diferentes (como booleanos): devolve o instante da troca."""
    fa = f(a)
    for _ in range(n):
        m = (a + b) / 2
        if f(m) == fa:
            a = m
        else:
            b = m
    return ephem.Date(b)


def area_jyotish(reg):
    out = []
    t0, fim = float(ephem.Date(datetime.combine(INI, datetime.min.time()))), float(ephem.Date(datetime.combine(FIM_ANO, datetime.min.time())))
    for nome, pt, cls, sentido in GRAHAS:
        corpo = cls()
        lam = lambda t: lon_sid(corpo, t)
        def anda(t):  # True quando o planeta avança no zodíaco
            return ((lam(t + 0.01) - lam(t - 0.01) + 180) % 360 - 180) > 0
        t, l_ant, a_ant, estacoes = t0, lam(t0), anda(t0), []
        while t < fim:
            t2 = t + 0.5
            l2, a2 = lam(t2), anda(t2)
            if int(l2 // 30) != int(l_ant // 30):
                k_ant = int(l_ant // 30)
                q_t = _bissecao(lambda x: int(lam(x) // 30) == k_ant, t, t2)
                k = int(lam(q_t + 1e-4) // 30)
                q = local(q_t)
                volta = not a2
                out.append(ev(f"jyo-{pt[:3].lower()}-{q:%Y%m%d%H%M}", f"{nome} ({pt}) {'volta para' if volta else 'entra em'} {RASHIS[k]}", q, q + timedelta(minutes=30), descricao=
                              f"{pt}, que no Jyotish se chama {nome}, {'recua, em movimento retrógrado, e volta' if volta else 'passa'} para o rashi {RASHIS[k]}. "
                              f"{sentido}\nMomento exato: {q:%d/%m/%Y} às {hm(q)}." + JYO_BASE +
                              "\n\nBase: posição do planeta calculada com PyEphem; zodíaco sideral com ayanamsa de Lahiri aproximado."))
            if a2 != a_ant:
                q_t = _bissecao(anda, t, t2)
                q = local(q_t)
                if a2:
                    tit, txt = f"{nome} ({pt}) volta a andar direto (margi)", "Margi, de marga, caminho: o planeta retoma o sentido normal diante das estrelas."
                else:
                    tit, txt = f"{nome} ({pt}) fica retrógrado (vakri)", "Vakri quer dizer curvo, torto: o planeta parece parar e andar para trás diante das estrelas por algumas semanas. Na tradição, um graha vakri age de modo mais intenso e voltado para dentro."
                if estacoes and float(q_t) - float(estacoes[-1][0]) < 5:  # oscilação numérica perto da parada: as duas trocas se anulam
                    out.remove(estacoes.pop()[1])
                    t, l_ant, a_ant = t2, l2, a2
                    continue
                out.append(ev(f"jyo-est-{pt[:3].lower()}-{q:%Y%m%d}", tit, q, q + timedelta(minutes=30), descricao=
                              f"{txt}\nMomento exato: {q:%d/%m/%Y} às {hm(q)}, em {RASHIS[int(lam(q_t) // 30)]}.\n\n"
                              "O que acontece no céu: a Terra e o planeta giram em volta do Sol com velocidades diferentes. Quando um ultrapassa o outro, "
                              "o planeta parece recuar diante das estrelas, como um carro mais lento visto de outro que o ultrapassa. O planeta nunca anda para trás de verdade." + JYO_BASE +
                              "\n\nBase: posição do planeta calculada com PyEphem; zodíaco sideral com ayanamsa de Lahiri aproximado."))
                estacoes.append((q_t, out[-1]))
            t, l_ant, a_ant = t2, l2, a2
    t, k_ant = t0, int(rahu_sid(t0) // 30)
    while t < fim:
        t2 = t + 1
        if int(rahu_sid(t2) // 30) != k_ant:
            q_t = _bissecao(lambda x: int(rahu_sid(x) // 30) == k_ant, t, t2)
            k = int(rahu_sid(q_t + 1e-4) // 30)
            q = local(q_t)
            out.append(ev(f"jyo-rahu-{q:%Y%m%d}", f"Rahu entra em {RASHIS[k]} e Ketu em {RASHIS[(k + 6) % 12]}", q, q + timedelta(minutes=30), descricao=
                          "Rahu e Ketu não são astros: são os dois pontos onde a órbita da Lua cruza o caminho do Sol, os nodos lunares. "
                          "Eclipses só acontecem quando Sol e Lua estão perto deles, e daí vem o mito: Rahu é a cabeça de um asura que bebeu o néctar da imortalidade, "
                          "teve a cabeça cortada por Vishnu e, desde então, persegue e engole o Sol e a Lua; Ketu é o corpo. "
                          "Os nodos andam para trás e trocam de rashi a cada cerca de um ano e meio, fechando a volta em 18,6 anos.\n"
                          f"Momento: {q:%d/%m/%Y} (nodo médio, o mais usado nos mapas)." + JYO_BASE +
                          "\n\nBase: fórmula do nodo médio da Lua (Meeus); zodíaco sideral com ayanamsa de Lahiri aproximado."))
            k_ant = k
        t = t2
    return out


# ---------------------------------------------------------------- Roda do Ano
RODA = [  # na ordem do hemisfério norte, a partir do equinócio de março (Sol em 0°, depois a cada 45°)
    ("Ostara", "equinócio da primavera", "Nome tirado de Eostre, deusa anglo-saxã da primavera citada pelo monge Beda no século VIII, a mesma raiz da palavra inglesa Easter (Páscoa). Ovos e lebres são símbolos de fertilidade."),
    ("Beltane", "começo do verão", "Uma das quatro festas do fogo dos celtas irlandeses: o gado passava entre duas fogueiras para ser protegido antes de ir aos pastos de verão. O nome é discutido, talvez fogo brilhante."),
    ("Litha", "solstício de verão", "Nome tirado do mês anglo-saxão do meio do verão, citado por Beda. Fogueiras no dia mais longo do ano, como nas festas de São João europeias."),
    ("Lughnasadh", "começo da colheita", "A assembleia de Lugh, deus irlandês: festa do primeiro trigo, com jogos, feiras e casamentos. Uma das quatro festas do fogo celtas."),
    ("Mabon", "equinócio de outono", "A festa da colheita completa e do agradecimento. O nome é o mais recente da roda: foi dado nos anos 1970, a partir de uma figura da mitologia galesa."),
    ("Samhain", "começo do inverno e do ano celta", "O fim das colheitas e a noite em que, para os irlandeses, o mundo dos mortos ficava perto do nosso. É a raiz do Halloween. Uma das quatro festas do fogo celtas."),
    ("Yule", "solstício de inverno", "De Jól, a festa germânica e nórdica do meio do inverno: a noite mais longa e a volta da luz. Daí vêm o tronco de Natal e várias tradições natalinas do norte da Europa."),
    ("Imbolc", "começo da primavera", "Festa irlandesa de Brigid, deusa e depois santa do fogo, da poesia e das fontes. O nome é discutido, talvez no ventre, pelas ovelhas prenhes. Uma das quatro festas do fogo celtas."),
]


def area_rodadoano(reg):
    out = []
    sul = reg.get("lat", -1) < 0
    for t, k in cruzamentos(45, ate=FIM_ANO):
        nome, marco, texto = RODA[(k + 4) % 8 if sul else k]
        q = local(t)
        astro = "solstício ou equinócio" if k % 2 == 0 else "ponto do meio entre um solstício e um equinócio, quando a tradição marca o dia 1º do mês"
        out.append(ev(f"roda-{q:%Y%m%d}", f"{nome} ({marco})", q, q + timedelta(minutes=30), descricao=
                      f"{texto}\nMomento astronômico: {q:%d/%m/%Y} às {hm(q)} ({astro}).\n"
                      + ("No hemisfério sul a maioria dos grupos neopagãos inverte a roda para seguir as estações daqui, e é essa a versão mostrada.\n" if sul else "")
                      + "\nA Roda do Ano junta as quatro festas do fogo celtas, citadas em textos irlandeses medievais, com solstícios e equinócios de origem germânica. "
                      "Essa roda de oito festas foi montada no Reino Unido nos anos 1950 pela Wicca e pelo druidismo moderno. "
                      "Historiadores como Ronald Hutton mostram que boa parte é reconstrução moderna, não uma tradição contínua.\n\nBase: longitude do Sol calculada com PyEphem."))
    return out


# ---------------------------------------------------------------- Calendário maia
TZOLKIN = [("Imix", "crocodilo, a terra"), ("Ik'", "vento, sopro"), ("Ak'b'al", "noite, escuridão"), ("K'an", "semente, milho maduro"),
           ("Chikchan", "serpente"), ("Kimi", "morte"), ("Manik'", "veado"), ("Lamat", "estrela, Vênus"), ("Muluk", "água, chuva"),
           ("Ok", "cão"), ("Chuwen", "macaco, o artesão"), ("Eb'", "estrada, dente"), ("B'en", "junco, milho verde"), ("Ix", "onça"),
           ("Men", "águia"), ("Kib'", "cera, vela"), ("Kab'an", "terra, terremoto"), ("Etz'nab'", "pederneira, sílex"), ("Kawak", "tempestade"),
           ("Ajaw", "senhor, sol")]
HAAB = ["Pop", "Wo'", "Sip", "Sotz'", "Sek", "Xul", "Yaxk'in", "Mol", "Ch'en", "Yax", "Sak'", "Keh", "Mak", "K'ank'in", "Muwan", "Pax", "K'ayab'", "Kumk'u", "Wayeb'"]
GMT = 584283  # correlação Goodman-Martinez-Thompson: dia juliano de 0.0.0.0.0 (4 Ajaw 8 Kumk'u)


def maia(d):
    n = d.toordinal() + 1721425 - GMT
    num, nome = (3 + n) % 13 + 1, (19 + n) % 20
    h = (348 + n) % 365
    conta = ".".join(str(x) for x in (n // 144000, n // 7200 % 20, n // 360 % 20, n // 20 % 18, n % 20))
    return num, nome, h % 20, h // 20, conta


def area_maia(reg):
    out = []
    for d in dias():
        num, nome, hd, hm_, conta = maia(d)
        extra = ""
        if hm_ == 18:
            extra = f"Dia {hd + 1} do Wayeb', os cinco dias sem nome que fecham o ano: tempo perigoso, de ficar em casa e não começar nada.\n"
        elif hm_ == 0 and hd == 0:
            extra = "Primeiro dia do ano Haab'.\n"
        if num == 1 and nome == 0:
            extra += "Recomeça o Tzolk'in: o ciclo de 260 dias volta ao primeiro dia.\n"
        out.append(ev(f"maia-{d:%Y%m%d}", f"{num} {TZOLKIN[nome][0]} · {hd} {HAAB[hm_]}", d, dia_todo=True, descricao=
                      f"{extra}Tzolk'in: {num} {TZOLKIN[nome][0]} ({TZOLKIN[nome][1]}). Haab': {hd} {HAAB[hm_]}. Conta Longa: {conta}.\n\n"
                      "O Tzolk'in, a contagem de 260 dias, junta 13 números com 20 nomes de dia e ainda guia os aj q'ij, os guardiões do dia maias da Guatemala. "
                      "O Haab' tem 18 meses de 20 dias mais os 5 do Wayeb'. Os dois giram juntos e só repetem a mesma combinação a cada 52 anos, a Roda Calendárica. "
                      "A Conta Longa soma os dias desde 11 de agosto de 3114 a.C.; em 21/12/2012 ela fechou o 13º b'ak'tun, lido por muitos como fim do mundo, "
                      "mas para os maias era só a virada de um ciclo.\n\n"
                      "Os significados dos nomes são os mais citados, em maia iucateque, e variam entre povos e estudiosos. "
                      "A ligação com o nosso calendário é a correlação GMT, a mais aceita; a outra mais usada desloca tudo em dois dias.\n\nBase: cálculo aritmético."))
    d = INI
    while d <= FIM_ANO:
        num, nome, *_ = maia(d)
        if num == 8 and nome == 10:  # 8 Chuwen, em k'iche' Wajxaqib' B'atz'
            out.append(ev(f"maia-8batz-{d:%Y%m%d}", "Wajxaqib' B'atz': ano-novo do calendário sagrado maia", d, dia_todo=True, descricao=
                          "Wajxaqib' B'atz' quer dizer 8 B'atz' em k'iche'. B'atz' é o mesmo dia que os maias iucatecos chamam Chuwen, o macaco artesão, "
                          "e o nome vem de fio: o dia fala do destino e da continuidade com o passado. Nas terras altas da Guatemala, os aj q'ij, os guardiões do dia, "
                          "celebram nesta data o começo de um novo ciclo de 260 dias, e novos guardiões são iniciados. "
                          "No Popol Vuh, o livro sagrado k'iche' registrado no século 16, os irmãos Jun B'atz' e Jun Chowen, mestres das artes, viram macacos. "
                          "Volta a cada 260 dias, então cai em meses diferentes a cada ano.\n\n"
                          "Base: cálculo aritmético pela correlação GMT; sobre o dia B'atz', o Museu Nacional do Índio Americano (Smithsonian)."))
        d += timedelta(days=1)
    return out


# ---------------------------------------------------------------- Calendário persa
TEERA = timezone(timedelta(hours=3, minutes=30))


def nowruz(ano):
    """Instante do equinócio de março e o dia do Nowruz (equinócio antes do meio-dia em Teerã: no mesmo dia; depois: no dia seguinte)."""
    t = ephem.next_vernal_equinox(ephem.Date(f"{ano}/1/1"))
    q = ephem.Date(t).datetime().replace(tzinfo=timezone.utc).astimezone(TEERA)
    return t, q.date() + timedelta(days=0 if q.hour < 12 else 1)


def area_persa(reg):
    out = []
    for ano in range(INI.year - 1, FIM_ANO.year + 1):
        t, d0 = nowruz(ano)
        q = local(t)
        sh = ano - 621
        fim_ano_ant = d0 - timedelta(days=1)
        quarta = fim_ano_ant - timedelta(days=(fim_ano_ant.weekday() - 2) % 7)
        marcos = [
            (quarta - timedelta(days=1), "Chaharshanbe Suri (noite de fogueiras)",
             "Na noite de terça para a última quarta-feira do ano (chahar-shanbe), as pessoas pulam fogueiras pedindo que o fogo leve a palidez e o doente e devolva vigor. "
             "Costume de raiz zoroastriana, em que o fogo é sagrado."),
            (d0 + timedelta(days=12), "Sizdah Be-dar (13º dia do ano)",
             "Sizdah be-dar quer dizer o treze porta afora: no 13º dia do ano as famílias passam o dia no campo e jogam na água o broto (sabzeh) da mesa do Nowruz, "
             "levando embora o azar do ano."),
            (d0 + timedelta(days=105), "Tirgan (festa da água)",
             "No dia 13 do mês de Tir, festa antiga ligada a Tishtrya, a estrela Sirius, que na mitologia persa traz a chuva. Joga-se água uns nos outros e amarram-se fitas coloridas no pulso."),
            (d0 + timedelta(days=201), "Mehregan (festa de Mehr)",
             "No dia 16 do mês de Mehr, festa de outono dedicada a Mithra, deus da amizade, dos pactos e da luz. Era a segunda maior festa do Irã antigo, depois do Nowruz."),
            (d0 + timedelta(days=275), "Shab-e Yalda (noite mais longa do ano)",
             "Yalda vem do siríaco e quer dizer nascimento: a noite mais longa do ano no hemisfério norte, depois da qual a luz volta a crescer. "
             "As famílias ficam acordadas comendo romã e melancia e lendo poemas de Hafez como oráculo (fal-e Hafez)."),
        ]
        if INI <= q.date() <= FIM_ANO:
            out.append(ev(f"persa-nowruz-{ano}", f"Nowruz: ano-novo persa {sh}", q, q + timedelta(minutes=30), descricao=
                          f"Nowruz quer dizer novo dia (no, novo; ruz, dia). O ano {sh} do calendário persa começa no instante exato do equinócio de março: "
                          f"{q:%d/%m/%Y} às {hm(q)} (horário daqui); no Irã, o primeiro dia é {d0:%d/%m}. "
                          "As famílias montam a haft-sin, a mesa com sete coisas que começam com a letra s em persa, como broto, maçã e alho. "
                          "Festa de raiz zoroastriana com mais de 3 mil anos, celebrada no Irã, no Afeganistão, na Ásia Central e pelos curdos; patrimônio imaterial da UNESCO desde 2009.\n\n"
                          "O calendário persa, oficial no Irã e no Afeganistão, é o único em uso que começa o ano por observação astronômica, por isso não precisa de regra de ano bissexto fixa.\n\n"
                          "Base: equinócio calculado com PyEphem; regra do meio-dia de Teerã."))
        for d, titulo, texto in marcos:
            if INI <= d <= FIM_ANO:
                out.append(ev(f"persa-{d:%Y%m%d}", titulo, d, dia_todo=True, descricao=
                              f"{texto}\n\nData contada a partir do Nowruz do ano {sh} do calendário persa ({d0:%d/%m/%Y}).\n\nBase: equinócio calculado com PyEphem e meses do calendário persa."))
    return out


# ---------------------------------------------------------------- Micro-estações japonesas
KO = [("Harukaze kōri o toku", "o vento da primavera derrete o gelo"), ("Kōō kenkan su", "os rouxinóis começam a cantar nas montanhas"),
      ("Uo kōri o izuru", "os peixes sobem pelo gelo"), ("Tsuchi no shō uruoi okoru", "a chuva amolece a terra"),
      ("Kasumi hajimete tanabiku", "a névoa começa a se espalhar"), ("Sōmoku mebae izuru", "as plantas brotam"),
      ("Sugomori mushito o hiraku", "os insetos saem da hibernação"), ("Momo hajimete saku", "os primeiros pessegueiros florescem"),
      ("Namushi chō to naru", "as lagartas viram borboletas"), ("Suzume hajimete sukū", "os pardais começam a fazer ninho"),
      ("Sakura hajimete saku", "as primeiras cerejeiras florescem"), ("Kaminari sunawachi koe o hassu", "trovões distantes"),
      ("Tsubame kitaru", "as andorinhas voltam"), ("Kōgan kaeru", "os gansos selvagens voam para o norte"),
      ("Niji hajimete arawaru", "os primeiros arco-íris"), ("Ashi hajimete shōzu", "os primeiros juncos brotam"),
      ("Shimo yamite nae izuru", "acaba a geada e as mudas de arroz crescem"), ("Botan hana saku", "as peônias florescem"),
      ("Kawazu hajimete naku", "os sapos começam a coaxar"), ("Mimizu izuru", "as minhocas sobem à superfície"),
      ("Takenoko shōzu", "os brotos de bambu aparecem"), ("Kaiko okite kuwa o hamu", "os bichos-da-seda começam a comer amoreira"),
      ("Benibana sakau", "o cártamo floresce"), ("Mugi no toki itaru", "o trigo amadurece e é colhido"),
      ("Kamakiri shōzu", "os louva-a-deus nascem"), ("Kusaretaru kusa hotaru to naru", "a grama apodrecida vira vaga-lume"),
      ("Ume no mi kibamu", "as ameixas amarelam"), ("Natsukarekusa karuru", "a erva prunela murcha"),
      ("Ayame hana saku", "os íris florescem"), ("Hange shōzu", "a erva hange brota"),
      ("Atsukaze itaru", "chegam os ventos quentes"), ("Hasu hajimete hiraku", "os primeiros lótus abrem"),
      ("Taka sunawachi waza o narau", "os falcões aprendem a voar"), ("Kiri hajimete hana o musubu", "as paulównias dão frutos"),
      ("Tsuchi uruōte mushi atsushi", "terra úmida, ar abafado"), ("Taiu tokidoki furu", "chuvas fortes de vez em quando"),
      ("Suzukaze itaru", "chegam os ventos frescos"), ("Higurashi naku", "as cigarras da tarde cantam"),
      ("Fukaki kiri matō", "desce uma névoa espessa"), ("Wata no hana shibe hiraku", "as flores do algodão abrem"),
      ("Tenchi hajimete samushi", "o calor começa a ceder"), ("Kokumono sunawachi minoru", "o arroz amadurece"),
      ("Kusa no tsuyu shiroshi", "o orvalho brilha branco na grama"), ("Sekirei naku", "as alvéolas cantam"),
      ("Tsubame saru", "as andorinhas partem"), ("Kaminari sunawachi koe o osamu", "os trovões param"),
      ("Mushi kakurete to o fusagu", "os insetos se enterram e fecham a porta"), ("Mizu hajimete karuru", "os campos de arroz são drenados"),
      ("Kōgan kitaru", "os gansos selvagens voltam"), ("Kiku no hana hiraku", "os crisântemos florescem"),
      ("Kirigirisu to ni ari", "os grilos cantam junto à porta"), ("Shimo hajimete furu", "a primeira geada"),
      ("Kosame tokidoki furu", "chuvas leves de vez em quando"), ("Momiji tsuta kibamu", "bordos e heras amarelam"),
      ("Tsubaki hajimete hiraku", "as camélias florescem"), ("Chi hajimete kōru", "a terra começa a congelar"),
      ("Kinsenka saku", "os narcisos florescem"), ("Niji kakurete miezu", "os arco-íris se escondem"),
      ("Kitakaze konoha o harau", "o vento norte arranca as folhas"), ("Tachibana hajimete kibamu", "as folhas da tangerineira tachibana amarelam"),
      ("Sora samuku fuyu to naru", "o frio se instala, começa o inverno"), ("Kuma ana ni komoru", "os ursos se recolhem para hibernar"),
      ("Sake no uo muragaru", "os salmões se juntam e sobem os rios"), ("Natsukarekusa shōzu", "a erva prunela brota"),
      ("Sawashika no tsuno otsuru", "os cervos perdem os chifres"), ("Yuki watarite mugi nobiru", "o trigo brota sob a neve"),
      ("Seri sunawachi sakau", "o agrião-japonês viceja"), ("Shimizu atataka o fukumu", "as fontes degelam"),
      ("Kiji hajimete naku", "os faisões começam a cantar"), ("Fuki no hana saku", "o petasites solta botões"),
      ("Sawamizu kōri tsumeru", "o gelo engrossa nos riachos"), ("Niwatori hajimete toya ni tsuku", "as galinhas começam a botar")]


def area_japones(reg):
    out = []
    for t, k in cruzamentos(5, ate=FIM_ANO):
        i = (k - 63) % 72  # a 1ª micro-estação começa com o Sol em 315° (Risshun, início da primavera)
        q = local(t)
        nome, sentido = KO[i]
        out.append(ev(f"ko-{q:%Y%m%d}", f"Micro-estação {i + 1}: {sentido}", q, q + timedelta(minutes=30), descricao=
                      f"Em japonês, {nome}. Dura cerca de cinco dias, até a próxima.\nComeça em {q:%d/%m/%Y} às {hm(q)} (Sol em {k * 5}° na eclíptica).\n\n"
                      "O Japão divide o ano em 24 estações solares e cada uma em três kō, as 72 micro-estações, cada uma batizada por um sinal da natureza. "
                      "A lista veio da China e foi reescrita em 1685 pelo astrônomo da corte Shibukawa Shunkai para combinar com o clima japonês. "
                      "Ela descreve o hemisfério norte: aqui no Brasil a natureza está na estação oposta.\n\nBase: longitude do Sol calculada com PyEphem."))
    return out


# ---------------------------------------------------------------- Calendário budista
UPO = [(ephem.next_new_moon, "Lua nova", True), (ephem.next_first_quarter_moon, "quarto crescente", False),
       (ephem.next_full_moon, "Lua cheia", True), (ephem.next_last_quarter_moon, "quarto minguante", False)]


def area_budista(reg):
    out, vesak = [], set()
    for fn, fase, maior in UPO:
        t = ephem.Date(datetime.combine(INI - timedelta(days=1), datetime.min.time()))
        while True:
            t = fn(t)
            q = local(t)
            if q.date() > FIM_ANO:
                break
            if q.date() < INI:
                continue
            if fase == "Lua cheia" and q.month == 5 and q.year not in vesak:
                vesak.add(q.year)
                out.append(ev(f"bud-vesak-{q.year}", "Vesak (dia de Buda)", q, descricao=
                              "Na Lua cheia de maio, budistas lembram o nascimento, a iluminação e a morte do Buda, que para a tradição Theravada aconteceram no mesmo dia do ano. "
                              "Templos se enchem de lanternas e oferendas, e muitos fazem caridade e soltam animais. "
                              "A ONU reconhece o Dia do Vesak desde 1999; alguns países asiáticos calculam a data pelo próprio calendário lunar e podem celebrar em outro dia.\n\n"
                              f"Lua cheia às {hm(q)} (horário daqui).\n\nBase: fases da Lua calculadas com PyEphem."))
                continue
            if q.date() > FIM:
                continue
            out.append(ev(f"bud-upo-{q:%Y%m%d}", f"Uposatha ({fase})", q, descricao=
                          "Uposatha vem do sânscrito upavasatha, observância, dia de jejum: nos dias de Lua nova, cheia e dos quartos, "
                          "budistas leigos vão ao templo, ouvem ensinamentos e muitos assumem oito preceitos, como não comer depois do meio-dia. "
                          + ("Nas luas nova e cheia, os monges se reúnem para recitar o Patimokkha, as regras da comunidade. " if maior else "")
                          + "O costume é anterior ao Buda: vinha de dias de jejum védicos ligados às fases da Lua.\n\n"
                          f"{fase.capitalize()} às {hm(q)} (horário daqui).\n\nBase: fases da Lua calculadas com PyEphem."))
    for ano in range(INI.year, FIM_ANO.year + 1):
        d = date(ano, 12, 8)
        if INI <= d <= FIM_ANO:
            out.append(ev(f"bud-bodhi-{ano}", "Dia da Iluminação do Buda (Bodhi, Rohatsu)", d, dia_todo=True, descricao=
                          "Lembra a noite em que Siddhartha, sentado sob a árvore bodhi em Bodh Gaya, na Índia, alcançou a iluminação. "
                          "Bodhi vem do páli e do sânscrito budh, despertar; Buda quer dizer o desperto. "
                          "O dia 8 de dezembro é a data fixa do budismo japonês, o Rohatsu (oitavo dia do décimo segundo mês), em que mosteiros zen fazem uma semana de meditação intensa antes. "
                          "Outras escolas lembram a iluminação no 8º dia do 12º mês lunar (o Laba chinês) ou, no Theravada, junto com o Vesak.\n\nBase: data fixa da tradição japonesa."))
    return out


# ---------------------------------------------------------------- Calendário etíope
ETI_MESES = ["Meskerem", "Tikimt", "Hidar", "Tahsas", "Tir", "Yekatit", "Megabit", "Miyazya", "Ginbot", "Sene", "Hamle", "Nehase", "Pagume"]
ETI_BASE = ("O calendário etíope tem 12 meses de 30 dias e um 13º, Pagume (do grego epagómenai, os dias acrescentados), com 5 dias, ou 6 no ano bissexto. "
            "Vem do calendário copta de Alexandria, que herdou a estrutura do antigo calendário civil egípcio. "
            "Fica 7 a 8 anos atrás do nosso porque a Igreja de Alexandria calculou de outro jeito o ano da Anunciação. "
            "É o calendário oficial da Etiópia e da Igreja Ortodoxa Tewahedo; lá o relógio também é outro, e as 12 horas do dia contam a partir do nascer do Sol, por volta das 6h.")


def etiope(y, m, d):
    """Data do calendário etíope (era da Encarnação) -> data gregoriana, por dia juliano."""
    return date.fromordinal(1724220 + 365 * (y - 1) + y // 4 + 30 * (m - 1) + d - 1721425)


def area_etiope(reg):
    from dateutil import easter as cp
    out = []
    for y in range(INI.year - 8, FIM_ANO.year - 6):
        festas = [(etiope(y, 1, 1), "Enkutatash: ano-novo etíope " + str(y),
                   "Enkutatash costuma ser traduzido como presente de joias: segundo a tradição, a rainha de Sabá voltou de Jerusalém e foi recebida com joias. "
                   "Fim da estação das chuvas, com as flores amarelas do adey abeba nos campos e meninas cantando de casa em casa."),
                  (etiope(y, 1, 17), "Meskel (achado da Cruz)",
                   "Lembra a tradição de que a imperatriz Helena achou a cruz de Cristo no século 4, guiada pela fumaça de uma fogueira. "
                   "Na véspera acende-se o Demera, uma grande fogueira, e a direção em que ela cai é lida como sinal para o ano. Patrimônio imaterial da UNESCO desde 2013."),
                  (etiope(y, 4, 28 if (y - 1) % 4 == 3 else 29), "Genna (Natal etíope)",
                   "Natal no calendário etíope, depois de 43 dias de jejum. A missa vara a noite, e o nome vem do jogo de ganna, parecido com o hóquei, que os pastores teriam jogado na noite do nascimento."),
                  (etiope(y, 5, 11), "Timkat (Epifania)",
                   "Festa do batismo de Jesus no rio Jordão. Os tabot, réplicas da Arca da Aliança guardadas em cada igreja, saem em procissão até a água, "
                   "onde a multidão é aspergida. Patrimônio imaterial da UNESCO desde 2019.")]
        for d, titulo, texto in festas:
            if INI <= d <= FIM_ANO:
                out.append(ev(f"eti-{d:%Y%m%d}", titulo, d, dia_todo=True, descricao=f"{texto}\n\n{ETI_BASE}\n\nBase: cálculo aritmético do calendário etíope."))
        for m in range(2, 14):
            d = etiope(y, m, 1)
            if INI <= d <= FIM:
                fim = etiope(y, m, 5 + (1 if y % 4 == 3 else 0)) if m == 13 else etiope(y, m, 30)
                out.append(ev(f"eti-mes-{d:%Y%m%d}", f"Começa {ETI_MESES[m - 1]}, {m}º mês do ano etíope {y}", d, dia_todo=True, descricao=
                              f"{ETI_MESES[m - 1]} vai até {fim:%d/%m/%Y}.\n\n{ETI_BASE}\n\nBase: cálculo aritmético do calendário etíope."))
    for ano in range(INI.year, FIM_ANO.year + 1):
        d = cp.easter(ano, cp.EASTER_ORTHODOX)
        if INI <= d <= FIM_ANO:
            out.append(ev(f"eti-fasika-{ano}", "Fasika (Páscoa etíope)", d, dia_todo=True, descricao=
                          "A maior festa da Igreja Tewahedo fecha os 55 dias de jejum da Quaresma, sem carne nem laticínios. "
                          "A vigília acaba de madrugada, e a família quebra o jejum com doro wat, o ensopado de frango.\n\n"
                          f"{ETI_BASE}\n\nBase: cômputo ortodoxo da Páscoa (dateutil), o mesmo das Igrejas do Oriente."))
    return out


# ---------------------------------------------------------------- Calendário bahá'í
BAHAI_MESES = [("Bahá", "Esplendor"), ("Jalál", "Glória"), ("Jamál", "Beleza"), ("'Aẓamat", "Grandeza"), ("Núr", "Luz"), ("Raḥmat", "Misericórdia"),
               ("Kalimát", "Palavras"), ("Kamál", "Perfeição"), ("Asmá'", "Nomes"), ("'Izzat", "Poder"), ("Mashíyyat", "Vontade"), ("'Ilm", "Conhecimento"),
               ("Qudrat", "Força"), ("Qawl", "Fala"), ("Masá'il", "Perguntas"), ("Sharaf", "Honra"), ("Sulṭán", "Soberania"), ("Mulk", "Domínio"),
               ("'Alá'", "Sublimidade")]
BAHAI_BASE = ("O calendário badí' foi criado pelo Báb, que anunciou a fé bábí em 1844 no Irã, e confirmado por Bahá'u'lláh, fundador da Fé Bahá'í. "
              "Tem 19 meses de 19 dias, cada um com o nome de um atributo de Deus, mais 4 ou 5 dias intercalares. "
              "O dia começa no pôr do sol, então cada data começa na noite anterior. Desde 2015 o ano-novo é marcado pelo equinócio visto de Teerã, e antes os bahá'ís do Ocidente usavam 21 de março fixo. "
              "Os bahá'ís são perseguidos no Irã desde o século 19, e a perseguição segue até hoje.")


def _teera():
    o = ephem.Observer()
    o.lat, o.lon, o.pressure, o.horizon = "35.6892", "51.3890", 0, "-0:50"
    return o


def dia_bahai(t):
    """Dia (parte clara) do dia bahá'í que contém o instante t: depois do pôr do sol em Teerã já é o dia seguinte."""
    q = ephem.Date(t).datetime().replace(tzinfo=timezone.utc)
    d = q.astimezone(TEERA).date()
    o = _teera()
    o.date = ephem.Date(datetime(d.year, d.month, d.day, 9, 0))
    sol = ephem.Date(o.next_setting(ephem.Sun())).datetime().replace(tzinfo=timezone.utc)
    return d + timedelta(days=1) if q > sol else d


def area_bahai(reg):
    out = []
    for ano in range(INI.year - 1, FIM_ANO.year + 1):
        n0 = dia_bahai(ephem.next_vernal_equinox(ephem.Date(f"{ano}/1/1")))
        n1 = dia_bahai(ephem.next_vernal_equinox(ephem.Date(f"{ano + 1}/1/1")))
        be, ala = ano - 1843, n1 - timedelta(days=19)
        dia = lambda m, d: n0 + timedelta(days=19 * (m - 1) + d - 1)
        t = ephem.Date(datetime(n0.year, n0.month, n0.day))
        for _ in range(8):
            t = ephem.next_new_moon(t)
        lua = dia_bahai(t)
        santos = [(n0, f"Naw-Rúz: ano-novo bahá'í {be}", "Novo dia, em persa: o primeiro dia do ano e o fim do jejum de 19 dias."),
                  (dia(2, 13), "1º dia de Riḍván", "Em 1863, num jardim de Bagdá que ele chamou de Riḍván (paraíso), Bahá'u'lláh anunciou ser o mensageiro prometido pelo Báb. São 12 dias de festa, a maior do ano."),
                  (dia(3, 2), "9º dia de Riḍván", "Lembra a chegada da família de Bahá'u'lláh ao jardim de Riḍván, em 1863."),
                  (dia(3, 5), "12º dia de Riḍván", "Último dia de Riḍván, quando Bahá'u'lláh deixou o jardim rumo ao exílio em Istambul."),
                  (dia(4, 8), "Declaração do Báb", "Na noite de 22 para 23 de maio de 1844, em Xiraz, o Báb declarou sua missão. Para os bahá'ís, é o começo da era."),
                  (dia(4, 13), "Ascensão de Bahá'u'lláh", "Morte de Bahá'u'lláh, em 1892, em Bahjí, perto de Acre, onde hoje fica seu santuário. Lembrada às 3h da madrugada."),
                  (dia(6, 17), "Martírio do Báb", "Em 1850, em Tabriz, o Báb foi fuzilado em praça pública. Lembrado ao meio-dia."),
                  (lua + timedelta(days=1), "Nascimento do Báb", "Primeiro dos Nascimentos Gêmeos, celebrados depois da 8ª Lua nova do ano, pelo calendário lunar islâmico em que os dois nasceram."),
                  (lua + timedelta(days=2), "Nascimento de Bahá'u'lláh", "Segundo dos Nascimentos Gêmeos: Bahá'u'lláh nasceu em Teerã, em 1817.")]
        for d, titulo, texto in santos:
            if INI <= d <= FIM_ANO:
                out.append(ao_por_do_sol(reg, f"bahai-{d:%Y%m%d}", titulo, d, f"{texto} É um dos nove dias santos em que os bahá'ís não trabalham.",
                                         f"{BAHAI_BASE}\n\nBase: equinócio, Lua nova e pôr do sol em Teerã (que fixam o dia) e na cidade calculados com PyEphem."))
        for m in range(2, 20):
            d = ala if m == 19 else dia(m, 1)
            if not (INI <= d <= FIM):
                continue
            nome, sentido = BAHAI_MESES[m - 1]
            extra = ("Começa o jejum: 19 dias sem comer nem beber do nascer ao pôr do sol, para quem tem de 15 a 70 anos e está com saúde.\n" if m == 19 else "")
            out.append(ao_por_do_sol(reg, f"bahai-mes-{d:%Y%m%d}", f"Festa de 19 dias: mês de {nome} ({sentido})", d,
                                     f"{extra}A comunidade se reúne no primeiro dia de cada mês para orar, discutir os assuntos dela e confraternizar.",
                                     f"{BAHAI_BASE}\n\nBase: equinócio e pôr do sol em Teerã (que fixam o dia) e na cidade calculados com PyEphem."))
        ha = dia(18, 19) + timedelta(days=1)
        if INI <= ha <= FIM:
            out.append(ao_por_do_sol(reg, f"bahai-ha-{ha:%Y%m%d}", "Ayyám-i-Há (dias intercalares)", ha,
                                     f"Dias de Há, a letra que vale 5 no alfabeto árabe: os {(ala - ha).days} dias entre os meses de Mulk e 'Alá', até {ala - timedelta(days=1):%d/%m}, "
                                     "dedicados a presentes, hospitalidade e caridade antes do jejum.",
                                     f"{BAHAI_BASE}\n\nBase: equinócio e pôr do sol em Teerã (que fixam o dia) e na cidade calculados com PyEphem."))
    return out


# ---------------------------------------------------------------- Andes
ANDES_BASE = ("Quase tudo o que se sabe das festas incas vem de cronistas que escreveram depois da conquista espanhola, como Cristóbal de Molina, Garcilaso de la Vega e Guaman Poma, "
              "que nem sempre concordam entre si. As festas de hoje são retomadas do século 20, misturadas ao catolicismo e às tradições quíchua e aimará que sobreviveram no campo.")


def area_andina(reg):
    out = []
    for ano in range(INI.year, FIM_ANO.year + 1):
        marcos = [(ephem.next_summer_solstice(ephem.Date(f"{ano}/1/1")), "andina-willka", "Willkakuti e Inti Raymi: solstício de junho",
                   "O Sol chega ao ponto mais ao norte e, nos Andes, começa a voltar: é o dia mais curto do ano no hemisfério sul. "
                   "Willkakuti, em aimará, é o retorno do Sol; em Tiwanaku, na Bolívia, a multidão espera o primeiro raio de braços erguidos. "
                   "A Bolívia faz do dia o feriado do Ano Novo Andino Amazônico desde 2009; a contagem de anos aimarás que se anuncia nele é uma criação recente, contestada por historiadores."),
                  (ephem.next_autumnal_equinox(ephem.Date(f"{ano}/1/1")), "andina-quya", "Quya Raymi: festa da rainha e da Lua",
                   "Os cronistas põem em setembro a festa da Quya, a rainha, e da Lua, com a Situa: corredores levavam as doenças para fora de Cusco no começo das chuvas. "
                   "Ligar a data ao equinócio é uma aproximação, porque os cronistas dão o mês, não o dia."),
                  (ephem.next_winter_solstice(ephem.Date(f"{ano}/1/1")), "andina-qhapaq", "Qhapaq Raymi: solstício de dezembro",
                   "Qhapaq Raymi, a festa magnífica: no solstício de verão do sul, os jovens nobres incas passavam pelo huarachikuy, o rito em que recebiam as sandálias e as armas de adulto. "
                   "Era uma das maiores festas do ano, e cai perto do Natal, o que muitos estudiosos leem como sobreposição feita na colonização.")]
        for t, chave, titulo, texto in marcos:
            q = local(t)
            if INI <= q.date() <= FIM_ANO:
                out.append(ev(f"{chave}-{ano}", titulo, q, q + timedelta(minutes=30), descricao=
                              f"{texto}\nMomento astronômico: {q:%d/%m/%Y} às {hm(q)}.\n\n{ANDES_BASE}\n\nBase: solstícios e equinócios calculados com PyEphem."))
        fixas = [(date(ano, 1, 24), "Alasita: feira das miniaturas", "Em La Paz, compram-se miniaturas do que se quer no ano (casa, carro, diploma, dinheiro) e leva-se para benzer, "
                  "ao meio-dia, junto do Ekeko, o deus aimará da fartura. Patrimônio imaterial da UNESCO desde 2017."),
                 (date(ano, 6, 24), "Inti Raymi em Cusco", "Inti Raymi, em quíchua, é a festa do Sol, a maior do império inca. Proibida pelos espanhóis no século 16, "
                  "foi recriada em 1944 pelo escritor Faustino Espinoza Navarro e é encenada todo 24 de junho na fortaleza de Sacsayhuamán."),
                 (date(ano, 8, 1), "Dia da Pachamama", "Pachamama é a Mãe Terra (pacha, mundo, tempo; mama, mãe). Em agosto, mês em que a terra está com fome antes do plantio, "
                  "abre-se um buraco no chão e se dá de comer a ela, a chamada challa. No noroeste da Argentina, toma-se caña con ruda no dia 1º para atravessar o inverno.")]
        for d, titulo, texto in fixas:
            if INI <= d <= FIM_ANO:
                out.append(ev(f"andina-{d:%Y%m%d}", titulo, d, dia_todo=True, descricao=f"{texto}\n\n{ANDES_BASE}\n\nBase: data fixa da festa."))
    return out


# ---------------------------------------------------------------- Egito antigo e calendário copta
COPTA_MESES = [("Thout", "do deus Thoth, da escrita e da sabedoria"), ("Paopi", "da festa de Opet, em Tebas"), ("Hathor", "da deusa Hathor"),
               ("Koiak", "de Ka-her-ka, festa ligada a Osíris"), ("Tobi", "de uma festa de oferendas, origem debatida"), ("Meshir", "de um nome antigo de festa, origem debatida"),
               ("Paremhat", "de Amenhotep, faraó divinizado"), ("Parmouti", "de Renenutet, deusa da colheita"), ("Pashons", "de Khonsu, deus da Lua"),
               ("Paoni", "da festa do vale, em Tebas"), ("Epip", "de Ipet, deusa protetora"), ("Mesori", "de Mesut-Ra, o nascimento do Sol"),
               ("Pi Kogi Enavot", "o mês pequeno")]
ESTACAO_EG = {1: "Akhet, a cheia", 5: "Peret, quando a terra emerge e se planta", 9: "Shemu, a colheita"}
EGITO_BASE = ("O calendário civil egípcio, de 12 meses de 30 dias mais 5, é um dos mais antigos em uso contínuo: vive hoje no calendário copta, "
              "que os cristãos do Egito contam desde 284, a Era dos Mártires, em memória da perseguição de Diocleciano. "
              "Os camponeses egípcios ainda o usam para plantar, porque os meses acompanham o Sol e o ciclo do Nilo.")


def copta(y, m, d):
    return date.fromordinal(1825029 + 365 * (y - 1) + y // 4 + 30 * (m - 1) + d - 1721425)


def nascer_heliaco_sirius(reg, ano, arco=7.0):
    """Primeira manhã em que Sírius nasce com o Sol ainda 'arco' graus abaixo do horizonte, depois de semanas escondida."""
    sirius = ephem.star("Sirius")

    def visivel(d):
        o = ephem.Observer()
        o.lat, o.lon, o.pressure, o.horizon = str(reg["lat"]), str(reg["lon"]), 0, "1"
        o.date = ephem.Date(datetime(d.year, d.month, d.day)) - reg["lon"] / 360
        try:
            o.date = o.next_rising(sirius)
        except ephem.CircumpolarError:
            return False
        return math.degrees(float(ephem.Sun(o).alt)) <= -arco

    d = date(ano, 4, 15)
    antes = visivel(d)
    while d < date(ano, 10, 1):
        d += timedelta(days=1)
        v = visivel(d)
        if v and not antes:
            return d
        antes = v
    return None


def area_egito(reg):
    out = []
    for ano in range(INI.year, FIM_ANO.year + 1):
        d = nascer_heliaco_sirius(reg, ano) if reg.get("lat") is not None else None
        if d and INI <= d <= FIM_ANO:
            out.append(ev(f"egito-sopdet-{ano}", "Sírius reaparece antes do amanhecer (Wepet Renpet)", d, dia_todo=True, descricao=
                          f"Primeira manhã do ano em que Sírius pode ser vista a leste pouco antes do nascer do Sol, depois de semanas escondida no brilho dele, olhando de {reg['nome']}. "
                          "Os egípcios chamavam a estrela de Sopdet e viam nesse retorno o anúncio da cheia do Nilo, que fertilizava as margens; era a Wepet Renpet, a abertura do ano.\n\n"
                          "Como o ano civil egípcio tinha 365 dias exatos, sem bissexto, o ano-novo do calendário escorregava um dia a cada quatro anos em relação a Sírius "
                          "e só voltava a coincidir com ela depois de cerca de 1.460 anos, o ciclo sotíaco. O escritor romano Censorino registrou uma coincidência em 139 d.C., "
                          "e egiptólogos usam esse ciclo para datar reinados, embora o método seja debatido.\n\n"
                          "A data depende da latitude e da limpeza do céu e pode variar uns dois dias.\n\n"
                          "Base: nascer de Sírius e altura do Sol calculados com PyEphem (Sol 7° abaixo do horizonte quando a estrela nasce)."))
        for y in (ano - 284, ano - 283):
            for m in range(1, 14):
                d = copta(y, m, 1)
                if not (INI <= d <= (FIM_ANO if m == 1 else FIM)):
                    continue
                nome, origem = COPTA_MESES[m - 1]
                est = f" Abre a estação de {ESTACAO_EG[m]}." if m in ESTACAO_EG else ""
                titulo = f"Nayrouz: ano-novo copta {y}" if m == 1 else f"Começa {nome}, mês copta"
                texto = ("Nayrouz, o ano-novo copta, lembra os mártires da Igreja do Egito; come-se tâmara vermelha, pela cor do sangue dos mártires, e goiaba. " if m == 1 else "")
                out.append(ev(f"copta-{d:%Y%m%d}", titulo, d, dia_todo=True, descricao=
                              f"{texto}{nome}: o nome vem {origem}, do antigo egípcio pelo copta.{est}\n\n{EGITO_BASE}\n\nBase: cálculo aritmético do calendário copta."))
    return out


MESES = {1: ("Janeiro Branco", "saúde mental"), 2: ("Fevereiro Roxo e Laranja", "lúpus, fibromialgia e Alzheimer; leucemia e doação de medula"),
         3: ("Março Lilás", "prevenção do câncer do colo do útero"), 4: ("Abril Azul", "conscientização sobre o autismo"),
         5: ("Maio Amarelo", "segurança no trânsito"), 6: ("Junho Vermelho", "doação de sangue"), 7: ("Julho Amarelo", "hepatites virais"),
         8: ("Agosto Dourado", "aleitamento materno"), 9: ("Setembro Amarelo", "prevenção do suicídio e valorização da vida"),
         10: ("Outubro Rosa", "prevenção do câncer de mama"), 11: ("Novembro Azul", "saúde do homem e câncer de próstata"),
         12: ("Dezembro Vermelho", "prevenção do HIV e da aids")}
DIAS_SAUDE = {(3, 24): "Dia Mundial de Combate à Tuberculose", (4, 7): "Dia Mundial da Saúde", (4, 25): "Dia Mundial da Malária",
              (5, 31): "Dia Mundial sem Tabaco", (6, 14): "Dia Mundial do Doador de Sangue", (7, 28): "Dia Mundial das Hepatites",
              (9, 10): "Dia Mundial de Prevenção do Suicídio", (10, 10): "Dia Mundial da Saúde Mental", (11, 14): "Dia Mundial do Diabetes",
              (12, 1): "Dia Mundial de Luta contra a Aids"}


def area_saude(reg):
    out = []
    for d in dias(FIM_ANO):
        if d.day == 1:
            nome, tema = MESES[d.month]
            out.append(ev(f"sau-mes-{d:%Y%m}", nome, d, dia_todo=True, descricao=
                          f"Mês de campanha sobre {tema}. As campanhas por cor do mês se espalharam no Brasil a partir do Outubro Rosa, que começou nos Estados Unidos nos anos 1990.\n\n"
                          "Base: calendário de campanhas do Ministério da Saúde."))
        if (d.month, d.day) in DIAS_SAUDE:
            out.append(ev(f"sau-dia-{d:%Y%m%d}", DIAS_SAUDE[(d.month, d.day)], d, dia_todo=True,
                          descricao="Data do calendário oficial de dias mundiais da Organização Mundial da Saúde.\n\nBase: OMS, World Health Days."))
    return out


# ---------------------------------------------------------------- dados ao vivo
FALHAS_HOST = {}  # disjuntor: host que falhou 3 vezes seguidas não é mais tentado nesta execução


def busca_json(url, headers=None, texto=False):
    """Busca JSON com até 3 tentativas. Um host que falha 3 buscas seguidas é abandonado até a próxima execução,
    para uma fonte fora do ar não segurar a geração de todas as cidades."""
    import time
    host = urllib.parse.urlsplit(url).netloc
    if os.environ.get("SEM_REDE") or FALHAS_HOST.get(host, 0) >= 3:
        raise ConnectionError(f"{host} fora do ar nesta execução")
    # "no-cache" pede a resposta inteira e atual. Sem ele, o Banco Central às vezes responde 304 (Not Modified),
    # que não traz dado nenhum e fazia a área de economia ficar com os números da véspera.
    req = urllib.request.Request(url, headers={"User-Agent": "agenda-do-mundo/1.0", "Cache-Control": "no-cache",
                                               "Pragma": "no-cache", **(headers or {})})
    for tentativa in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                dados = r.read().decode("utf-8", "replace")
                dados = dados if texto else json.loads(dados)
            FALHAS_HOST[host] = 0
            return dados
        except (urllib.error.URLError, TimeoutError, ConnectionError) as ex:
            # 304 e 429 são passageiros: vale esperar e tentar de novo. Os outros erros 4xx não mudam com nova tentativa.
            definitivo = isinstance(ex, urllib.error.HTTPError) and ex.code < 500 and ex.code not in (304, 429)
            if definitivo:
                raise
            if tentativa == 2:
                FALHAS_HOST[host] = FALHAS_HOST.get(host, 0) + 1
                raise
            time.sleep(3 * (tentativa + 1))


def sgs(serie, n):
    return busca_json(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados/ultimos/{n}?formato=json")


def dbr(s):
    return datetime.strptime(s, "%d/%m/%Y").date()


def semana_moeda(serie, nome, simbolo):
    vals = [(dbr(x["data"]), float(x["valor"])) for x in sgs(serie, 5)]
    ult = vals[-1][0]
    t = datetime(ult.year, ult.month, ult.day, 18, tzinfo=TZ)
    ini, fim_ = vals[0][1], vals[-1][1]
    var = (fim_ / ini - 1) * 100
    return ev(f"eco-{simbolo}-{ult:%G%V}", f"{nome} na semana: R$ {br(fim_, 4)} ({'+' if var >= 0 else '−'}{br(abs(var))}%)", t, t + timedelta(minutes=15),
              f"PTAX de venda, dia a dia:\n" + "\n".join(f"{d:%d/%m}: R$ {br(v, 4)}" for d, v in vals) +
              f"\n\nMínima R$ {br(min(v for _, v in vals), 4)}, máxima R$ {br(max(v for _, v in vals), 4)}. "
              "A PTAX é a média das cotações que o Banco Central coleta ao longo do dia e serve de referência para contratos.\n\n"
              f"Base: Banco Central do Brasil, SGS série {serie}.")


MESES_NOME = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def area_economia(reg):
    out = []
    selic = sgs(432, 1)[-1]
    seg = HOJE + timedelta(days=(7 - HOJE.weekday()) % 7)
    t = datetime(seg.year, seg.month, seg.day, 9, tzinfo=TZ)
    out.append(ev(f"eco-selic-{seg:%Y%m%d}", f"Selic em vigor: {br(float(selic['valor']))}% ao ano", t, t + timedelta(minutes=15),
                  f"Meta da taxa Selic definida pelo Copom. Valor em vigor no último dado publicado pelo Banco Central ({selic['data']}).\n"
                  "É a taxa que o Banco Central usa para puxar os juros da economia: quando sobe, o crédito fica mais caro e o consumo esfria, o que segura a inflação.\n\n"
                  "Base: Banco Central do Brasil, SGS série 432."))
    out.append(semana_moeda(1, "Dólar", "dolar"))
    out.append(semana_moeda(21619, "Euro", "euro"))
    ipca = sgs(433, 12)
    ref = dbr(ipca[-1]["data"])
    acum = 1.0
    for x in ipca:
        acum *= 1 + float(x["valor"]) / 100
    t = datetime(HOJE.year, HOJE.month, HOJE.day, 9, 30, tzinfo=TZ)
    out.append(ev(f"eco-ipca-{ref:%Y%m}", f"IPCA de {MESES_NOME[ref.month-1]}: {br(float(ipca[-1]['valor']))}%", t, t + timedelta(minutes=15),
                  f"Inflação oficial do mês de {MESES_NOME[ref.month-1]} de {ref.year}: {br(float(ipca[-1]['valor']))}%. "
                  f"Nos 12 meses até ele: {br((acum - 1) * 100)}%.\n"
                  "O IPCA mede a variação de preços de uma cesta de consumo de famílias com renda de 1 a 40 salários mínimos em 16 regiões; é o índice da meta de inflação.\n\n"
                  "Base: IBGE, via Banco Central do Brasil, SGS série 433."))
    return out


PARCIAIS = []  # fontes que falharam dentro de uma área que ainda teve outra fonte funcionando


def area_investidor(reg):
    out, erros = [], []
    try:
        out += _focus()
    except Exception as ex:
        erros.append(f"Focus (Banco Central): {type(ex).__name__}: {ex}")
    # o calendário do IBGE não responde aos servidores do GitHub (fora do Brasil): as datas de divulgação
    # entram pela tarefa semanal nacional, que pesquisa na web (tarefas/nacional.md, área investidor)
    if erros and not out:
        raise RuntimeError("; ".join(erros))
    PARCIAIS.extend(f"brasil/investidor, {e}" for e in erros)
    return out


def _focus():
    out = []
    q = urllib.parse.quote
    filtro = q("Indicador eq 'IPCA' or Indicador eq 'Selic' or Indicador eq 'Câmbio' or Indicador eq 'PIB Total'")
    url = ("https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais"
           f"?$top=80&$format=json&$orderby=Data%20desc&$filter={filtro}&$select=Indicador,Data,DataReferencia,Mediana,baseCalculo")
    vals = busca_json(url)["value"]
    data = max(v["Data"] for v in vals)
    anos = [str(HOJE.year), str(HOJE.year + 1)]
    pega = {}
    for v in vals:
        if v["Data"] == data and v.get("baseCalculo", 0) == 0 and v["DataReferencia"] in anos:
            pega.setdefault((v["Indicador"], v["DataReferencia"]), v["Mediana"])
    ano = " e ".join(anos)
    d = date.fromisoformat(data)
    seg = d + timedelta(days=(7 - d.weekday()) % 7)
    t = datetime(seg.year, seg.month, seg.day, 8, 30, tzinfo=TZ)
    rot = {"IPCA": ("IPCA", "%"), "Selic": ("Selic no fim de", "% ao ano"), "Câmbio": ("Dólar no fim de", " reais"), "PIB Total": ("PIB", "%")}
    linhas = [f"{rot[k][0]} {a}: {br(float(v))}{rot[k][1]}" for (k, a), v in sorted(pega.items(), key=lambda x: (x[0][1], x[0][0])) if k in rot]
    out.append(ev(f"inv-focus-{d:%Y%m%d}", f"Focus: o que o mercado espera para {ano}", t, t + timedelta(minutes=15),
                  f"Mediana das projeções de cerca de cem bancos e consultorias, coletadas até {d:%d/%m}:\n" + "\n".join(linhas) +
                  "\n\nO Boletim Focus sai toda segunda às 8h25. Ele não é previsão do Banco Central, é o que o mercado acha; "
                  "a distância entre ele e a meta de inflação ajuda a entender as decisões do Copom.\n\nBase: Banco Central do Brasil, Sistema de Expectativas de Mercado."))
    return out


def _ibge():
    out = []
    cal = busca_json("https://servicodados.ibge.gov.br/api/v3/calendario/?qtd=200")
    itens = cal.get("items", cal) if isinstance(cal, dict) else cal
    for x in itens:
        s = str(x.get("data_inicio", ""))
        try:
            dt = datetime.strptime(s[:19], "%d/%m/%Y %H:%M:%S") if "/" in s else datetime.fromisoformat(s[:19])
        except ValueError:
            continue
        if not (INI <= dt.date() <= FIM) or "divulga" not in str(x.get("tipo", "")).lower():
            continue
        dt = dt.replace(tzinfo=TZ) if dt.hour else datetime(dt.year, dt.month, dt.day, 9, tzinfo=TZ)
        titulo = str(x.get("titulo") or x.get("produto") or "Divulgação do IBGE")[:110]
        out.append(ev(f"inv-ibge-{x.get('id', titulo)}", f"IBGE: {titulo}", dt, dt + timedelta(minutes=15), descricao=
                      f"{x.get('descricao') or ''}\n\nDivulgação do calendário oficial do IBGE.{(' ' + str(x.get('link'))) if x.get('link') else ''}\n\n"
                      "Base: IBGE, calendário de divulgações."))
    return out


WMO = {0: "céu limpo", 1: "quase limpo", 2: "parcialmente nublado", 3: "nublado", 45: "nevoeiro", 48: "nevoeiro com geada",
       51: "garoa fraca", 53: "garoa", 55: "garoa forte", 61: "chuva fraca", 63: "chuva", 65: "chuva forte",
       80: "pancadas fracas", 81: "pancadas", 82: "pancadas fortes", 95: "trovoadas", 96: "trovoadas com granizo", 99: "trovoadas com granizo"}


def area_clima(reg):
    q = urllib.parse.urlencode({"latitude": reg["lat"], "longitude": reg["lon"], "timezone": str(TZ), "forecast_days": 7,
                                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,uv_index_max,weather_code"})
    j = busca_json("https://api.open-meteo.com/v1/forecast?" + q)["daily"]
    feito = AGORA.astimezone(TZ)
    out = []
    for i, dia in enumerate(j["time"]):
        d = date.fromisoformat(dia)
        tmax, tmin = j["temperature_2m_max"][i], j["temperature_2m_min"][i]
        pp, mm, uv = j["precipitation_probability_max"][i], j["precipitation_sum"][i], j["uv_index_max"][i]
        cond = WMO.get(j["weather_code"][i], "tempo variável")
        uvtxt = "" if uv is None else f" Índice UV máximo {br(uv,0)}{' (muito alto: sombra entre 10h e 16h)' if uv >= 8 else ''}."
        calor = " Calor forte: beba água antes de sentir sede, porque a sede chega depois da desidratação começar." if tmax >= 34 else ""
        out.append(ev(f"clima-{d:%Y%m%d}", f"{tmax:.0f}° / {tmin:.0f}° · chuva {pp or 0}% · {cond}", d, dia_todo=True, descricao=
                      f"Máxima {tmax:.0f} °C, mínima {tmin:.0f} °C. Chance de chuva {pp or 0}%, {br(mm or 0,1)} mm previstos.{uvtxt}{calor}\n\n"
                      f"Previsão feita em {feito:%d/%m às %Hh%M}.\n\nBase: Open-Meteo."))
    return out


FAIXAS_AR = [(50, "bom", "Ar limpo, sem restrição."), (100, "moderado", "Pessoas muito sensíveis podem sentir; os demais, sem restrição."),
             (150, "ruim para grupos sensíveis", "Quem tem asma, doença cardíaca ou pulmonar, crianças e idosos devem reduzir esforço longo ao ar livre."),
             (200, "ruim", "Todos devem reduzir esforço intenso ao ar livre; grupos sensíveis, evitar."),
             (300, "muito ruim", "Evite atividade ao ar livre; mantenha janelas fechadas nos horários piores."),
             (10**9, "perigoso", "Fique em ambiente fechado.")]


def area_ar(reg):
    q = urllib.parse.urlencode({"latitude": reg["lat"], "longitude": reg["lon"], "timezone": str(TZ), "forecast_days": 5,
                                "hourly": "us_aqi,pm2_5,ozone"})
    j = busca_json("https://air-quality-api.open-meteo.com/v1/air-quality?" + q)["hourly"]
    por_dia = {}
    for t, aqi, pm in zip(j["time"], j["us_aqi"], j["pm2_5"]):
        if aqi is None:
            continue
        d = t[:10]
        if d not in por_dia or aqi > por_dia[d][0]:
            por_dia[d] = (aqi, pm, t[11:16])
    out = []
    for dia, (aqi, pm, hora) in sorted(por_dia.items()):
        nome, conselho = next((n, c) for lim, n, c in FAIXAS_AR if aqi <= lim)
        d = date.fromisoformat(dia)
        out.append(ev(f"ar-{d:%Y%m%d}", f"Ar {nome} (índice {aqi:.0f})", d, dia_todo=True, descricao=
                      f"Pior momento previsto por volta das {hora.replace(':', 'h')}, índice {aqi:.0f} na escala americana (EPA), "
                      f"com partículas finas PM2,5 em {br(pm or 0, 0)} µg/m³. {conselho}\n\n"
                      "As partículas finas entram fundo no pulmão e passam para o sangue; queimadas e trânsito são as fontes principais no Brasil. "
                      "Valor de modelo, não de estação de medição: serve para ver a tendência.\n\nBase: Open-Meteo, modelo CAMS do programa Copernicus."))
    return out


def lugar_ave(x):
    # Ponto particular do eBird costuma ser a casa de quem observou (rua, número, coordenadas).
    # O site é público, então só os pontos públicos aparecem pelo nome.
    return "local particular" if x.get("locationPrivate") else x.get("locName", "")


def area_aves(reg):
    chave = os.environ.get("EBIRD_KEY")
    if not chave:
        raise RuntimeError("sem EBIRD_KEY")
    base = "https://api.ebird.org/v2/data/obs/geo/recent"
    p = urllib.parse.urlencode({"lat": reg["lat"], "lng": reg["lon"], "dist": 25, "back": 7, "sppLocale": "pt_BR", "maxResults": 300})
    h = {"X-eBirdApiToken": chave}
    obs = busca_json(f"{base}?{p}", h)
    raros = busca_json(f"{base}/notable?{p}", h)
    seg = HOJE - timedelta(days=HOJE.weekday())
    t = datetime(seg.year, seg.month, seg.day, 6, tzinfo=TZ)
    obs.sort(key=lambda x: x.get("obsDt", ""), reverse=True)
    linhas = [f"{x['comName']} ({lugar_ave(x)}, {x.get('obsDt','')[8:10]}/{x.get('obsDt','')[5:7]})" for x in obs[:40]]
    out = [ev(f"aves-semana-{seg:%Y%m%d}", f"Aves por perto: {len(obs)} espécie{'s' if len(obs) != 1 else ''} na última semana", t, t + timedelta(minutes=30),
              f"Espécies registradas por observadores num raio de 25 km de {reg['nome']} nos últimos 7 dias:\n\n" + "\n".join(linhas) +
              ("\n..." if len(obs) > 40 else "") + "\n\nLugar sem observador não aparece, mesmo cheio de aves.\n\nBase: eBird, Cornell Lab of Ornithology.")]
    vistos = set()
    for x in raros:
        k = (x["speciesCode"], x.get("obsDt", "")[:10])
        if k in vistos:
            continue
        vistos.add(k)
        d = date.fromisoformat(x["obsDt"][:10])
        out.append(ev(f"aves-raro-{x['speciesCode']}-{d:%Y%m%d}", f"Registro incomum: {x['comName']}", d, dia_todo=True, descricao=
                      f"{x['comName']} ({x.get('sciName','')}) registrado em {lugar_ave(x)} em {d:%d/%m}. "
                      "O eBird marca como incomum o que foge do esperado para a região ou a época.\n\nBase: eBird, Cornell Lab of Ornithology."))
    return out


# ---------------------------------------------------------------- calendário cristão
def area_liturgia(reg):
    from dateutil import easter as cp
    out = []
    def add(d, titulo, texto, chave, base="cômputo da Páscoa (dateutil), regra do Concílio de Niceia."):
        if INI <= d <= FIM_ANO:
            k = chave.replace("-br", "")
            hom = HOMILIAS.get(k)
            if hom:
                texto += "\n\n" + hom
                if k in CEU_DINAMICO:
                    texto += "\n\n" + ceu_completo(k, d)
            out.append(ev(f"lit-{chave}-{d:%Y}", titulo, d, dia_todo=True, descricao=texto + "\n\nBase: " + base))
    BASE_BR = ("datas do calendário litúrgico católico no Brasil, conferidas no GCatholic (2026 a 2028); "
               "idade de cada festa: Enciclopédia Católica (New Advent) e Vatican News.")

    def domingo_entre(d0, dias):
        return next(d0 + timedelta(days=k) for k in range(dias) if (d0 + timedelta(days=k)).isoweekday() == 7)
    for ano in range(INI.year, FIM_ANO.year + 2):
        p = cp.easter(ano)
        po = cp.easter(ano, cp.EASTER_ORTHODOX)
        regra = "A Páscoa cai no primeiro domingo depois da primeira Lua cheia a partir do equinócio de março, por isso muda de data todo ano e arrasta junto Carnaval, Quaresma, Pentecostes e Corpus Christi."
        add(p - timedelta(days=47), "Terça de Carnaval", "Último dia antes da Quaresma; o nome vem de carne vale, o adeus à carne. " + regra, "carnaval")
        add(p - timedelta(days=46), "Quarta-feira de Cinzas", "Começa a Quaresma, 40 dias de preparação para a Páscoa, com jejum e penitência. " + regra, "cinzas")
        add(p - timedelta(days=7), "Domingo de Ramos", "Abre a Semana Santa, lembrando a entrada de Jesus em Jerusalém.", "ramos")
        add(p - timedelta(days=2), "Sexta-feira Santa", "Lembra a crucificação; dia de jejum e silêncio nas igrejas.", "sexta")
        add(p, "Páscoa", "A ressurreição, a festa mais importante do calendário cristão. " + regra, "pascoa")
        add(p + timedelta(days=49), "Pentecostes", "50 dias depois da Páscoa: a descida do Espírito Santo sobre os apóstolos.", "pentecostes")
        add(p + timedelta(days=60), "Corpus Christi", "Celebra a eucaristia; em muitas cidades as ruas ganham tapetes de serragem colorida para a procissão.", "corpus")
        if po != p:
            add(po, "Páscoa ortodoxa", "As igrejas ortodoxas calculam a Páscoa pelo calendário juliano, por isso ela costuma cair depois da Páscoa ocidental.", "pascoa-ort")
        natal = date(ano, 12, 25)
        adv = natal - timedelta(days=natal.isoweekday() % 7 + 21)
        add(adv, "Começa o Advento", "Quatro domingos de preparação para o Natal, que abrem o ano litúrgico. A coroa do Advento ganha uma vela acesa a cada domingo.", "advento")
        add(adv - timedelta(days=7), "Cristo Rei", "Último domingo do ano litúrgico católico.", "cristo-rei")
        add(natal, "Natal", "O nascimento de Jesus. A data de 25 de dezembro se firmou em Roma no século 4, perto do solstício de inverno do hemisfério norte.", "natal")
        add(date(ano, 1, 6), "Dia de Reis (Epifania)", "A visita dos Reis Magos (Mateus 2,1-12); no Brasil encerra o ciclo das folias de Reis. A missa da Epifania no Brasil é no domingo entre 2 e 8 de janeiro.", "reis")
        # ---- eventos do Novo Testamento (cada um com a passagem de origem e a idade da festa)
        add(p - timedelta(days=3), "Quinta-feira Santa: a Última Ceia",
            "A ceia de despedida, o lava-pés e a instituição da eucaristia (Mateus 26, Marcos 14, Lucas 22, João 13). "
            "Já era celebrada no século 4, no relato da peregrina Egéria em Jerusalém.", "quinta", BASE_BR)
        add(p + timedelta(days=39), "Ascensão do Senhor (data bíblica)",
            "Quarenta dias depois da Páscoa, Jesus sobe ao céu diante dos discípulos (Lucas 24, Atos 1). "
            "A festa aparece em documentos do começo do século 5; Agostinho já a dizia celebrada em toda parte. "
            "No Brasil a missa da Ascensão passa para o domingo seguinte.", "ascensao", BASE_BR)
        add(p + timedelta(days=42), "Ascensão do Senhor (missa no Brasil)",
            "No Brasil a Ascensão, que cai numa quinta-feira, é celebrada no domingo seguinte (Lucas 24, Atos 1).", "ascensao-br", BASE_BR)
        epif_br = domingo_entre(date(ano, 1, 2), 7)
        batismo = epif_br + timedelta(days=1) if epif_br.day >= 7 else epif_br + timedelta(days=7)
        add(batismo, "Batismo do Senhor",
            "João batiza Jesus no rio Jordão, e o céu se abre (Mateus 3, Marcos 1, Lucas 3). As igrejas do Oriente já lembravam o batismo junto da Epifania, em 6 de janeiro, desde o século 4; "
            "como festa própria no rito romano, no domingo depois da Epifania, é de 1969. No Brasil a Epifania vai ao domingo entre 2 e 8 de janeiro, "
            f"que em {ano} é {epif_br.day}/1, e o Batismo vem no domingo seguinte (ou na segunda, se a Epifania cair em 7 ou 8).", "batismo", BASE_BR)
        add(date(ano, 1, 25), "Conversão de São Paulo",
            "Saulo, perseguidor dos cristãos, cai na estrada de Damasco, fica cego três dias e vira o apóstolo Paulo (Atos 9, 22 e 26; não está nos evangelhos). "
            "A festa nasceu na Gália e aparece com o nome de Conversão no começo do século 8; Roma a adotou por volta de 750.", "paulo", BASE_BR)
        add(date(ano, 2, 2), "Apresentação do Senhor (Candelária)",
            "Quarenta dias depois do nascimento, Maria e José levam o menino ao Templo, e o velho Simeão o chama de \"luz para iluminar as nações\" (Lucas 2,22-40). "
            "Em Jerusalém já se celebrava no século 4; a procissão em Roma veio com o papa Sérgio I (687-701), e a bênção das velas, que deu o nome de Candelária, "
            "só se generalizou por volta do século 11.", "candelaria", BASE_BR)
        anunc = date(ano, 3, 25)
        if p - timedelta(days=7) <= anunc <= p + timedelta(days=7):
            anunc = p + timedelta(days=8)          # Semana Santa ou oitava da Páscoa: segunda depois do 2º domingo da Páscoa
        elif anunc.isoweekday() == 7:
            anunc += timedelta(days=1)             # domingo da Quaresma: passa para a segunda
        add(anunc, "Anunciação do Senhor",
            "O anjo Gabriel anuncia a Maria que ela terá um filho (Lucas 1,26-38). Nove meses antes do Natal. "
            "Aparece no sacramentário atribuído ao papa Gelásio (morto em 496), e os concílios de Toledo (656) e Trulo (692) já a dão como universal. "
            "Quando 25 de março cai na Semana Santa ou na semana da Páscoa, a festa passa para a segunda-feira depois do segundo domingo da Páscoa.", "anunciacao", BASE_BR)
        add(domingo_entre(date(ano, 6, 28), 7), "São Pedro e São Paulo",
            "Os dois apóstolos mortos em Roma: Pedro, o pescador a quem Jesus diz \"tu és Pedro\" (Mateus 16,13-19), e Paulo, o perseguidor convertido. "
            "A festa já está no calendário romano de 354, uma das mais antigas datas de santos. No Brasil vai ao domingo entre 28 de junho e 4 de julho.", "pedro-paulo", BASE_BR)
        add(date(ano, 8, 6), "Transfiguração do Senhor",
            "No alto de um monte, diante de Pedro, Tiago e João, o rosto de Jesus brilha como o Sol e aparecem Moisés e Elias (Mateus 17,1-9, Marcos 9, Lucas 9). "
            "Nasceu no Oriente, provavelmente entre os séculos 4 e 5; no Ocidente o papa Calisto III a estendeu a toda a Igreja em 1456, "
            "pela vitória cristã em Belgrado no dia 6 de agosto daquele ano.", "transfiguracao", BASE_BR)
        add(date(ano, 12, 28), "Santos Inocentes",
            "Herodes manda matar os meninos de Belém, e José foge com Maria e o menino para o Egito (Mateus 2,13-18). "
            "Nenhuma fonte fora de Mateus registra a matança. A festa aparece no sacramentário leonino, do fim do século 5.", "inocentes", BASE_BR)
        add(date(ano, 11, 1), "Dia de Todos os Santos", "Celebra todos os santos, conhecidos ou não.", "santos")
        add(date(ano, 11, 2), "Finados", "Dia de lembrar os mortos, com visitas aos cemitérios.", "finados")
    return out


# ---------------------------------------------------------------- terremotos e lançamentos
def area_terremotos(reg):
    j = busca_json("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson")
    out = []
    for f in j["features"]:
        p, (lon, lat, prof) = f["properties"], f["geometry"]["coordinates"]
        mag = p.get("mag") or 0
        america_sul = -60 < lat < 15 and -85 < lon < -30
        if mag < 6 and not (america_sul and mag >= 4.5):
            continue
        t = datetime.fromtimestamp(p["time"] / 1000, tz=timezone.utc).astimezone(ZoneInfo(FUSO_BR))
        intensidade = "muito forte" if mag >= 7 else ("forte" if mag >= 6 else "moderado")
        out.append(ev(f"sismo-{f['id']}", f"Terremoto de magnitude {br(mag, 1)}: {p.get('place', '')}", t, t + timedelta(minutes=15), descricao=
                      f"Tremor {intensidade} de magnitude {br(mag, 1)} a {br(prof, 0)} km de profundidade, em {p.get('place', '')}"
                      f"{'; o USGS emitiu alerta de tsunami' if p.get('tsunami') else ''}.\n\n"
                      "A escala de magnitude é logarítmica: cada ponto a mais libera cerca de 32 vezes mais energia. A maioria dos grandes terremotos acontece nas bordas das placas tectônicas, "
                      "como o Círculo de Fogo do Pacífico; o Brasil fica no meio da placa Sul-Americana, por isso os tremores aqui são raros e fracos.\n"
                      f"{p.get('url', '')}\n\nBase: USGS, Serviço Geológico dos Estados Unidos."))
    return out


# A fonte dá uma data a todo lançamento, mesmo quando só se sabe o mês ou o ano: põe o último dia à meia-noite UTC, que
# aqui virava 21h da véspera (33 foguetes às 21h de 30/12/2026). net_precision diz o que se sabe de verdade.
PRECISAO_HORA, PRECISAO_DIA = {0, 1, 2}, {3, 4, 5}  # segundo, minuto, hora | manhã, tarde, dia


def area_lancamentos(reg):
    j = busca_json("https://ll.thespacedevs.com/2.2.0/launch/upcoming/?limit=100&mode=normal")
    if j.get("results") and not any(x.get("net_precision") for x in j["results"]):
        raise ValueError("a fonte de foguetes parou de dizer a precisão da data")  # mantém os anteriores e avisa, em vez de esvaziar a área
    out = []
    for x in j.get("results", []):
        try:
            t = datetime.fromisoformat(x["net"].replace("Z", "+00:00")).astimezone(ZoneInfo(FUSO_BR))
        except (KeyError, ValueError):
            continue
        precisao = (x.get("net_precision") or {}).get("id")
        so_dia = precisao in PRECISAO_DIA
        if not so_dia and precisao not in PRECISAO_HORA:
            continue  # só o mês, o trimestre ou o ano: ainda não é um evento com data
        if so_dia:
            t = date.fromisoformat(x["net"][:10])  # o dia como a fonte escreve, sem converter uma hora que não existe
        if not (INI <= (t if so_dia else t.date()) <= FIM):
            continue
        st = (x.get("status") or {}).get("name", "")
        lsp = (x.get("launch_service_provider") or {}).get("name", "")
        pad = x.get("pad") or {}
        missao = x.get("mission") or {}
        foguete = ((x.get("rocket") or {}).get("configuration") or {}).get("full_name", "")
        out.append(ev(f"lanc-{x.get('id', x.get('name'))}", f"Lançamento: {x.get('name', '')}", t, None if so_dia else t + timedelta(minutes=30), dia_todo=so_dia, descricao=
                      f"{lsp} lança o {foguete} de {pad.get('name', '')}, {(pad.get('location') or {}).get('name', '')}. Situação: {st}.\n\n"
                      f"{missao.get('description') or ''}\n\n"
                      + ("O dia está previsto, a hora ainda não saiu. " if so_dia else "") +
                      "Data e hora podem mudar até o último minuto por clima ou problema técnico; a agenda se atualiza todo dia.\n\nBase: The Space Devs, Launch Library 2."))
    return out


# ---------------------------------------------------------------- Wikipédia, NASA e ONS (dados, sem IA)
def area_nestedia(reg):
    out = []
    for i in range(0, 8):
        d = HOJE + timedelta(days=i)
        j = busca_json(f"https://api.wikimedia.org/feed/v1/wikipedia/pt/onthisday/selected/{d:%m}/{d:%d}")
        itens = [x for x in j.get("selected", []) if x.get("text") and x.get("year")][:4]
        if not itens:
            continue
        linhas = []
        for x in itens:
            pg = (x.get("pages") or [{}])[0]
            link = ((pg.get("content_urls") or {}).get("desktop") or {}).get("page", "")
            linhas.append(f"{x['year']}: {x['text']}" + (f"\n{link}" if link else ""))
        out.append(ev(f"nestedia-{d:%Y%m%d}", f"Neste dia: {itens[0]['year']}, {itens[0]['text'][:80]}", d, dia_todo=True, descricao=
                      "\n\n".join(linhas) + "\n\nSeleção de efemérides da Wikipédia em português para esta data. Texto de colaboradores voluntários; os links levam aos artigos, que citam as fontes.\n\nBase: Wikipédia, licença CC BY-SA 4.0."))
    return out


EONET = {"volcanoes": "Vulcão", "severeStorms": "Tempestade", "floods": "Enchente", "drought": "Seca", "landslides": "Deslizamento",
         "tempExtremes": "Temperatura extrema", "dustHaze": "Poeira e névoa", "wildfires": "Incêndio florestal", "seaLakeIce": "Gelo no mar"}
EONET_TXT = {"volcanoes": "Vulcões entram em erupção quando o magma, mais leve que a rocha em volta, sobe e o gás dissolvido nele se expande perto da superfície.",
             "severeStorms": "Ciclones tropicais tiram energia da água do mar acima de 26 °C: o vapor sobe, condensa e libera calor, que alimenta o giro.",
             "wildfires": "Fogo em vegetação depende de três coisas juntas: material seco, calor e vento. Na estação seca, as três se encontram.",
             "floods": "Enchentes acontecem quando chove mais do que o solo absorve e o rio escoa; solo já encharcado ou impermeabilizado piora.",
             "seaLakeIce": "Icebergs se soltam das plataformas de gelo e derivam com as correntes; os maiores são seguidos por satélite durante anos."}


def area_naturais(reg):
    j = busca_json("https://eonet.gsfc.nasa.gov/api/v3/events?status=open&days=10&limit=300")
    out = []
    for x in j.get("events", []):
        cat = ((x.get("categories") or [{}])[0]).get("id", "")
        geo = (x.get("geometry") or [])
        if cat not in EONET or cat == "earthquakes" or not geo:
            continue
        g = geo[-1]
        c = g.get("coordinates") or []
        while c and isinstance(c[0], list):
            c = c[0]
        if len(c) < 2:
            continue
        lon, lat = c[0], c[1]
        if cat == "wildfires" and not (-60 < lat < 15 and -85 < lon < -30):
            continue  # incêndios são centenas por semana: só os da América do Sul
        try:
            d = datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(ZoneInfo(FUSO_BR)).date()
        except (KeyError, ValueError):
            continue
        fonte = "; ".join(sorted({f.get("id", "") for f in x.get("sources", [])})) or "NASA"
        link = ((x.get("sources") or [{}])[0]).get("url", "")
        out.append(ev(f"eonet-{x['id']}", f"{EONET[cat]}: {x.get('title', '')}", d, dia_todo=True, descricao=
                      f"Evento em andamento acompanhado por satélite, perto de {abs(lat):.1f}° {'S' if lat < 0 else 'N'}, {abs(lon):.1f}° {'O' if lon < 0 else 'L'}. Última atualização em {d:%d/%m}.\n\n"
                      f"{EONET_TXT.get(cat, '')}\n{link}\n\nBase: NASA EONET (Earth Observatory Natural Event Tracker); fontes originais: {fonte}."))
    return out[:60]


def area_reservatorios(reg):
    import csv, io
    linhas = []
    for ano in (HOJE.year - 1, HOJE.year) if HOJE.timetuple().tm_yday < 10 else (HOJE.year,):
        t = busca_json(f"https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/ear_subsistema_di/EAR_DIARIO_SUBSISTEMA_{ano}.csv", texto=True)
        linhas += list(csv.DictReader(io.StringIO(t), delimiter=";"))
    serie = {}
    for l in linhas:
        try:
            serie.setdefault(l["ear_data"][:10], {})[l["nom_subsistema"].strip().title()] = float(str(l["ear_verif_subsistema_percentual"]).replace(",", "."))
        except (KeyError, ValueError):
            continue
    if not serie:
        raise RuntimeError("ONS: arquivo sem linhas no formato esperado")
    dias_ = sorted(serie)
    ult = dias_[-1]
    ant = dias_[-8] if len(dias_) > 7 else dias_[0]
    d = date.fromisoformat(ult)
    ordem = sorted(serie[ult], key=lambda k: (0 if k.lower().startswith("sudeste") else 1, k))
    partes = []
    for k in ordem:
        dif = serie[ult][k] - serie.get(ant, {}).get(k, serie[ult][k])
        partes.append(f"{k}: {br(serie[ult][k], 1)}% ({'+' if dif >= 0 else '−'}{br(abs(dif), 1)} pontos em 7 dias)")
    principal = ordem[0]
    return [ev(f"ons-ear-{ult}", f"Reservatórios: {principal} em {br(serie[ult][principal], 1)}%", d, dia_todo=True, descricao=
               f"Energia armazenada nos reservatórios das hidrelétricas em {d:%d/%m}, por subsistema:\n" + "\n".join(partes) +
               "\n\nO número é a energia que a água guardada ainda pode gerar, em porcentagem do máximo. O Sudeste/Centro-Oeste concentra a maior parte da capacidade do país; "
               "quando ele cai, o sistema liga mais térmicas, que custam mais, e é isso que acende as bandeiras tarifárias na conta de luz.\n\n"
               "Base: ONS, Dados Abertos, energia armazenada diária por subsistema.")]


# ---------------------------------------------------------------- textos escritos pelo Claude (tarefas semanais)
SELO = {"sazonal": "", "agenda": "", "confirmar": "Data provável: confira antes de contar com ela."}


BARRADOS = set()  # textos que ficaram fora do site por quebrar uma regra; vão para a issue "falha", não para o catálogo


def uid_texto(aid, d, titulo):
    slug = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode().lower()[:40]
    return f"txt-{aid}-{d:%Y%m%d}-" + "".join(c if c.isalnum() else "-" for c in slug)


def retirados(escopo, aid):
    """UIDs dos textos tirados de propósito (repetidos ou sem sustentação), listados em textos/retirados.json.
    Sem a lista, o site os traz de volta do histórico quando nenhum texto novo cai no mesmo dia."""
    arq = RAIZ / "textos" / "retirados.json"
    try:
        lista = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else []
        return {uid_texto(aid, date.fromisoformat(x["data"]), x["titulo"]) for x in lista if (x["escopo"], x["area"]) == (escopo, aid)}
    except (ValueError, KeyError, TypeError) as ex:
        log(f"[textos/retirados.json] ignorado: {ex}")
        return set()


def textos(escopo, aid, desde=None):
    """Eventos escritos pelas tarefas semanais em textos/<escopo>/*.json para a área aid."""
    pasta = RAIZ / "textos" / escopo
    out = []
    for arq in sorted(pasta.glob("*.json")) if pasta.exists() else []:
        try:
            itens = json.loads(arq.read_text(encoding="utf-8"))
        except ValueError as ex:
            log(f"[textos/{escopo}/{arq.name}] JSON inválido: {ex}")
            continue
        for i, x in enumerate(itens):
            try:
                if x.get("area") != aid or not x.get("titulo") or not x.get("descricao"):
                    continue
                d = date.fromisoformat(str(x["data"]))
                if not ((desde or INI) <= d <= FIM):
                    continue
                if validar.bastidor(x):  # recado da pesquisa não vai a público: o texto espera a correção
                    BARRADOS.add(f"textos/{escopo}/{arq.name}: \"{x['titulo']}\" ficou fora do site por causa da frase \"{validar.bastidor(x)}\"")
                    continue
                selo = SELO.get(x.get("confianca"), "")
                desc = x["descricao"].strip() + (f"\n\n{selo}" if selo else "") + (f"\n\nFonte: {x['fonte']}" if x.get("fonte") else "") + \
                    "\n\nTexto do Claude (IA), com pesquisa."
                uid = uid_texto(aid, d, x["titulo"])
                hora = str(x.get("hora") or "")
                if len(hora) == 5 and hora[2] == ":":
                    t = datetime(d.year, d.month, d.day, int(hora[:2]), int(hora[3:]), tzinfo=ZoneInfo(FUSO_BR))
                    out.append(ev(uid, x["titulo"][:120], t, t + timedelta(minutes=int(x.get("duracao_min") or 30)), desc))
                else:
                    out.append(ev(uid, x["titulo"][:120], d, descricao=desc, dia_todo=True))
            except (ValueError, KeyError, TypeError) as ex:
                log(f"[textos/{escopo}/{arq.name}] item {i} ignorado: {ex}")
    return out


CALC = {"lua": area_lua, "ceu": area_ceu, "sol": area_sol, "estacoes": area_estacoes, "feriados": area_feriados,
        "judaico": area_judaico, "islamico": area_islamico, "chines": area_chines, "hindu": area_hindu,
        "vedico": area_vedico, "ayurveda": area_ayurveda, "jyotish": area_jyotish, "rodadoano": area_rodadoano, "maia": area_maia, "persa": area_persa, "japones": area_japones, "budista": area_budista, "etiope": area_etiope, "bahai": area_bahai, "andina": area_andina, "egito": area_egito, "asia": area_asia, "tecnologia": area_tecnologia, "saude": area_saude,
        "economia": area_economia, "investidor": area_investidor, "clima": area_clima, "ar": area_ar, "aves": area_aves,
        "liturgia": area_liturgia, "terremotos": area_terremotos, "lancamentos": area_lancamentos,
        "nestedia": area_nestedia, "naturais": area_naturais, "reservatorios": area_reservatorios}
AO_VIVO = {"tecnologia", "economia", "investidor", "clima", "ar", "aves", "terremotos", "lancamentos", "nestedia", "naturais", "reservatorios"}  # acumulam histórico e mantêm o anterior se a fonte cair


# ---------------------------------------------------------------- saída
# Carimbo da geração em todos os eventos. Com um carimbo fixo (era 1/1/2026), o Google Agenda nunca atualizava um evento que
# já tinha importado: a homilia nova do Natal, o horário novo das festas e a previsão do tempo ficavam na versão de novembro.
# SEQUENCE cresce a cada geração (minutos desde 1/1/2026), que é o sinal que os aplicativos de calendário usam para trocar o evento.
DTSTAMP = datetime.now(timezone.utc).replace(second=0, microsecond=0)
SEQUENCIA = int((DTSTAMP - datetime(2026, 1, 1, tzinfo=timezone.utc)).total_seconds() // 60)


# O mesmo fenômeno marcado por várias áreas (a Lua cheia na Lua e no Uposatha; o equinócio nas Estações, na Roda do Ano,
# no Nowruz, nos termos chineses e nas micro-estações japonesas) recebe uma chave comum, X-AGENDA-FENOMENO.
# O link pessoal junta os eventos com a mesma chave num só. A chave vem do instante astronômico, não do texto.
_SOL = None


def _sol():
    global _SOL
    if _SOL is None:
        _SOL = [(ephem.Date(t).datetime().replace(tzinfo=timezone.utc), k * 5) for t, k in cruzamentos(5, ate=FIM_ANO + timedelta(days=40))]
    return _SOL


FASE_CHAVE = {"lua nova": "nova", "quarto crescente": "crescente", "lua cheia": "cheia", "quarto minguante": "minguante"}


LUNISSOLAR = {"ano-novo-lunar": ("ano-novo chinês", "seollal", "tết nguyên"), "meio-outono": ("meio do outono", "chuseok"),
              "vijaya-dashami": ("dussehra", "dashain"), "noite-de-lakshmi": ("diwali", "tihar")}


def fenomeno(e):
    uid, tit = e["uid"], e["titulo"].lower()
    if uid.startswith("lua-") or uid.startswith(("bud-upo-", "bud-vesak-")):  # fases da Lua: pelo dia local da fase
        fase = "cheia" if uid.startswith("bud-vesak-") else next((v for k, v in FASE_CHAVE.items() if k in tit), None)
        return f"lua-{fase}-{e['inicio'][:10].replace('-', '')}" if fase else None
    for chave, nomes in LUNISSOLAR.items():  # o mesmo dia lunar em países vizinhos: ano-novo, Meio do Outono e Chuseok
        if e["dia_todo"] and any(n in tit for n in nomes):
            return f"{chave}-{e['inicio'][:10].replace('-', '')}"
    if not e["dia_todo"] and not uid.startswith(("sol-nasce-", "sol-poe-")):  # (nascer e pôr do sol podem coincidir por acaso) solstícios, equinócios e os pontos de 5 em 5 graus do Sol: pelo instante
        ini = datetime.fromisoformat(e["inicio"]).astimezone(timezone.utc)
        for u, lon in _sol():
            if abs((u - ini).total_seconds()) <= 600:  # o equinócio do PyEphem e o cruzamento calculado aqui diferem uns 4 minutos
                return f"sol{lon:03d}-{u:%Y%m%d}"
    if eh_eco(e):  # o mesmo evento na tradição e na área de tema
        return f"eco-{e['uid']}"
    return None


def com_fio(por_area):
    """Quando áreas diferentes marcam o mesmo fenômeno, cada evento diz como as outras contam. Só entra o que tem a mesma
    chave de fenômeno (o mesmo instante do Sol, a mesma fase da Lua, o mesmo dia lunar): cair na mesma data não basta.
    por_area: {nome da área: eventos}. Devolve no mesmo formato, sem mexer nos originais."""
    grupos = {}
    for nome, evs in por_area.items():
        for e in evs:
            f = fenomeno(e)
            if f and not f.startswith("eco-") and not e.get("eco"):
                grupos.setdefault(f, []).append((nome, e))
    out = {}
    for nome, evs in por_area.items():
        out[nome] = []
        for e in evs:
            f = fenomeno(e)
            outras = [] if e.get("eco") else [f"{n}: {x['titulo']}" for n, x in grupos.get(f, []) if n != nome]
            if outras:
                abre = ("No mesmo instante do Sol" if f.startswith("sol") else "Na mesma Lua" if f.startswith("lua-") else "No mesmo dia lunar")
                fio = f"{abre}, outras contagens marcam:\n" + "\n".join(outras)
                d, i = e["descricao"], e["descricao"].rfind("\n\nBase:")
                e = dict(e, descricao=(d[:i] + "\n\n" + fio + d[i:]) if i >= 0 else (d + "\n\n" + fio).strip())
            out[nome].append(e)
    return out


def para_ics(eventos, nome_cal, descricao):
    cal = Calendar()
    cal.add("prodid", "-//Agenda do Mundo//PT-BR")
    cal.add("version", "2.0")
    cal.add("calscale", "GREGORIAN")
    cal.add("x-wr-calname", nome_cal)
    cal.add("x-wr-caldesc", descricao)
    cal.add("x-wr-timezone", FUSO_BR)
    cal.add("refresh-interval", timedelta(hours=12), parameters={"VALUE": "DURATION"})
    cal.add("x-published-ttl", "PT12H")
    for e in eventos:
        v = Event()
        uid = unicodedata.normalize("NFKD", e["uid"]).encode("ascii", "ignore").decode().replace(" ", "_")
        v.add("uid", uid + "@agenda-do-mundo")
        v.add("dtstamp", DTSTAMP)
        v.add("last-modified", DTSTAMP)
        v.add("sequence", SEQUENCIA)
        v.add("summary", e["titulo"])
        v.add("description", e["descricao"])
        if e["dia_todo"]:
            v.add("dtstart", date.fromisoformat(e["inicio"]))
            v.add("dtend", date.fromisoformat(e["fim"]))
        else:
            v.add("dtstart", datetime.fromisoformat(e["inicio"]).astimezone(timezone.utc))
            v.add("dtend", datetime.fromisoformat(e["fim"]).astimezone(timezone.utc))
        v.add("transp", "TRANSPARENT")
        fen = fenomeno(e)
        if fen:
            v.add("x-agenda-fenomeno", fen)
        cal.add_component(v)
    return cal.to_ical()


def chave_ordem(e):
    s = e["inicio"]
    return s if "T" in s else s + "T00:00"


# Áreas cujo conteúdo muda de verdade de uma cidade para outra. Quem acompanha duas cidades assina tudo de uma
# e só estas da outra, para não ver em dobro o que é igual nas duas (Lua, culturas, economia, natureza da região).
SO_DAQUI = {"sol", "clima", "ar", "aves"}
SITE = os.environ.get("SITE_URL", "https://luisfcblanco.github.io/agenda-do-mundo")


def acumula(aid):
    return aid in AO_VIVO or aid not in CALC


def anterior(lugar_id, aid):
    """Eventos publicados na última geração, lidos do próprio site (só áreas que acumulam histórico)."""
    if not acumula(aid) or os.environ.get("SEM_ANTERIOR") or os.environ.get("SEM_REDE"):
        return []
    try:
        return busca_json(f"{SITE}/feeds/{lugar_id}/{aid}.json")
    except Exception:
        return []


# Ecos: um evento de tradição que também é assunto de uma área de tema aparece lá, com o mesmo UID e o emoji da
# tradição. Quem marcou só Céu recebe o retorno de Sírius dos egípcios; quem marcou as duas áreas vê um evento só,
# porque o link pessoal junta os iguais. Entra só o que o texto do próprio evento já sustenta.
ECOS = {
    "ceu": [("egito", "Sírius reaparece"), ("persa", "Tirgan")],
    "historia": [("asia", "reis Hùng"), ("asia", "Ekushey"), ("asia", "Poson"), ("etiope", "Meskel"), ("andina", "Inti Raymi em Cusco"), ("andina", "Qhapaq Raymi")],
    "gastronomia": [("etiope", "Fasika"), ("persa", "Shab-e Yalda"), ("chines", "Barco-Dragão"), ("chines", "Meio do Outono"), ("asia", "Tết")],
    "letras": [("asia", "Hangeul"), ("asia", "Ekushey")],
    "esporte": [("asia", "Naadam")],
    "campo": [("andina", "Pachamama")],
}
PREFIXOS_TRADICAO = ("eti", "andina", "egito", "persa", "chi-", "copta", "asia-")
_ECO_CACHE = {}
BRASIL = {"id": "brasil", "nome": "Brasil", "tz": FUSO_BR, "lat": -15.7797, "lon": -47.9297, "uf": "DF"}


def eh_eco(e):
    return e["uid"].startswith(PREFIXOS_TRADICAO) and any(t in e["titulo"] for lst in ECOS.values() for _, t in lst)


def ecos(aid, lugar, local):
    out = []
    areas = {a["id"]: a for a in CFG["areas"]}
    for trad, trecho in ECOS.get(aid, []):
        ta = areas[trad]
        if ta["escopo"] == "local" and not local:
            continue  # tradição calculada por cidade só ecoa numa área de tema também por cidade
        fonte = lugar if ta["escopo"] == "local" else BRASIL
        chave = (trad, fonte["id"])
        if chave not in _ECO_CACHE:
            try:
                _ECO_CACHE[chave] = CALC[trad](fonte)
            except Exception as ex:
                log(f"[{fonte['id']}/{aid}] eco de {trad} não saiu: {type(ex).__name__}: {ex}")
                _ECO_CACHE[chave] = []
        out += [dict(e, titulo=f"{ta['emoji']} {e['titulo']}", eco=trad) for e in _ECO_CACHE[chave] if trecho in e["titulo"]]
    return out


def sem_repetir(eventos):
    vistos, out = set(), []
    for e in eventos:
        if e["uid"] not in vistos:
            vistos.add(e["uid"])
            out.append(e)
    return out


def com_emoji(eventos, emoji):
    return [e if e.get("eco") else dict(e, titulo=f"{emoji} {e['titulo']}") for e in eventos]


SIGNOS = ["Áries", "Touro", "Gêmeos", "Câncer", "Leão", "Virgem", "Libra", "Escorpião", "Sagitário", "Capricórnio", "Aquário", "Peixes"]


def ceu_do_ano(d, sideral=False):
    """O céu da noite do dia d, calculado todo ano: fase e brilho da Lua às 21h e o signo do Sol (tropical; sideral de Lahiri nas tradições da Índia)."""
    t = ephem.Date(datetime(d.year, d.month, d.day, 21, tzinfo=TZ).astimezone(timezone.utc))
    lua = ephem.Moon(t)
    ilum = round(lua.phase)
    cresce = ephem.next_full_moon(t) < ephem.next_new_moon(t)
    fase = "cheia" if ilum >= 97 else "nova" if ilum <= 3 else ("crescente" if cresce else "minguante")
    signo = SIGNOS[int(lon_sol(t) // 30) % 12]
    sol = f"o Sol está em {signo} no zodíaco tropical"
    if sideral:
        sol += f" e em {SIGNOS[int(((lon_sol(t) - ayanamsa(t)) % 360) // 30)]} no sideral de Lahiri, o usado na Índia"
    return (f"O céu deste ano: na noite de {d:%d/%m/%Y}, a Lua está {fase}, com {ilum}% do disco iluminado, "
            f"e {sol} (calculado pela Agenda com PyEphem).")


# O céu de quando o fato teria acontecido, nos casos em que a data permite um cálculo. Datas de eclipses: catálogo da NASA
# (Espenak e Meeus); conjunção de 7 a.C. e posição do equinócio: calculadas com PyEphem.
CEU_DE_ENTAO = {
    "inocentes": ("O céu de então: Flávio Josefo conta (Antiguidades Judaicas, livro 17) que houve um eclipse da Lua pouco antes da morte de Herodes, "
                  "e é esse eclipse que os historiadores usam para datar o rei e, com ele, a infância de Jesus. Há dois candidatos no catálogo de eclipses da NASA: "
                  "um parcial em 13 de março de 4 a.C., a data mais aceita, e um total em 10 de janeiro de 1 a.C. "
                  "A matança dos meninos, se aconteceu, foi antes desse eclipse."),
    "natal": ("O céu de então: em 7 a.C., Júpiter e Saturno passaram três vezes a cerca de um grau um do outro, em 29 de maio, 1º de outubro e 6 de dezembro, "
              "na constelação de Peixes. Kepler propôs no século 17 que essa conjunção tripla fosse a estrela dos magos; é a hipótese mais conhecida, "
              "ao lado de um cometa ou de uma nova, e nenhuma está provada. Pela precessão do eixo da Terra, foi também nessa época que o ponto do equinócio de março "
              "saiu da constelação de Áries e entrou na de Peixes, onde ainda está: a chamada Era de Peixes, que Carl Jung ligou ao peixe como símbolo cristão."),
    "pascoa": ("O céu de então: os evangelhos põem a crucificação perto da Páscoa judaica, que cai na Lua cheia, e os astrônomos calcularam as datas possíveis. "
               "As mais citadas são 7 de abril do ano 30 e 3 de abril do ano 33. Em 3 de abril de 33 houve um eclipse parcial da Lua (catálogo da NASA), "
               "e Colin Humphreys e Graeme Waddington (Nature, 1983) calcularam que a Lua teria nascido em Jerusalém ainda eclipsada, avermelhada, "
               "o que eles ligam à Lua em sangue citada por Pedro em Atos 2,20. É hipótese, discutida entre historiadores."),
    "batismo": ("O céu de então não ficou registrado. Lucas (3,1) põe o começo da pregação de João Batista no 15º ano do imperador Tibério, "
                "o que dá 28 ou 29 d.C. O céu que se abre e a pomba fazem parte do relato, sem um fenômeno que se possa calcular."),
    "paulo": ("O céu de então: Atos (22,6 e 26,13) fala de uma luz do céu ao meio-dia, mais forte que o Sol, por volta de 34 d.C. "
              "Em 2015, o cientista planetário William Hartmann propôs, na revista Meteoritics & Planetary Science, que tivesse sido a explosão de um bólido no ar, "
              "como a de Cheliabinsk, na Rússia, em 2013. O astrônomo do Vaticano Guy Consolmagno achou a hipótese muito improvável: não há cratera nem meteorito."),
    "candelaria": ("O céu de então: o 2 de fevereiro fica 40 dias depois do Natal, o prazo da purificação depois de um parto na Lei de Moisés (Lucas 2,22). "
                   "No céu, é perto do meio do caminho entre o solstício de dezembro e o equinócio de março: calculando com o PyEphem, no ano 30 o Sol chegava a esse ponto "
                   "por volta de 5 de fevereiro do calendário juliano, e hoje chega por volta de 4 de fevereiro. No norte da Europa, a mesma época era o Imbolc celta, festa da luz que volta."),
    "anunciacao": ("O céu de então: no calendário de Júlio César, 25 de março era o dia oficial do equinócio. O equinócio de verdade já caía antes: calculando com o PyEphem, "
                   "no ano 1 e no ano 30 ele aconteceu em 22 de março do calendário juliano. Agostinho, no começo do século 5, registra a crença de que Jesus foi concebido "
                   "num 25 de março, o mesmo dia em que morreu (A Trindade, livro 4, capítulo 5); contando nove meses dali se chega ao 25 de dezembro."),
    "quinta": ("O céu de então: a ceia é ligada à Páscoa judaica, que cai na Lua cheia, e as datas mais citadas para ela são quinta, 6 de abril do ano 30, "
               "ou quinta, 2 de abril do ano 33. Calculando com o PyEphem para Jerusalém, nas duas noites a Lua estava com mais de 99% do disco iluminado: "
               "a ceia aconteceu, nas duas hipóteses, sob a Lua cheia."),
    "ascensao": ("O céu de então: contando 40 dias a partir das duas datas mais citadas da ressurreição, a Ascensão cairia em 18 de maio do ano 30 ou em 14 de maio do ano 33. "
                 "Calculando com o PyEphem, nos dois casos o Sol estava em Touro e a Lua era uma foice minguante, com menos de 10% iluminados, perto da Lua nova."),
    "pedro-paulo": ("O céu de então: a tradição põe a morte de Pedro e de Paulo em Roma na perseguição de Nero, que começou depois do grande incêndio de 64. "
                    "Tácito conta que houve quem notasse o começo do fogo em 19 de julho; calculando com o PyEphem, a Lua tinha ficado cheia dois dias antes e ainda clareava a noite, "
                    "com mais de 90% do disco. No fim daquele ano, segundo Tácito (Anais 15,47), apareceu um cometa, sinal que Nero costumava expiar com sangue nobre."),
    "transfiguracao": ("O céu de então não ficou registrado. Lucas (9,32) conta que Pedro e os outros estavam pesados de sono, o que dá à cena um tom de noite. "
                       "A data de 6 de agosto vem do Oriente e foi estendida a toda a Igreja latina em 1457, pelo papa Calisto 3º."),
    "gita": ("O céu de então: Aryabhata, no ano 499, contou que a Kali Yuga, a idade escura que segundo a tradição começa depois da guerra de Kurukshetra e da partida de Krishna, "
             "teve início à meia-noite de Ujjain entre 17 e 18 de fevereiro de 3102 a.C. Parte da tradição diz que os planetas estavam alinhados nesse momento. "
             "Calculando com o PyEphem, não estavam: Sol, Mercúrio e Saturno ficavam perto um do outro, mas a Lua e Marte estavam do lado oposto do céu, e os sete se espalhavam "
             "por quase 200 graus. A data é uma conta de calendário feita muito depois, e os estudiosos propõem datas bem diferentes para a guerra."),
    "tao": ("O céu de então: um calendário dos meses do século 3 a.C., guardado no Livro dos Ritos, diz que no segundo mês do inverno o Sol está na mansão Dou, "
            "a Concha do Sul, estrelas que hoje chamamos de Sagitário. Calculando com o PyEphem, no solstício de 240 a.C. o Sol estava mesmo no fim da Dou. "
            "Pela precessão do eixo da Terra, no solstício de hoje ele ainda nem chegou à primeira estrela dela: está uns 11 graus antes. "
            "Foi comparando posições assim que o astrônomo chinês Yu Xi, no ano 336, percebeu que o ponto do solstício anda entre as estrelas, cerca de um grau a cada 50 anos."),
    "genesis": ("O céu de então: Gênesis (1,14) dá aos luzeiros o papel de sinais para as estações, os dias e os anos. No tempo do Templo, o mês judaico não vinha de uma tabela: "
                "testemunhas que viam a primeira Lua crescente iam ao tribunal em Jerusalém, e só depois do depoimento o mês era declarado (Mishná, Rosh Hashaná, capítulo 2). "
                "O 15 de Shevat era a Lua cheia contada a partir de um olhar humano. O calendário calculado de hoje é atribuído pela tradição a Hillel 2º, por volta de 359 d.C."),
    "alcorao": ("O céu de então: o Alcorão (2,189) responde a quem pergunta sobre as luas novas: são marcas do tempo para as pessoas. Antes do islã, os árabes intercalavam meses, "
                "na leitura mais comum, para manter as festas nas mesmas estações; o Alcorão (9,36 e 37) condenou esse adiamento, e desde então o Ramadã anda pelas estações "
                "e dá a volta no ano solar em cerca de 33 anos. A primeira revelação, por volta de 610, aconteceu na caverna do monte Hira, perto de Meca, numa noite de Ramadã "
                "cuja data exata não se conhece."),
    "popolvuh": ("O céu de então: no Popol Vuh, o mundo de antes não tinha sol, e a primeira aurora é anunciada pela estrela da manhã, Vênus, que os ancestrais K’iche’ veem "
                 "antes de o Sol nascer. Os maias acompanhavam Vênus de perto: a tabela de Vênus do Códice de Dresden segue o ciclo de 584 dias do planeta e corrige o erro "
                 "que ele acumula, uma correção que o historiador Gerardo Aldana (Universidade da Califórnia em Santa Bárbara, 2016) situa em Chichén Itzá, entre 800 e 1000 d.C."),
    "exodo": ("O céu de então: o Êxodo (12,2) faz da Lua o relógio, este mês será para vocês o primeiro dos meses, e a ceia é na Lua cheia do dia 14. "
              "Fora da Bíblia, a primeira menção a Israel é a estela do faraó Merneptah, de por volta de 1208 a.C. Em 2017, Colin Humphreys e Graeme Waddington "
              "(Astronomy & Geophysics) propuseram que o Sol parado em Gibeon, no livro de Josué, que continua a história do Êxodo, fosse o eclipse anular de 30 de outubro "
              "de 1207 a.C., o único visível em Canaã entre 1500 e 1050 a.C. É hipótese."),
    "buda": ("O céu de então: na tradição zen, Siddhartha despertou de madrugada ao ver a estrela da manhã, Vênus, depois de uma noite inteira sentado; é a cena lembrada "
             "no Rohatsu japonês, em 8 de dezembro. O Vesak junta nascimento, despertar e morte na Lua cheia de maio. O ano é incerto: a tradição Theravada conta a morte "
             "do Buda em 544 ou 543 a.C., e muitos historiadores hoje preferem por volta de 400 a.C."),
    "nowruz": ("O céu de então: em 15 de março de 1079, o sultão Malik Shah adotou o calendário Jalali, preparado por uma comissão de astrônomos da qual fazia parte "
               "o poeta e matemático Omar Khayyam. Nele o ano começa no equinócio de março, como no calendário oficial do Irã de hoje, que descende dele."),
    "diwali": ("O céu de então: a astrologia da Índia conta o zodíaco pelas estrelas (sideral), e a ocidental pelas estações (tropical). Calculando com o PyEphem, a estrela Spica, "
               "que ancora o zodíaco sideral de Lahiri, ficava exatamente no começo de Libra tropical por volta do ano 285: os dois zodíacos coincidiam. "
               "Nessa época, o Sol em Tula, onde a tradição o considera mais fraco, era o Sol logo depois do equinócio de setembro, quando no norte as noites passam a ser "
               "mais longas que os dias. Hoje, pela precessão, os dois zodíacos estão separados por uns 24 graus."),
}
CEU_DINAMICO = set(CEU_DE_ENTAO)  # aprovado por Luís em 19/12/2026 ("Quero", "Estender"): toda homilia com céu do ano calculado + céu de então
CEU_SIDERAL = {"gita", "diwali", "buda"}  # tradições da Índia: signo sideral também

# A Lua de então, para comparar com a deste ano (porcentagens calculadas com PyEphem em 19/12/2026, ou fixas pela regra da festa).
LUA_DE_ENTAO = {
    "quinta": "na noite da ceia, nas duas datas possíveis (anos 30 e 33), a Lua estava cheia, com mais de 99%",
    "ascensao": "nas Ascensões das datas mais citadas (anos 30 e 33), a Lua era uma foice com menos de 10%",
    "pedro-paulo": "na noite em que começou o incêndio de Roma, em 64, a Lua tinha mais de 90%",
    "pascoa": "nos domingos de Páscoa das datas mais citadas, a Lua tinha 92% (ano 30) ou 98% (ano 33)",
    "exodo": "na ceia do Êxodo, no dia 14 do primeiro mês, a regra põe a Lua cheia",
    "genesis": "no 15 de Shevat, contado a partir da Lua crescente vista pelas testemunhas, a Lua estava cheia",
    "buda": "na Lua cheia em que a tradição põe o nascimento, o despertar e a morte do Buda, a Lua estava inteira",
    "diwali": "na Lua nova do mês Kartika, a noite da festa não tem Lua",
    "gita": "no Ekadashi, o 11º dia da Lua crescente, a Lua passa de três quartos",
    "alcorao": "na 27ª noite de um mês que começa na primeira Lua crescente, a conta tradicional espera uma Lua minguante e fina",
}


def _sep(a, b):
    return math.degrees(float(ephem.separation(a, b)))


def comparacao(chave, d):
    """Frase que compara o céu deste ano com o céu de então, calculada para a data d."""
    t = ephem.Date(datetime(d.year, d.month, d.day, 21, tzinfo=TZ).astimezone(timezone.utc))
    frases = []
    if chave in LUA_DE_ENTAO:
        frases.append(f"Compare: {LUA_DE_ENTAO[chave]}; nesta noite ela tem {round(ephem.Moon(t).phase)}%.")
    if chave == "natal":
        j, sa = ephem.Jupiter(t), ephem.Saturn(t)
        frases.append(f"Compare: neste Natal, Júpiter e Saturno estão a {round(_sep(j, sa))} graus um do outro no céu; em 7 a.C. chegaram a cerca de 1 grau.")
    if chave == "tao":
        s0 = ephem.next_solstice(ephem.Date(datetime(d.year, 12, 1)))
        sol, phi = ephem.Sun(s0), ephem.FixedBody()
        phi._ra, phi._dec, phi._epoch = "18:45:39.4", "-26:59:27", ephem.J2000  # phi Sagittarii, primeira estrela da Dou
        phi.compute(s0)
        dif = math.degrees(float(phi.ra) - float(sol.ra)) * math.cos(float(phi.dec))
        frases.append(f"Compare: no solstício deste ano o Sol fica uns {round(dif)} graus antes da primeira estrela da Dou; em 240 a.C. ele estava dentro dela.")
    if chave == "anunciacao":
        eq = local(ephem.next_equinox(ephem.Date(datetime(d.year, 3, 1))))
        frases.append(f"Compare: neste ano o equinócio de março foi em {eq:%d/%m} às {hm(eq)}, e não no 25 de março do calendário de Júlio César.")
    if chave == "candelaria":
        for tt, k in cruzamentos(45, ate=date(d.year, 3, 1)):
            q = local(tt)
            if k == 7 and q.year == d.year:  # 315°: meio do caminho entre o solstício de dezembro e o equinócio de março
                frases.append(f"Compare: neste ano o Sol chega ao meio do caminho em {q:%d/%m} às {hm(q)}; no ano 30 chegava por volta de 5 de fevereiro.")
    if chave == "nowruz":
        eq = local(ephem.next_equinox(ephem.Date(datetime(d.year, 3, 1))))
        te = eq.astimezone(TEERA)
        frases.append(f"Compare: neste ano o equinócio é às {hm(eq)} de {eq:%d/%m} aqui, {hm(te)} em Teerã, e a regra do calendário Jalali de 1079 ainda decide o dia do ano novo.")
    if chave in ("popolvuh", "buda"):
        v, so = ephem.Venus(t), ephem.Sun(t)
        along = (math.degrees(float(ephem.Ecliptic(v).lon) - float(ephem.Ecliptic(so).lon)) + 180) % 360 - 180
        if abs(along) < 10:
            frases.append("Nesta data Vênus está perto demais do Sol para ser vista.")
        else:
            frases.append(f"Nesta data Vênus aparece como estrela {'da manhã, antes do nascer do Sol' if along < 0 else 'da tarde, depois do pôr do Sol'}.")
    return " ".join(frases)


def ceu_completo(chave, d):
    """O céu deste ano, a comparação com o céu de então e o céu de então."""
    comp = comparacao(chave, d)
    return ceu_do_ano(d, chave in CEU_SIDERAL) + (" " + comp if comp else "") + "\n\n" + CEU_DE_ENTAO[chave]


HOMILIA_REGRAS = [  # (área, pedaço do título ou do uid, começo da data, chave em textos/homilias/homilias.json), aprovadas por Luís em 18/12/2026.
    # Cada texto cita o céu daquele ano, então vale só para a data em que foi escrito.
    ("chines", "Dongzhi", "2026-12-21", "tao"), ("judaico", "Tu BiShvat", "2027-01-23", "genesis"), ("judaico", "Pessach", "2027-04-22", "exodo"),
    ("islamico", "Laylat al-Qadr", "2027-03", "alcorao"), ("maia", "maia-8batz-", "2027-03-09", "popolvuh"), ("budista", "Vesak", "2027-05-20", "buda"),
    ("persa", "persa-nowruz-", "2027-03", "nowruz"), ("hindu", "Diwali, a festa das luzes", "2027-10", "diwali")]  # festas aprovadas em 19/12/2026


def com_homilia(aid, eventos):
    """Põe a homilia em camadas na descrição dos eventos que têm uma (antes da linha Base, se houver).
    Homilia dinâmica (CEU_DINAMICO) vale todo ano e ganha o céu daquele ano e o céu de então; as outras só na data em que foram escritas."""
    regras = [(trecho, data, chave) for a, trecho, data, chave in HOMILIA_REGRAS if a == aid and HOMILIAS.get(chave)]
    if not regras:
        return eventos
    for e in eventos:
        for trecho, data, chave in regras:
            ini = e.get("inicio", "")
            if ((trecho in e.get("titulo", "") or e.get("uid", "").startswith(trecho)) and (chave in CEU_DINAMICO or ini.startswith(data))
                    and "Homilia:" not in e.get("descricao", "")):
                d, hom = e.get("descricao", ""), HOMILIAS[chave]
                if chave in CEU_DINAMICO:
                    hom += "\n\n" + ceu_completo(chave, date.fromisoformat(ini[:10]))
                i = d.rfind("\n\nBase:")
                e["descricao"] = (d[:i] + "\n\n" + hom + d[i:]) if i >= 0 else (d + "\n\n" + hom).strip()
    return eventos


def gerar_area(area, lugar, escopo_textos, catalogo):
    """Calcula uma área para um lugar, junta os textos do Claude e grava .json e .ics. Devolve os eventos."""
    global TZ
    TZ = ZoneInfo(lugar.get("tz", FUSO_BR))
    aid = area["id"]
    pasta = SAIDA / lugar["id"]
    pasta.mkdir(parents=True, exist_ok=True)
    arq_json = pasta / f"{aid}.json"
    antigos = json.loads(arq_json.read_text(encoding="utf-8")) if arq_json.exists() else anterior(lugar["id"], aid)
    ok, novos = True, []
    if aid in CALC:
        try:
            novos = com_homilia(aid, CALC[aid](lugar))
            if aid == "lancamentos":  # adiado ou sem data firme não fica no dia antigo: do passado, só o que tinha data de verdade
                antigos = [e for e in antigos if (e["inicio"][:10] < HOJE.isoformat() if e["dia_todo"] else datetime.fromisoformat(e["inicio"]) <= AGORA)
                           and "Situação: To Be Determined" not in e["descricao"]]
        except Exception as ex:
            ok = False
            log(f"[{lugar['id']}/{aid}] não atualizou: {type(ex).__name__}: {ex}")
            catalogo["avisos"].append(f"{lugar['id']}/{aid}: {type(ex).__name__}: {ex}")
    extra = textos(escopo_textos, aid) if escopo_textos else []
    if area.get("nacional_tambem") and escopo_textos and escopo_textos != "brasil":
        extra = textos("brasil", aid) + extra  # área regional que também leva os textos do Brasil inteiro
    extra += ecos(aid, lugar, area["escopo"] == "local")
    if acumula(aid):
        limite = (HOJE - timedelta(days=30)).isoformat()
        # Um texto reescrito (a prévia de um jogo que virou resultado, uma notícia atualizada) muda de título e, com ele,
        # de UID. Por isso, num dia que os textos atuais já cobrem, a versão antiga sai em vez de ficar duplicada.
        reescritos = {e["inicio"][:10] for e in extra if not e.get("eco")}
        fora = retirados(escopo_textos, aid)
        if area.get("nacional_tambem"):
            fora |= retirados("brasil", aid)
        junto = {e["uid"]: e for e in antigos if e["inicio"][:10] >= limite and e["uid"] not in fora
                 and not (e["uid"].startswith("txt-") and validar.bastidor(e))
                 and not (e["uid"].startswith("txt-") and e["inicio"][:10] in reescritos)}
        junto.update({e["uid"]: e for e in novos + extra})
        eventos = list(junto.values())
    else:
        eventos = (novos if ok else antigos) + extra
    eventos.sort(key=chave_ordem)
    if not eventos:
        return []
    if acumula(aid):  # só quem acumula histórico precisa do .json publicado
        arq_json.write_text(json.dumps(eventos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (pasta / f"{aid}.ics").write_bytes(para_ics(com_emoji(eventos, area.get("emoji", "")), f"{area['emoji']} {area['nome']} · {lugar['nome']}", f"{area['resumo']} Agenda do Mundo."))
    prox = [e for e in eventos if e["inicio"][:10] >= HOJE.isoformat()]
    catalogo["feeds"].setdefault(lugar["id"], {})[aid] = {"n": len(eventos), "atualizado": ok,
                                                          "proximos": [{"titulo": e["titulo"], "inicio": e["inicio"]} for e in prox[:3]]}
    return eventos


def confere_textos():
    """Regras de validar.py aplicadas a todos os textos, para a issue "falha". Nunca derruba a geração."""
    try:
        caminhos = validar.arquivos()
        achados = [p for p in validar.conferir(caminhos) if "frase de bastidor" not in p]  # essas já saem em textos()
        return [a.replace(str(RAIZ) + os.sep, "") for a in sorted(BARRADOS) + achados + validar.repetidos(caminhos) + validar.sem_texto(HOJE)]
    except Exception as ex:
        log(f"[textos] conferência não rodou: {type(ex).__name__}: {ex}")
        return sorted(BARRADOS) + [f"conferência dos textos não rodou: {type(ex).__name__}: {ex}"]


def main():
    catalogo = {"projeto": CFG["projeto"], "gerado_em": AGORA.astimezone(ZoneInfo(FUSO_BR)).isoformat(timespec="minutes"),
                "regioes": CFG["regioes"], "macros": CFG["macros"], "grupos": CFG["grupos"],
                "areas": [{k: a[k] for k in ("id", "nome", "grupo", "escopo", "resumo", "fonte", "emoji", "alcance")} for a in CFG["areas"]],
                "servico": CFG.get("servico_url", ""), "feeds": {}, "avisos": []}
    brasil = {"id": "brasil", "nome": "Brasil", "tz": FUSO_BR, "lat": -15.7797, "lon": -47.9297, "uf": "DF"}
    por_lugar = {}
    for area in [a for a in CFG["areas"] if a["escopo"] == "nacional" or a.get("nacional_tambem")]:
        por_lugar.setdefault("brasil", {})[area["id"]] = gerar_area(area, brasil, "brasil", catalogo)
    for mid, mnome in CFG["macros"].items():
        lugar = {"id": mid, "nome": mnome, "tz": FUSO_BR}
        for area in [a for a in CFG["areas"] if a["escopo"] == "regional"]:
            por_lugar.setdefault(mid, {})[area["id"]] = gerar_area(area, lugar, mid, catalogo)
    gslug = {g: unicodedata.normalize("NFKD", g).encode("ascii", "ignore").decode().lower().replace(",", "").replace(" ", "-") for g in CFG["grupos"]}
    catalogo["grupos_id"] = gslug
    livro_areas, areas_serie = {}, {}
    for reg in CFG["regioes"]:
        tudo, grupos, daqui, da_area = [], {}, [], {}
        for area in CFG["areas"]:
            if area["escopo"] == "local":
                evs = gerar_area(area, reg, None, catalogo)
            elif area["escopo"] == "regional":
                evs = por_lugar.get(reg.get("macro") or "", {}).get(area["id"], [])
            elif reg.get("pais", "BR") == "BR" or area.get("alcance") == "mundo":
                evs = por_lugar.get("brasil", {}).get(area["id"], [])
            else:
                evs = []
            if reg["id"] == LIVRO_CFG["lugar"]:
                livro_areas[area["id"]] = evs
            if reg["id"] == SERIE_LUGAR and area["escopo"] == "local":
                areas_serie[area["id"]] = evs
            da_area[area["nome"]] = evs
        da_area = com_fio(da_area)
        for area in CFG["areas"]:
            evs = da_area[area["nome"]]
            evs = com_emoji(evs, area["emoji"])
            if area["id"] in SO_DAQUI:
                evs = [dict(e, titulo=f"{reg['nome']}: {e['titulo']}") for e in evs]
            tudo += evs
            grupos.setdefault(area["grupo"], []).extend(evs)
            if area["id"] in SO_DAQUI:
                daqui += [dict(e, uid=f"{reg['id']}-{e['uid']}") for e in evs]
        tudo = sem_repetir(tudo)  # um eco e o evento da tradição têm o mesmo UID: no arquivo de tudo, fica um
        grupos = {g: sem_repetir(evs) for g, evs in grupos.items()}
        tudo.sort(key=chave_ordem)
        pasta = SAIDA / reg["id"]
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "tudo.ics").write_bytes(para_ics(tudo, f"Agenda do Mundo · {reg['nome']}", "Todas as áreas da Agenda do Mundo."))
        daqui.sort(key=chave_ordem)
        (pasta / "so-daqui.ics").write_bytes(para_ics(daqui, f"{reg['nome']}: sol, tempo e ar", "Só o que muda de cidade para cidade. Agenda do Mundo."))
        for g, evs in grupos.items():
            evs.sort(key=chave_ordem)
            (pasta / f"grupo-{gslug[g]}.ics").write_bytes(para_ics(evs, f"{g} · {reg['nome']}", f"Agenda do Mundo: {g}."))
        log(f"[{reg['id']}] {len(tudo)} eventos no total")
    # avisos repetidos por cidade viram um só por área e tipo de erro
    vistos, avisos = set(), []
    for a in catalogo["avisos"]:
        lugar, resto = a.split("/", 1)
        if resto not in vistos:
            vistos.add(resto)
            avisos.append(a)
    catalogo["avisos"] = avisos + sorted(set(PARCIAIS))
    avisos_textos = confere_textos()
    falhas = [a for a in catalogo["avisos"] if "sem EBIRD_KEY" not in a] + avisos_textos
    (RAIZ / "falhas.txt").write_text("\n".join(falhas), encoding="utf-8")
    (RAIZ / "docs" / "catalogo.json").write_text(json.dumps(catalogo, ensure_ascii=False, indent=1), encoding="utf-8")
    pauta_da_semana(por_lugar)
    try:
        pauta_por_serie(por_lugar, areas_serie)
    except Exception as ex:  # a pauta nunca pode derrubar os calendários
        log(f"[pauta por série] não saiu: {type(ex).__name__}: {ex}")
    livro_reg = next((r for r in CFG["regioes"] if r["id"] == LIVRO_CFG["lugar"]), None)
    if livro_reg:
        try:
            livro_do_dia(livro_areas, livro_reg, por_lugar)
        except Exception as ex:  # o livro nunca pode derrubar os calendários
            log(f"[livro] não saiu: {type(ex).__name__}: {ex}")


PAUTA_EXTRA = {"nestedia", "lancamentos"}  # áreas calculadas que também rendem assunto de vídeo


def pauta_da_semana(por_lugar, dias=8):
    """Junta o que tem fonte nos próximos dias (textos pesquisados, efemérides, lançamentos) num arquivo para roteiro.

    Sai em docs/pauta-da-semana.md (para ler ou colar num pedido de roteiro) e .json (para outra ferramenta ler).
    Nada aqui é novo: é o mesmo conteúdo dos calendários, reorganizado por área e dia.
    """
    nomes = {a["id"]: a for a in CFG["areas"]}
    lugares = {"brasil": "Brasil", **CFG["macros"]}
    ate = (HOJE + timedelta(days=dias)).isoformat()
    itens = []
    for lugar, areas in por_lugar.items():
        for aid, evs in areas.items():
            if aid in CALC and aid not in PAUTA_EXTRA:
                continue
            for e in evs:
                if HOJE.isoformat() <= e["inicio"][:10] <= ate:
                    itens.append({"area": aid, "area_nome": nomes[aid]["nome"], "emoji": nomes[aid].get("emoji", ""),
                                  "lugar": "Mundo" if lugar == "brasil" and nomes[aid].get("alcance") == "mundo" else lugares.get(lugar, lugar),
                                  "data": e["inicio"][:10],
                                  "titulo": e["titulo"], "texto": e["descricao"]})
    ordem = {a["id"]: i for i, a in enumerate(CFG["areas"])}
    itens.sort(key=lambda x: (ordem[x["area"]], x["data"], x["lugar"]))
    (RAIZ / "docs" / "pauta-da-semana.json").write_text(json.dumps({"de": HOJE.isoformat(), "ate": ate, "itens": itens},
                                                                    ensure_ascii=False, indent=1), encoding="utf-8")
    linhas = [f"# Pauta da semana: {HOJE:%d/%m} a {date.fromisoformat(ate):%d/%m}", "",
              "Assuntos com data e fonte dos próximos dias, tirados da Agenda do Mundo. Cada um já traz a cena, "
              "o porquê e a fonte: é ponto de partida para roteiro, não roteiro pronto.", ""]
    atual = None
    for x in itens:
        if x["area"] != atual:
            atual = x["area"]
            linhas += [f"## {x['emoji']} {x['area_nome']}", ""]
        d = date.fromisoformat(x["data"])
        corpo = x["texto"].replace("\n\n", "\n").strip().replace("\n", "\n  ")
        linhas += [f"- **{d:%d/%m} · {x['lugar']} · {x['titulo']}**", f"  {corpo}", ""]
    (RAIZ / "docs" / "pauta-da-semana.md").write_text("\n".join(linhas), encoding="utf-8")
    log(f"[pauta] {len(itens)} assuntos de {HOJE} a {ate}")


# As sete séries de vídeo são os sete grupos do config.json. Cada dia vira um arquivo pequeno, já separado por série,
# para quem escreve o roteiro ler só o que precisa. Aqui entram também as áreas calculadas (Lua, céu, calendários,
# Ayurveda), que a pauta da semana deixa de fora; as locais usam uma cidade de referência.
SERIE_LUGAR = "sao-paulo"
# Safra, preço e boletim valem por dias, mas ficam na data em que saíram, às vezes antes da janela do calendário.
# Entram em "recentes", com essa data à vista, para ninguém contar um número antigo como se fosse do dia.
RECENTES = ("campo", "agro", "economia", "preco-casa", "trabalho-ar-livre")
RECENTES_DIAS = 14
SERIES = {"Culturas e tradições": "Tradições", "Céu, espaço e tempo": "Céu", "Natureza": "Natureza",
          "Ciência e tecnologia": "Ciência", "Economia e trabalho": "Trabalho e Safra", "Corpo e saúde": "Corpo",
          "Artes, lazer e história": "Arte e História"}


# Área que também é assunto de outra série. Calor e ar ruim são céu e são corpo: a pauta mostra o mesmo fato nas duas,
# e a pergunta da série decide quem conta.
SERIE_TAMBEM = {"clima": ["Corpo"], "ar": ["Corpo"]}
# Sai igual todo dia. Não conta como assunto: sem isto, a série do Corpo nunca aparece vazia.
ROTINEIRAS = {"ayurveda"}


def lua_da_noite(d):
    """A Lua às 20h de Brasília: quanto está acesa e a distância, para a abertura dos vídeos."""
    m = ephem.Moon(ephem.Date(datetime(d.year, d.month, d.day, 23)))
    return {"acesa_pct": round(m.phase), "distancia_km": round(m.earth_distance * ephem.meters_per_au / 1000)}


def pauta_por_serie(por_lugar, locais, dias=8):
    pasta = RAIZ / "docs" / "pauta"
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in pasta.glob("*.json"):
        velho.unlink()
    serie = {a["id"]: SERIES[a["grupo"]] for a in CFG["areas"]}
    nomes = {"brasil": "Brasil", **CFG["macros"]}
    recentes, desde = {}, HOJE - timedelta(days=RECENTES_DIAS)
    for aid in RECENTES:
        for lugar in nomes:
            for e in textos(lugar, aid, desde):
                if e["inicio"][:10] < HOJE.isoformat():
                    recentes.setdefault(serie[aid], []).append({"data": e["inicio"][:10], "area": aid, "lugar": nomes[lugar],
                                                                "titulo": e["titulo"], "texto": e["descricao"]})
    for itens in recentes.values():
        itens.sort(key=lambda x: x["data"], reverse=True)
    for n in range(dias):
        d = HOJE + timedelta(days=n)
        out, vistos = {s: [] for s in SERIES.values()}, set()
        for lugar, areas in [*por_lugar.items(), (SERIE_LUGAR, locais)]:
            for aid, evs in areas.items():
                for e in evs:
                    if e["inicio"][:10] != d.isoformat() or (aid, e["titulo"]) in vistos:
                        continue
                    vistos.add((aid, e["titulo"]))
                    for s in [serie[aid], *SERIE_TAMBEM.get(aid, [])]:
                        out[s].append({"area": aid, "lugar": nomes.get(lugar, "cálculo para São Paulo"),
                                       "titulo": e["titulo"], "texto": e["descricao"]})
        # O que já está em andamento no dia, mesmo sem evento marcado. Um erro aqui não pode derrubar a pauta.
        try:
            andamento = em_andamento(d)
        except Exception as ex:
            log(f"[inércia] {d} não saiu: {type(ex).__name__}: {ex}")
            andamento = {"em_andamento": [], "a_conferir": []}
        (pasta / f"{d}.json").write_text(json.dumps(
            {"dia": d.isoformat(), "lua": lua_da_noite(d), "em_andamento": andamento["em_andamento"],
             "a_conferir": andamento["a_conferir"], "series": out, "recentes": recentes,
             "sem_assunto": [s for s, itens in out.items() if all(x["area"] in ROTINEIRAS for x in itens) and not recentes.get(s)]}, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"[pauta por série] {dias} dias")


# ---------------------------------------------------------------- O livro do dia
# Cada dia é uma página: o que volta todo ano nesta data (fixo), o que gira (Lua, céu e as outras contagens),
# o que volta na mesma estação e o que é só deste ano. Cada item leva a lente (humano, matéria, cosmos) e a camada
# (mundo, país, região ou cidade), para outra região ou país entrar só trocando a camada local.
LIVRO_CFG = {"lugar": "lorena", "contraste": ["belem", "brasilia", "porto-alegre", "londres-gb"],
             "regioes": {"norte": "manaus", "nordeste": "recife", "centro-oeste": "cuiaba", "sudeste": "lorena", "sul": "porto-alegre"},
             **CFG.get("livro", {})}
RITMO = {
    "fixo": {"feriados", "dias", "historia", "nestedia", "liturgia"},
    "gira": {"lua", "ceu", "sol", "estacoes", "rodadoano", "japones", "egito", "andina", "judaico", "islamico", "chines",
             "hindu", "vedico", "jyotish", "maia", "persa", "budista", "etiope", "bahai", "asia", "ayurveda"},
    "estacao": {"avifauna", "botanica", "entomologia", "campo", "cultura", "aves", "gastronomia"},
}
RITMO_NOME = {"fixo": "O que é fixo desta data", "gira": "O que gira", "estacao": "O que volta nesta época do ano",
              "ano": "O que é só deste ano"}
RITMO_TXT = {"fixo": "Volta todo ano neste mesmo dia do calendário.",
             "gira": "Depende da Lua, do Sol, dos planetas ou de outra contagem: no ano que vem cai em outro dia.",
             "estacao": "Volta todo ano por esta época, mas nunca no mesmo dia.",
             "ano": "Dado, notícia ou previsão deste ano: não se repete."}
MOVEIS = ("páscoa", "pascoa", "carnaval", "cinzas", "corpus christi", "sexta-feira santa", "paixão", "pentecostes",
          "ascensão", "ramos", "advento", "quaresma")
LENTE = {
    "cosmos": {"lua", "ceu", "sol", "estacoes", "lancamentos", "jyotish"},
    "materia": {"clima", "ar", "avifauna", "aves", "botanica", "entomologia", "terremotos", "naturais", "materiais", "biologia",
                "geociencias", "ciencia", "tecnologia", "economia", "investidor", "agro", "campo", "energia", "reservatorios"},
}
LENTE_NOME = {"humano": "humano", "materia": "matéria", "cosmos": "cosmos"}


def lente(aid):
    return next((k for k, v in LENTE.items() if aid in v), "humano")


ANIVERSARIO = re.compile(r"\b\d+ anos d[aeo]s?\b|\b(1[0-9]{3}|20[0-9]{2})\b")


def ritmo(aid, e):
    if aid in ("feriados", "liturgia") and any(m in e["titulo"].lower() for m in MOVEIS):
        return "gira"  # festas presas à Páscoa: andam com a Lua
    r = next((k for k, v in RITMO.items() if aid in v), "ano")
    if r == "ano":  # efeméride escrita como notícia ("80 anos do terremoto", "Apollo 8, 1968"): volta todo ano nesta data
        m = ANIVERSARIO.search(e["titulo"])
        if m and (not m.group(1) or int(m.group(1)) < HOJE.year):
            return "fixo"
    return r


def camada(area, reg):
    if area["escopo"] == "local":
        return f"cidade ({reg['nome']})" if area["id"] in SO_DAQUI else "mundo, visto daqui"
    if area["escopo"] == "regional":
        return f"região ({CFG['macros'].get(reg.get('macro', ''), reg.get('macro', ''))})"
    return "mundo" if area.get("alcance") == "mundo" else f"país ({reg.get('pais_nome', 'Brasil')})"


def lua_do_dia(d):
    t = ephem.Date(datetime(d.year, d.month, d.day, 12, tzinfo=TZ).astimezone(timezone.utc))
    l = ephem.Moon(); l.compute(t)
    fases = [(ephem.previous_new_moon(t), "Lua nova"), (ephem.previous_first_quarter_moon(t), "quarto crescente"),
             (ephem.previous_full_moon(t), "Lua cheia"), (ephem.previous_last_quarter_moon(t), "quarto minguante")]
    q, nome = max(fases, key=lambda x: float(x[0]))
    return round(l.phase), nome, local(q).date()


def duracao(reg, d):
    x = dados_sol(reg, d)
    h = (float(x["poe"]) - float(x["nasce"])) * 24
    return x, f"{int(h)}h{round(h % 1 * 60):02d}"


def resumo(txt, limite=320):
    p = re.split(r"\n\s*\n", txt.strip())[0].replace("\n", " ").strip()
    if len(p) <= limite:
        return p
    corte = p[:limite]
    fim = max(corte.rfind(". "), corte.rfind("! "), corte.rfind("? "))
    return corte[:fim + 1] if fim > 80 else corte.rsplit(" ", 1)[0] + "…"


def regioes_do_dia(d, por_lugar, regs):
    """Bloco de contraste: o mesmo dia em uma cidade de cada região do Brasil (luz, festas e campo da região)."""
    global TZ
    linhas, dados = [], []
    for mac, cid in LIVRO_CFG["regioes"].items():
        r = regs.get(cid)
        if not r:
            continue
        TZ = ZoneInfo(r.get("tz", FUSO_BR))
        sol, dur = duracao(r, d)
        evs = [e for aid in ("cultura", "campo") for e in por_lugar.get(mac, {}).get(aid, []) if e["inicio"][:10] == d.isoformat() and not e.get("eco")]
        nat = sum(1 for aid in ("avifauna", "botanica", "entomologia") for e in por_lugar.get(mac, {}).get(aid, []) if e["inicio"][:10] == d.isoformat())
        dados.append({"regiao": CFG["macros"][mac], "cidade": r["nome"], "nasce": hm(local(sol["nasce"])), "poe": hm(local(sol["poe"])),
                      "dia": dur, "festas_e_campo": [e["titulo"] for e in evs], "natureza": nat})
        extra = ("; " + "; ".join(e["titulo"] for e in evs)) if evs else ""
        linhas.append(f"- **{CFG['macros'][mac]} ({r['nome']})**: Sol das {dados[-1]['nasce']} às {dados[-1]['poe']}, {dur} de dia; "
                      f"{nat} itens de natureza da região{extra}.")
    return linhas, dados


def feriados_no_brasil(d, regs):
    """Onde é feriado neste dia no Brasil, fora os nacionais: estaduais (por UF) e municipais (cidades com lista em config.json)."""
    nac = holidays.country_holidays("BR", years=[d.year])
    if d in nac:
        return []
    est, mun, ufs = {}, {}, {}
    for r in regs.values():
        if r.get("pais", "BR") != "BR" or not r.get("uf"):
            continue
        ufs.setdefault(r["uf"], r)
        for dd, nome, _ in feriados_municipais(r, [d.year]):
            if dd == d:
                mun.setdefault(nome, []).append(r["nome"])
    for uf in sorted(ufs):
        h = holidays.country_holidays("BR", subdiv=uf, years=[d.year], language="pt_BR")
        if d in h:
            est.setdefault(h[d], []).append(uf)
    linhas = []
    if est:
        linhas.append("- **Estadual:** " + "; ".join(f"{nome} ({', '.join(u)})" for nome, u in est.items()) + ".")
    if mun:
        linhas.append("- **Municipal:** " + "; ".join(f"{nome} ({', '.join(sorted(c))})" for nome, c in sorted(mun.items())) + ".")
    return linhas


def livro_do_dia(eventos_por_area, reg, por_lugar=None):
    """Escreve docs/livro/AAAA-MM-DD.md (uma página por dia), docs/livro/index.md e docs/livro.json."""
    global TZ
    TZ = ZoneInfo(reg.get("tz", FUSO_BR))
    areas = {a["id"]: a for a in CFG["areas"]}
    regs = {r["id"]: r for r in CFG["regioes"]}
    contraste = [regs[i] for i in LIVRO_CFG["contraste"] if i in regs]
    pasta = RAIZ / "docs" / "livro"
    pasta.mkdir(parents=True, exist_ok=True)
    dias_json, indice = [], [f"# O livro de cada dia · {reg['nome']}", "",
                              "Cada página junta o que é fixo da data, o que gira, o que volta na estação e o que é só deste ano, "
                              "com a lente de cada item (humano, matéria, cosmos) e a camada (mundo, país, região ou cidade).", ""]
    semana = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
    d = HOJE
    while d <= FIM:
        ilum, fase, desde = lua_do_dia(d)
        sol, dur = duracao(reg, d)
        outros = []
        for c in contraste:
            TZ = ZoneInfo(c.get("tz", FUSO_BR))
            try:
                outros.append({"lugar": c["nome"], "dia": duracao(c, d)[1]})
            except (ephem.AlwaysUpError, ephem.NeverUpError):
                outros.append({"lugar": c["nome"], "dia": "sem pôr do sol" if c["lat"] * (1 if d.month in (5, 6, 7, 8) else -1) > 0 else "sem nascer do sol"})
        TZ = ZoneInfo(reg.get("tz", FUSO_BR))
        itens, vistos = [], set()
        for aid, evs in eventos_por_area.items():
            for e in evs:
                if e["inicio"][:10] != d.isoformat() or e.get("eco") or e["uid"] in vistos:
                    continue  # o eco de uma tradição numa área de tema já está na própria tradição
                vistos.add(e["uid"])
                itens.append({"area": aid, "area_nome": areas[aid]["nome"], "ritmo": ritmo(aid, e), "lente": lente(aid),
                              "camada": camada(areas[aid], reg), "titulo": e["titulo"], "texto": resumo(e["descricao"])})
        ordem_area = {a["id"]: i for i, a in enumerate(CFG["areas"])}
        itens.sort(key=lambda x: (list(RITMO_NOME).index(x["ritmo"]), ordem_area[x["area"]]))
        pag = {"data": d.isoformat(), "dia_semana": semana[d.weekday()], "lua": {"iluminada": ilum, "semana_de": fase, "desde": desde.isoformat()},
               "sol": {"nasce": hm(local(sol["nasce"])), "poe": hm(local(sol["poe"])), "dia": dur}, "contraste": outros, "itens": itens}
        dias_json.append(pag)
        linhas = [f"# {d:%d/%m/%Y}, {pag['dia_semana']}", "",
                  f"Lua {ilum}% iluminada, na semana do {fase} (desde {desde:%d/%m}). "
                  f"Em {reg['nome']} o Sol nasce às {pag['sol']['nasce']} e se põe às {pag['sol']['poe']}: {dur} de dia.",
                  "Duração do dia no mesmo dia: " + "; ".join(f"{o['lugar']} {o['dia']}" for o in outros) + ".", ""]
        blocos, pag["regioes"] = regioes_do_dia(d, por_lugar or {}, regs)
        TZ = ZoneInfo(reg.get("tz", FUSO_BR))
        if blocos:
            linhas += ["## O mesmo dia no Brasil", "", "_Uma cidade de cada região: luz do dia, festas e campo da região._", ""] + blocos + [""]
        fer = feriados_no_brasil(d, regs)
        pag["feriados_no_brasil"] = fer
        if fer:
            linhas += ["## Feriado hoje em outras partes do Brasil", "",
                       "_Estados e cidades onde hoje não é dia útil. Municipais só das cidades que já têm lista conferida._", ""] + fer + [""]
        for r, nome in RITMO_NOME.items():
            grupo = [x for x in itens if x["ritmo"] == r]
            if not grupo:
                continue
            linhas += [f"## {nome}", "", f"_{RITMO_TXT[r]}_", ""]
            for x in grupo:
                linhas.append(f"- **{x['titulo']}** ({LENTE_NOME[x['lente']]} · {x['camada']} · {x['area_nome']}). {x['texto']}")
            linhas.append("")
        (pasta / f"{d.isoformat()}.md").write_text("\n".join(linhas), encoding="utf-8")
        cont = {r: sum(1 for x in itens if x["ritmo"] == r) for r in RITMO_NOME}
        indice.append(f"- [{d:%d/%m} ({pag['dia_semana']})]({d.isoformat()}.md): Lua {ilum}%, {dur} de dia; "
                      f"fixos {cont['fixo']}, giram {cont['gira']}, da estação {cont['estacao']}, só deste ano {cont['ano']}")
        d += timedelta(days=1)
    (pasta / "index.md").write_text("\n".join(indice) + "\n", encoding="utf-8")
    (RAIZ / "docs" / "livro.json").write_text(json.dumps({"lugar": reg["id"], "de": HOJE.isoformat(), "ate": FIM.isoformat(), "dias": dias_json},
                                                       ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"[livro] {len(dias_json)} páginas para {reg['nome']}")


if __name__ == "__main__":
    main()
