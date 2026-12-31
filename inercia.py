"""Camada de inércia: o que está em andamento no dia, mesmo sem evento marcado.

Parte 1, calculada (luz por capital, Lua, volta ao Sol): não depende de rede.
Parte 2, em textos/andamento.json: prazos e ciclos com começo, fim, fonte e data em que a fonte foi conferida.
Item sem fonte, fora do período ou conferido há mais de "vale_dias" não sai: fica em "a_conferir".
Uso: python3 inercia.py 2026-12-31
"""
import json, sys
from datetime import date, datetime, timedelta
from pathlib import Path
import ephem

RAIZ = Path(__file__).parent
CIDADES = {"Porto Alegre": ("-30.03", "-51.23", -3), "São Paulo": ("-23.55", "-46.63", -3), "Brasília": ("-15.79", "-47.88", -3),
           "Recife": ("-8.05", "-34.88", -3), "Manaus": ("-3.12", "-60.02", -4)}
OBRIGATORIOS = ("titulo", "serie", "inicio", "fim", "estado", "quem", "fonte", "conferido", "vale_dias")


def sol(d, lat, lon, fuso):
    o = ephem.Observer(); o.lat, o.lon = lat, lon
    o.pressure, o.horizon = 0, "-0:34"  # mesma regra de gerar.py
    o.date = ephem.Date(datetime(d.year, d.month, d.day) - timedelta(hours=fuso))
    s = ephem.Sun(); a = o.next_rising(s); p = o.next_setting(s)
    hora = lambda x: (ephem.Date(x).datetime() + timedelta(hours=fuso, seconds=30)).strftime("%H:%M")
    return hora(a), hora(p), float(p - a) * 1440


def brasilia(x):
    return (ephem.Date(x).datetime() - timedelta(hours=3)).date()


def luz(d):
    antes = brasilia(max(ephem.previous_solstice(str(d)), ephem.previous_equinox(str(d))))
    depois = brasilia(min(ephem.next_solstice(str(d)), ephem.next_equinox(str(d))))
    itens = {}
    for nome, c in CIDADES.items():
        a, p, hoje = sol(d, *c); ontem = sol(d - timedelta(1), *c)[2]; marco = sol(antes, *c)[2]
        itens[nome] = {"nasce": a, "poe": p, "claridade_min": round(hoje, 1), "desde_ontem_seg": round((hoje - ontem) * 60),
                       "desde_a_virada_min": round(hoje - marco, 1)}
    return {"titulo": "A luz do dia", "serie": "Céu", "virada_anterior": str(antes), "proxima_virada": str(depois),
            "faltam_dias": (depois - d).days, "cidades": itens, "fonte": "cálculo de efeméride"}


def lua(d):
    q = ephem.Date(datetime(d.year, d.month, d.day, 23)); f = lambda x: ephem.Moon(ephem.Date(x)).phase
    fases = {"nova": ephem.next_new_moon, "quarto crescente": ephem.next_first_quarter_moon,
             "cheia": ephem.next_full_moon, "quarto minguante": ephem.next_last_quarter_moon}
    nome, quando = min(((n, fn(q)) for n, fn in fases.items()), key=lambda x: x[1])
    return {"titulo": "A Lua", "serie": "Céu", "acesa_pct": round(f(q)), "sentido": "crescendo" if f(q + 1) > f(q) else "minguando",
            "proxima_virada": f"{nome} em {brasilia(quando)}", "faltam_dias": (brasilia(quando) - d).days, "fonte": "cálculo de efeméride"}


def declarados(d):
    arq = RAIZ / "textos" / "andamento.json"
    vivos, conferir = [], []
    for e in json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else []:
        falta = [c for c in OBRIGATORIOS if not e.get(c)]
        if falta:
            conferir.append({"titulo": e.get("titulo", "sem título"), "motivo": "falta " + ", ".join(falta)}); continue
        ini, fim, conf = (date.fromisoformat(e[c]) for c in ("inicio", "fim", "conferido"))
        if not ini <= d <= fim:
            continue
        if (d - conf).days > e["vale_dias"]:
            conferir.append({"titulo": e["titulo"], "motivo": f"conferido em {conf}, passou de {e['vale_dias']} dias"}); continue
        # fim estimado serve só para o item sair sozinho um dia: não vira contagem
        vivos.append({**e, "faltam_dias": None if e.get("fim_estimado") else (fim - d).days})
    return vivos, conferir


def em_andamento(d):
    vivos, conferir = declarados(d)
    return {"dia": str(d), "em_andamento": [luz(d), lua(d), *vivos], "a_conferir": conferir}


if __name__ == "__main__":
    print(json.dumps(em_andamento(date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()), ensure_ascii=False, indent=1))
