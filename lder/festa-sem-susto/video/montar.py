"""Monta o vídeo vertical do anúncio (1080x1920) a partir das cenas em PNG e da fala de cada uma.

A voz é a Faber do Piper (aberta, roda no GitHub Actions). Cada cena dura o tempo da sua fala
mais uma pausa curta, com um zoom lento para a imagem não ficar parada.
Uso: python montar.py anuncio-calmante.json --modelo vozes/pt_BR-faber-medium.onnx --saida saida/
"""
import argparse, json, os, subprocess, sys, tempfile

ap = argparse.ArgumentParser()
ap.add_argument("roteiro"); ap.add_argument("--modelo", required=True); ap.add_argument("--saida", default="saida")
a = ap.parse_args()
base = os.path.dirname(os.path.abspath(a.roteiro))
d = json.load(open(a.roteiro))
os.makedirs(a.saida, exist_ok=True)
tmp = tempfile.mkdtemp()
partes = []
for i, c in enumerate(d["cenas"], 1):
    wav = os.path.join(tmp, f"f{i}.wav")
    subprocess.run([sys.executable, "-m", "piper", "-m", a.modelo, "-f", wav, "--length-scale", "0.92",
                    "--sentence-silence", "0.15"], input=c["fala"].encode(), check=True, capture_output=True)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav],
                               check=True, capture_output=True, text=True).stdout) + 0.45
    frames = int(dur * 30)
    mp4 = os.path.join(tmp, f"p{i}.mp4")
    img = os.path.join(base, "cenas", f"cena-{i:02d}.png")
    vf = (f"scale=2160:3840,zoompan=z='1+0.035*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d={frames}:s=1080x1920:fps=30,format=yuv420p")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", img, "-i", wav, "-filter_complex",
                    f"[0:v]{vf}[v];[1:a]apad,aresample=44100[a]", "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "128k", mp4], check=True)
    partes.append(mp4)
lista = os.path.join(tmp, "lista.txt")
open(lista, "w").write("".join(f"file '{p}'\n" for p in partes))
out = os.path.join(a.saida, f"{d['id']}.mp4")
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lista,
                "-af", "loudnorm=I=-16:TP=-1.5", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart", out], check=True)
print(out, subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out],
                          capture_output=True, text=True).stdout.strip())
