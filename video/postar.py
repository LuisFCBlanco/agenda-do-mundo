"""Robô de postagem da Agenda do Mundo.

Publica no Instagram (Reels), na Página do Facebook (Reels) e no YouTube (Shorts)
os vídeos de video/postagens/<semana>.json, na hora marcada em cada post.

Nada sai sem aprovação: a semana só é publicada depois que o dono aperta o botão
"Aprovar a semana" (workflow aprovar.yml, que pede a revisão dele no GitHub).

Uso:
  python video/postar.py postar [--ensaio] [--agora 2026-12-15T12:05:00-03:00]
  python video/postar.py aprovar [--dias 8]
  python video/postar.py segurar <id do post>

Credenciais (segredos do repositório; sem elas, a rede é pulada):
  META_TOKEN, IG_USER_ID, FB_PAGE_ID            Instagram e Facebook
  YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN   YouTube
Nenhum token é escrito no log ou no repositório.
"""
import argparse
import datetime as dt
import glob
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

GRAPH = "https://graph.facebook.com/v26.0"
RUPLOAD = "https://rupload.facebook.com"
PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "postagens")
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JANELA_H = 24          # post atrasado mais que isso não sai sozinho
MAX_TENTATIVAS = 3     # só repete o que falhou antes de publicar
REPO = os.environ.get("GITHUB_REPOSITORY", "LuisFCBlanco/agenda-do-mundo")


class Falha(Exception):
    def __init__(self, msg, publicado=False):
        super().__init__(msg)
        self.publicado = publicado  # True: pode ter ido ao ar, não repetir


# ---------- HTTP sem dependências ----------
def http(metodo, url, dados=None, cab=None, corpo=None, tempo=600):
    cab = dict(cab or {})
    if dados is not None:
        corpo = urllib.parse.urlencode(dados).encode()
        cab.setdefault("Content-Type", "application/x-www-form-urlencoded")
    req = urllib.request.Request(url, data=corpo, headers=cab, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=tempo) as r:
            txt = r.read().decode() or "{}"
            return json.loads(txt) if txt.strip().startswith(("{", "[")) else {"_texto": txt}, dict(r.headers)
    except urllib.error.HTTPError as e:
        txt = e.read().decode(errors="replace")[:500]
        raise Falha(f"HTTP {e.code} em {urllib.parse.urlsplit(url).path}: {txt}")


def ler(caminho):
    with open(os.path.join(RAIZ, caminho), "rb") as f:
        return f.read()


# ---------- Instagram (Reels, via login do Facebook) ----------
def instagram(post, ensaio):
    tok, ig = os.environ.get("META_TOKEN"), os.environ.get("IG_USER_ID")
    if not (tok and ig):
        return None
    cfg = post["instagram"]
    if ensaio:
        return "ensaio"
    video = ler(cfg.get("video") or post["video"])
    dados = {"media_type": "REELS", "upload_type": "resumable", "caption": cfg["legenda"],
             "share_to_feed": "true", "access_token": tok}
    if post.get("capa"):
        dados["cover_url"] = f"https://raw.githubusercontent.com/{REPO}/{os.environ.get('GITHUB_SHA', 'main')}/{post['capa']}"
    sess, _ = http("POST", f"{GRAPH}/{ig}/media", dados)
    cont, uri = sess["id"], sess["uri"]
    http("POST", uri, cab={"Authorization": f"OAuth {tok}", "offset": "0",
                          "file_size": str(len(video))}, corpo=video)
    for _ in range(40):  # até ~13 min
        time.sleep(20)
        st, _ = http("GET", f"{GRAPH}/{cont}?" + urllib.parse.urlencode(
            {"fields": "status_code,status", "access_token": tok}))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise Falha(f"Instagram recusou o vídeo: {st.get('status')}")
    else:
        raise Falha("Instagram não terminou de processar o vídeo a tempo")
    try:
        pub, _ = http("POST", f"{GRAPH}/{ig}/media_publish", {"creation_id": cont, "access_token": tok})
    except Falha as e:
        raise Falha(str(e), publicado=True)  # pode ter saído mesmo com erro: não repetir
    mid = pub["id"]
    if cfg.get("comentario"):
        try:
            http("POST", f"{GRAPH}/{mid}/comments", {"message": cfg["comentario"], "access_token": tok})
        except Falha as e:
            print(f"  aviso: o Reel saiu, mas o comentário não: {e}")
    return mid


# ---------- Facebook (Reels da Página) ----------
def facebook(post, ensaio):
    tok, pg = os.environ.get("META_TOKEN"), os.environ.get("FB_PAGE_ID")
    if not (tok and pg):
        return None
    cfg = post["facebook"]
    if ensaio:
        return "ensaio"
    video = ler(cfg.get("video") or post["video"])
    ini, _ = http("POST", f"{GRAPH}/{pg}/video_reels", {"upload_phase": "start", "access_token": tok})
    vid = ini["video_id"]
    http("POST", f"{RUPLOAD}/video-upload/v26.0/{vid}",
         cab={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(len(video)),
              "Content-Type": "application/octet-stream"}, corpo=video)
    try:
        http("POST", f"{GRAPH}/{pg}/video_reels", {"upload_phase": "finish", "video_id": vid,
             "video_state": "PUBLISHED", "description": cfg["descricao"], "access_token": tok})
    except Falha as e:
        raise Falha(str(e), publicado=True)
    if cfg.get("comentario"):
        time.sleep(30)
        try:
            http("POST", f"{GRAPH}/{vid}/comments", {"message": cfg["comentario"], "access_token": tok})
        except Falha as e:
            print(f"  aviso: o Reel saiu, mas o comentário não: {e}")
    return vid


# ---------- YouTube (Shorts) ----------
def yt_token():
    r, _ = http("POST", "https://oauth2.googleapis.com/token", {
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"})
    return r["access_token"]


def youtube(post, ensaio):
    if not all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")):
        return None
    cfg = post["youtube"]
    if ensaio:
        return "ensaio"
    tok = yt_token()
    aut = {"Authorization": f"Bearer {tok}"}
    video = ler(cfg.get("video") or post["video"])
    meta = {"snippet": {"title": cfg["titulo"][:100], "description": cfg["descricao"],
                        "categoryId": "27", "defaultLanguage": "pt-BR", "defaultAudioLanguage": "pt-BR"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False,
                       # a narração é voz sintética: declarado por transparência
                       "containsSyntheticMedia": True}}
    _, cab = http("POST", "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                  cab={**aut, "Content-Type": "application/json; charset=UTF-8",
                       "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(video))},
                  corpo=json.dumps(meta).encode())
    local = cab.get("Location") or cab.get("location")
    try:
        r, _ = http("PUT", local, cab={**aut, "Content-Type": "video/mp4"}, corpo=video, tempo=1800)
    except Falha as e:
        raise Falha(str(e), publicado=True)
    vid = r["id"]
    if cfg.get("playlist"):
        try:
            adicionar_playlist(aut, vid, cfg["playlist"])
        except Falha as e:
            print(f"  aviso: o Short saiu, mas não entrou na playlist: {e}")
    return vid


def adicionar_playlist(aut, vid, nome):
    api = "https://www.googleapis.com/youtube/v3"
    pid, pagina = None, ""
    while pid is None:
        r, _ = http("GET", f"{api}/playlists?part=snippet&mine=true&maxResults=50{pagina}", cab=aut)
        pid = next((p["id"] for p in r.get("items", []) if p["snippet"]["title"] == nome), None)
        if pid or not r.get("nextPageToken"):
            break
        pagina = "&pageToken=" + r["nextPageToken"]
    if pid is None:
        r, _ = http("POST", f"{api}/playlists?part=snippet,status", cab={**aut, "Content-Type": "application/json"},
                    corpo=json.dumps({"snippet": {"title": nome, "defaultLanguage": "pt-BR"},
                                      "status": {"privacyStatus": "public"}}).encode())
        pid = r["id"]
    http("POST", f"{api}/playlistItems?part=snippet", cab={**aut, "Content-Type": "application/json"},
         corpo=json.dumps({"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).encode())


REDES = {"instagram": instagram, "facebook": facebook, "youtube": youtube}


# ---------- semanas ----------
def semanas():
    for c in sorted(glob.glob(os.path.join(PASTA, "*.json"))):
        with open(c, encoding="utf-8") as f:
            yield c, json.load(f)


def gravar(caminho, sem):
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(sem, f, ensure_ascii=False, indent=1)
        f.write("\n")


def agora_de(arg):
    return dt.datetime.fromisoformat(arg) if arg else dt.datetime.now(dt.timezone.utc)


def cmd_postar(a):
    agora, ensaio = agora_de(a.agora), a.ensaio
    resumo = []
    for caminho, sem in semanas():
        nome = os.path.basename(caminho)
        feito = sem.setdefault("feito", {})
        mudou = False
        for post in sem["posts"]:
            quando = dt.datetime.fromisoformat(post["quando"])
            if quando > agora:
                continue
            reg = feito.setdefault(post["id"], {})
            pendentes = [r for r in REDES if r in post and not reg.get(r, {}).get("id")
                         and not reg.get(r, {}).get("parado")]
            if not pendentes:
                continue
            if not sem.get("aprovado"):
                resumo.append(f"{post['id']}: na hora, mas a semana {nome} não foi aprovada")
                continue
            if post.get("segurar"):
                resumo.append(f"{post['id']}: segurado por você")
                continue
            if agora - quando > dt.timedelta(hours=JANELA_H):
                for r in pendentes:
                    reg[r] = {"parado": f"passou de {JANELA_H} h da hora marcada sem sair"}
                mudou = True
                resumo.append(f"{post['id']}: atrasado demais, não saiu sozinho")
                continue
            for rede in pendentes:
                r = reg.setdefault(rede, {})
                try:
                    res = REDES[rede](post, ensaio)
                except Falha as e:
                    r["tentativas"] = r.get("tentativas", 0) + 1
                    r["erro"] = str(e)[:300]
                    if e.publicado or r["tentativas"] >= MAX_TENTATIVAS:
                        r["parado"] = "falhou; confira na rede antes de tentar de novo"
                    resumo.append(f"{post['id']} no {rede}: ERRO {e}")
                    mudou = True
                    continue
                if res is None:
                    resumo.append(f"{post['id']} no {rede}: sem credenciais, pulado")
                    continue
                if res == "ensaio":
                    resumo.append(f"{post['id']} no {rede}: sairia agora (ensaio)")
                    continue
                reg[rede] = {"id": res, "em": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
                mudou = True
                gravar(caminho, sem)  # já, para não repetir se o job cair
                resumo.append(f"{post['id']} no {rede}: publicado ({res})")
        if mudou and not ensaio:
            gravar(caminho, sem)
    print("\n".join(resumo) if resumo else "Nada na hora de sair.")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("## Postagem\n\n" + ("\n".join(f"- {l}" for l in resumo) or "Nada na hora de sair.") + "\n")
    if any("ERRO" in l for l in resumo):
        sys.exit(1)  # o GitHub avisa por e-mail quando falha


def cmd_aprovar(a):
    agora = agora_de(a.agora)
    limite = agora + dt.timedelta(days=a.dias)
    aprovados = []
    for caminho, sem in semanas():
        datas = [dt.datetime.fromisoformat(p["quando"]) for p in sem["posts"]]
        if sem.get("aprovado") or not datas:
            continue
        if min(datas) <= limite and max(datas) >= agora - dt.timedelta(hours=JANELA_H):
            sem["aprovado"] = True
            sem["aprovado_em"] = agora.isoformat(timespec="seconds")
            gravar(caminho, sem)
            aprovados.append(os.path.basename(caminho) + ": " + ", ".join(p["id"] for p in sem["posts"]))
    msg = "Aprovado:\n" + "\n".join(aprovados) if aprovados else "Nenhuma semana nova para aprovar."
    print(msg)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(msg.replace("\n", "\n- ") + "\n")


def cmd_listar(a):
    agora = agora_de(a.agora)
    linhas = ["| Post | Quando (Brasília) | Semana aprovada | Redes |", "|---|---|---|---|"]
    for caminho, sem in semanas():
        for p in sem["posts"]:
            q = dt.datetime.fromisoformat(p["quando"])
            if q < agora - dt.timedelta(hours=JANELA_H):
                continue
            q3 = q.astimezone(dt.timezone(dt.timedelta(hours=-3)))
            br = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"][q3.weekday()] + q3.strftime(" %d/%m %H:%M")
            redes = ", ".join(r for r in REDES if r in p)
            aviso = f" ⚠ {p['conferir_antes']}" if p.get("conferir_antes") else ""
            linhas.append(f"| {p['id']}{' (segurado)' if p.get('segurar') else ''} | {br} | "
                          f"{'sim' if sem.get('aprovado') else 'não'} | {redes}{aviso} |")
    txt = "\n".join(linhas)
    print(txt)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("## O que vai sair\n\n" + txt + "\n")


def cmd_segurar(a):
    for caminho, sem in semanas():
        for p in sem["posts"]:
            if p["id"] == a.id:
                p["segurar"] = not a.soltar
                gravar(caminho, sem)
                print(f"{a.id}: {'solto' if a.soltar else 'segurado'}")
                return
    sys.exit(f"Não achei o post {a.id}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("postar"); p.add_argument("--ensaio", action="store_true"); p.add_argument("--agora")
    p = sub.add_parser("aprovar"); p.add_argument("--dias", type=int, default=8); p.add_argument("--agora")
    p = sub.add_parser("listar"); p.add_argument("--agora")
    p = sub.add_parser("segurar"); p.add_argument("id"); p.add_argument("--soltar", action="store_true")
    a = ap.parse_args()
    {"postar": cmd_postar, "aprovar": cmd_aprovar, "listar": cmd_listar, "segurar": cmd_segurar}[a.cmd](a)


if __name__ == "__main__":
    main()
