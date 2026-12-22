#!/usr/bin/env python3
"""Monta pranchas de revisão com os quadros-chave de cada cena, a partir dos PNGs renderizados.

Uso: python3 -I pranchas.py <pasta-quadros-png> <pasta-saida>
Para cada cena com clique: início, 1º movimento, chegada, clique, troca, resultado e último quadro.
Para cada cena sem clique: início, resultado e último quadro.
Os tempos repetem os de src/linha.js; altere os dois juntos.
"""
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

quadros, saida = Path(sys.argv[1]), Path(sys.argv[2])
saida.mkdir(parents=True, exist_ok=True)
dados = json.loads((Path(__file__).resolve().parent / "src/dados.json").read_text())

FPS, S, INTRO, SEGURA, TROCA, ENTRADA = 20, (900 - 64) / 1080, 12, 6, 3, 8
ms = lambda v: round(v / 1000 * FPS)
p0 = dados.get("ponteiroInicial", {"x": 960, "y": 900})
pos, q, chaves = (p0["x"], p0["y"]), 0, []
for i, c in enumerate(dados["cenas"], 1):
    ini = q
    if c.get("alvo"):
        a = c["alvo"]
        mov = max(12, min(24, round(math.hypot((a["x"] - pos[0]) * S, (a["y"] - pos[1]) * S) / 24)))
        im = ini + INTRO
        cl = im + mov + SEGURA
        tr = cl + TROCA
        fim = tr + ms(c["pausaMs"])
        chaves.append((i, [("início", ini), ("1º movimento", im + 1), ("chegada", cl - 1), ("clique", cl + 2),
                           ("troca", tr), ("resultado", tr + 16), ("último", fim - 1)]))
        pos, q = (a["x"], a["y"]), fim
    else:
        fim = ini + ENTRADA + ms(c["pausaMs"])
        chaves.append((i, [("início", ini), ("resultado", ini + 16), ("último", fim - 1)]))
        q = fim

fonte = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
for i, lista in chaves:
    imagens = []
    for nome, f in lista:
        arquivo = next(quadros.glob(f"*-{f:03d}.png"), None) or next(quadros.glob(f"*{f}.png"))
        im = Image.open(arquivo).convert("RGB").resize((800, 450))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 422, 520, 450], fill=(0, 0, 0))
        d.text((8, 425), f"cena {i} · {nome} · quadro {f}", font=fonte, fill=(255, 90, 90))
        imagens.append(im)
    linhas = (len(imagens) + 1) // 2
    folha = Image.new("RGB", (1600, 450 * linhas), (40, 40, 40))
    for k, im in enumerate(imagens):
        folha.paste(im, ((k % 2) * 800, (k // 2) * 450))
    folha.save(saida / f"cena{i}.png")
print(len(chaves), "pranchas; total", q, "quadros")
