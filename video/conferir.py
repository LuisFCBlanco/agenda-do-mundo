"""Confere a narração: transcreve cada voz com o Whisper e mede quantas palavras
saíram diferentes do roteiro. Escolhe a voz mais fiel e copia o vídeo dela para
video/saida/<id>.mp4. Escreve video/saida/conferencia.md com o resultado.

Uso: python video/conferir.py video/episodios/ceu-01.json video/saida
"""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata

import numpy as np
from faster_whisper import WhisperModel
from num2words import num2words


def normalizar(texto):
    texto = re.sub(r"\d+", lambda m: " " + num2words(int(m.group()), lang="pt_BR") + " ", texto)
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.findall(r"[a-z]+", texto)


def audio_16k(caminho):
    # entrega o áudio pronto ao Whisper, sem depender da versão do PyAV
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", caminho, "-ac", "1", "-ar", "16000",
                          "-f", "f32le", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(pcm, np.float32).copy()


def distancia(a, b):
    ant = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        atual = [i]
        for j, y in enumerate(b, 1):
            atual.append(min(ant[j] + 1, atual[j - 1] + 1, ant[j - 1] + (x != y)))
        ant = atual
    return ant[-1]


def main():
    ep = json.load(open(sys.argv[1], encoding="utf-8"))
    pasta = sys.argv[2]
    roteiro = " ".join(f["texto"] for c in ep["cenas"] for f in c["falas"])
    ref = normalizar(roteiro)
    modelo = WhisperModel("small", device="cpu", compute_type="int8")
    linhas = ["# Conferência da narração", "",
              f"Roteiro ({len(ref)} palavras): {roteiro}", "",
              "| Voz | Palavras diferentes | O que o Whisper ouviu |", "|---|---|---|"]
    notas = []
    for wav in sorted(glob.glob(os.path.join(pasta, f"{ep['id']}_*_voz.wav"))):
        voz = os.path.basename(wav)[len(ep["id"]) + 1:-len("_voz.wav")]
        segs, _ = modelo.transcribe(audio_16k(wav), language="pt", beam_size=5)
        ouvido = " ".join(s.text.strip() for s in segs)
        erro = distancia(ref, normalizar(ouvido)) / len(ref)
        notas.append((erro, voz))
        linhas.append(f"| {voz} | {erro:.0%} | {ouvido} |")
    notas.sort()
    if notas:
        melhor = notas[0][1]
        shutil.copy(os.path.join(pasta, f"{ep['id']}_{melhor}.mp4"), os.path.join(pasta, f"{ep['id']}.mp4"))
        linhas += ["", f"Escolhida: {melhor} (menos palavras trocadas)."]
    open(os.path.join(pasta, f"conferencia-{ep['id']}.md"), "w", encoding="utf-8").write("\n".join(linhas) + "\n")
    print("\n".join(linhas))


if __name__ == "__main__":
    main()
