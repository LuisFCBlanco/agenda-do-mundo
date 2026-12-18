"""Baixa do IBGE os contornos para localizar cada região de cima para baixo (Brasil, estado, região).

Para cada estilo citado pelas cenas do episódio que tenha o campo "mapa", grava em
video/saida/livres/mapas/:
  brasil.json            contorno dos estados (malha do IBGE, qualidade mínima)
  <UF>.json              regiões imediatas do estado (malha do IBGE, qualidade intermediária)
  <estilo>.json          qual estado e quais regiões imediatas acender, e o ponto da cidade

A região popular (Serra Gaúcha, Vale do Paraíba...) não é uma divisão oficial. O mapa acende as
regiões imediatas do IBGE que contêm as cidades listadas em "mapa.cidades", e diz isso na tela.
Se o IBGE não responder, nada é gravado e a cena segue só com a foto.

Uso: python video/mapas.py video/episodios/<episodio>.json
"""

import json
import os
import sys
import time
import unicodedata
import urllib.request

IBGE = "https://servicodados.ibge.gov.br/api"
GEO = "formato=application/vnd.geo%2Bjson"
SAIDA = "video/saida/livres/mapas"
ESTILOS = "video/estilos"


def baixar(url):
    for tentativa in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "agenda-video-bot/1.0", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except Exception as e:
            print("  falhou", url, e)
            time.sleep(3 * (tentativa + 1))
    return None


def sem_acento(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().strip()


def guardar(nome, dado):
    with open(os.path.join(SAIDA, nome), "w", encoding="utf-8") as f:
        json.dump(dado, f, ensure_ascii=False)


def main():
    ep = json.load(open(sys.argv[1], encoding="utf-8"))
    nomes = []
    for c in ep["cenas"]:
        for n in [c.get("estilo")] + list(c.get("estilos", [])):
            if n and n not in nomes:
                nomes.append(n)
    alvos = []
    for n in nomes:
        caminho = os.path.join(ESTILOS, n + ".json")
        if os.path.exists(caminho):
            e = json.load(open(caminho, encoding="utf-8"))
            if e.get("mapa"):
                alvos.append((n, e["mapa"]))
    if not alvos:
        return
    os.makedirs(SAIDA, exist_ok=True)

    estados = baixar(f"{IBGE}/v1/localidades/estados")
    if not estados:
        return
    por_sigla = {s["sigla"]: s for s in estados}
    if not os.path.exists(os.path.join(SAIDA, "brasil.json")):
        br = baixar(f"{IBGE}/v3/malhas/paises/BR?{GEO}&qualidade=minima&intrarregiao=UF")
        if not br:
            return
        for f in br["features"]:
            uf = next((s for s in estados if str(s["id"]) == str(f["properties"].get("codarea"))), None)
            f["properties"]["sigla"] = uf["sigla"] if uf else ""
            f["properties"]["nome"] = uf["nome"] if uf else ""
        guardar("brasil.json", br)

    for nome, m in alvos:
        uf = m["uf"]
        if not os.path.exists(os.path.join(SAIDA, uf + ".json")):
            malha = baixar(f"{IBGE}/v3/malhas/estados/{uf}?{GEO}&qualidade=intermediaria&intrarregiao=regiao-imediata")
            imediatas = baixar(f"{IBGE}/v1/localidades/estados/{uf}/regioes-imediatas") or []
            if not malha:
                continue
            nomes_im = {str(r["id"]): r["nome"] for r in imediatas}
            for f in malha["features"]:
                f["properties"]["nome"] = nomes_im.get(str(f["properties"].get("codarea")), "")
            guardar(uf + ".json", malha)
        municipios = baixar(f"{IBGE}/v1/localidades/estados/{uf}/municipios") or []
        acesas = {}
        for cid in m["cidades"]:
            achou = next((x for x in municipios if sem_acento(x["nome"]) == sem_acento(cid)), None)
            if not achou:
                print(f"  {nome}: cidade não achada no IBGE: {cid}")
                continue
            ri = achou.get("regiao-imediata") or {}
            if ri.get("id"):
                acesas[str(ri["id"])] = ri.get("nome", "")
        guardar(nome + ".json", {
            "uf": uf, "uf_nome": por_sigla[uf]["nome"], "imediatas": acesas,
            "cidade": m["cidade"], "lat": m["lat"], "lon": m["lon"],
        })
        print(f"  {nome}: {por_sigla[uf]['nome']} · imediatas acesas: {', '.join(acesas.values()) or 'nenhuma'}")


if __name__ == "__main__":
    main()
