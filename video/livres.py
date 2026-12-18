"""Baixa foto e som de licença livre para o bloco regional ("O mesmo dia no Brasil").

Para cada estilo citado pelas cenas do episódio (campo "estilo"), procura no Wikimedia Commons
uma foto de paisagem e, se houver, um som curto do instrumento da região. Só aceita licenças que
permitem uso comercial: domínio público, CC0, CC BY e CC BY-SA (nessa ordem de preferência).
NC e ND ficam de fora, porque a descrição do YouTube vende a Lder e o vídeo corta e recolore a foto.

Grava em video/saida/livres/: <estilo>.jpg, <estilo>.ogg (ou outro formato), <estilo>.json
com autor, licença e endereço da página, e creditos.md com a lista para a descrição do vídeo.
Uma foto ou um som podem ser fixados no estilo com "foto_commons" / "som_commons" (título File:...).

Uso: python video/livres.py video/episodios/<episodio>.json
"""

import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

API = "https://commons.wikimedia.org/w/api.php"
UA = "agenda-video-bot/1.0 (montagem de video com midia livre)"
SAIDA = "video/saida/livres"
ESTILOS = "video/estilos"
FALHOU = False   # a busca não respondeu: não grava o registro, para a próxima rodada tentar de novo
ORDEM = [("pd", r"^(public domain|pd|cc0)"), ("by", r"^cc by \d|^cc-by-\d|^cc by$"), ("by-sa", r"^cc by-sa|^cc-by-sa")]


def api(**p):
    p.update(format="json", formatversion=2)
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(p), headers={"User-Agent": UA})
    global FALHOU
    for tentativa in range(6):
        time.sleep(1.5)   # o Commons limita pedidos seguidos (erro 429)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # rede instável ou limite: espera mais e tenta de novo
            print("  api:", e)
            time.sleep(10 * 2 ** tentativa)
    FALHOU = True
    return {}


def baixar(url, destino):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r, open(destino, "wb") as f:
        f.write(r.read())


def limpo(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def classe(lic):
    lic = (lic or "").strip().lower()
    if re.search(r"\bnc\b|-nc|\bnd\b|-nd", lic):
        return None
    for i, (nome, padrao) in enumerate(ORDEM):
        if re.search(padrao, lic):
            return i
    return None


def candidatos(busca, tipo):
    filtro = "filetype:bitmap" if tipo == "foto" else "filetype:audio"
    extra = {"iiurlwidth": 1920} if tipo == "foto" else {}
    r = api(action="query", generator="search", gsrsearch=f"{busca} {filtro}", gsrnamespace=6, gsrlimit=30,
            prop="imageinfo", iiprop="url|size|mime|extmetadata", **extra)
    out = []
    for pg in (r.get("query", {}) or {}).get("pages", []):
        ii = (pg.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = meta.get("LicenseShortName", {}).get("value", "")
        k = classe(lic)
        if k is None:
            continue
        if tipo == "foto":
            # quer a paisagem de hoje: gravura antiga, mapa e planta ficam de fora
            if re.search(r"AMH-|engrav|gravura|\bmapa?\b|\bplanta\b|\bplan\b|desenho|drawing|1[5-8]\d\d", pg["title"], re.I):
                continue
            w, h = ii.get("width", 0), ii.get("height", 1)
            if w < 1600 or not (1.25 <= w / h <= 2.4):
                continue
        else:
            dur = float(ii.get("duration") or 0) if "duration" in ii else None
            if dur is not None and dur < 3:
                continue
        out.append({
            "titulo": pg["title"], "classe": k, "licenca": lic,
            "autor": limpo(meta.get("Artist", {}).get("value", "")) or "autor não informado",
            "url": ii.get("thumburl") or ii.get("url"), "pagina": ii.get("descriptionurl"),
            "licenca_url": meta.get("LicenseUrl", {}).get("value", ""),
        })
    out.sort(key=lambda c: c["classe"])   # estável: mantém a relevância da busca dentro da mesma licença
    return out


def fixado(titulo, tipo):
    extra = {"iiurlwidth": 1920} if tipo == "foto" else {}
    r = api(action="query", titles=titulo, prop="imageinfo", iiprop="url|size|mime|extmetadata", **extra)
    pg = (r.get("query", {}).get("pages") or [{}])[0]
    ii = (pg.get("imageinfo") or [{}])[0]
    meta = ii.get("extmetadata", {})
    lic = meta.get("LicenseShortName", {}).get("value", "")
    if classe(lic) is None:
        print(f"  {titulo}: licença {lic!r} não serve")
        return None
    return {"titulo": titulo, "licenca": lic, "autor": limpo(meta.get("Artist", {}).get("value", "")),
            "url": ii.get("thumburl") or ii.get("url"), "pagina": ii.get("descriptionurl"),
            "licenca_url": meta.get("LicenseUrl", {}).get("value", "")}


def escolher(est, tipo):
    chave = "foto_commons" if tipo == "foto" else "som_commons"
    if est.get(chave):
        c = fixado(est[chave], tipo)
        if c:
            return c
    for busca in est.get("busca_foto" if tipo == "foto" else "busca_som", []):
        cs = candidatos(busca, tipo)
        inclui = est.get("titulo_inclui" if tipo == "foto" else "som_titulo_inclui")
        if inclui:
            cs = [c for c in cs if re.search("|".join(inclui), c["titulo"], re.I)]
        evita = est.get("titulo_evita")
        if evita and tipo == "foto":
            cs = [c for c in cs if not re.search("|".join(evita), c["titulo"], re.I)]
        print(f"  {tipo} '{busca}': {len(cs)} com licença livre")
        if cs:
            return cs[0]
    return None


def main():
    ep = json.load(open(sys.argv[1], encoding="utf-8"))
    estilos = []
    for c in ep["cenas"]:
        for e in [c.get("estilo")] + [x.get("estilo") for x in c.get("cidades", [])]:
            if e and e not in estilos:
                estilos.append(e)
    if not ep.get("midia_livre") or not estilos:
        return
    os.makedirs(SAIDA, exist_ok=True)
    creditos = []
    global FALHOU
    for nome in estilos:
        FALHOU = False
        est = json.load(open(os.path.join(ESTILOS, nome + ".json"), encoding="utf-8"))
        meta_p = os.path.join(SAIDA, nome + ".json")
        if os.path.exists(meta_p):
            reg = json.load(open(meta_p, encoding="utf-8"))
        else:
            print(nome)
            reg = {"estilo": nome}
            for tipo in ("foto", "som"):
                c = escolher(est, tipo)
                if not c:
                    print(f"  sem {tipo} livre para {nome}")
                    continue
                ext = ".jpg" if tipo == "foto" else os.path.splitext(urllib.parse.urlparse(c["url"]).path)[1] or ".ogg"
                destino = os.path.join(SAIDA, nome + ("" if tipo == "foto" else "-som") + ext)
                try:
                    baixar(c["url"], destino)
                except Exception as e:
                    print(f"  falhou ao baixar {c['url']}: {e}")
                    continue
                c["arquivo"] = destino
                reg[tipo] = c
            if not FALHOU or ("foto" in reg and "som" in reg):
                json.dump(reg, open(meta_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        for tipo in ("foto", "som"):
            c = reg.get(tipo)
            if c:
                creditos.append(f"- {est['nome']}, {tipo}: {c['titulo'].replace('File:', '')}, por {c['autor']}, "
                                f"{c['licenca']} ({c['pagina']})")
    with open(os.path.join(SAIDA, "creditos.md"), "w", encoding="utf-8") as f:
        f.write("# Créditos de imagem e som (Wikimedia Commons)\n\n" + "\n".join(creditos) + "\n")
    print("\n".join(creditos))


if __name__ == "__main__":
    main()
