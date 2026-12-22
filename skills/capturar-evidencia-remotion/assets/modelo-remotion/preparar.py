#!/usr/bin/env python3
"""Converte o registros.json do roteiro em src/dados.json e copia as capturas e o cursor para public/.

Uso:
  python3 -I preparar.py <registros.json> --titulo "História 1234 · Assunto" [--ponteiro 700,1000]

--ponteiro é a posição inicial da ponta do ponteiro, em coordenadas da captura 1920x1080.
Escolha uma área vazia, longe dos destaques da primeira cena.
O cursor do tema do sistema vem de capturar-evidencia/scripts/cursor_do_sistema.py
(caminho em CURSOR_SCRIPT ou, por padrão, em ~/.claude/skills).
"""
import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

raiz = Path(__file__).resolve().parent
args = argparse.ArgumentParser()
args.add_argument("registros")
args.add_argument("--titulo", required=True)
args.add_argument("--ponteiro", default="960,900")
a = args.parse_args()

registros = json.loads(Path(a.registros).read_text())
(raiz / "public/capturas").mkdir(parents=True, exist_ok=True)
(raiz / "src").mkdir(exist_ok=True)

script_cursor = Path(os.environ.get(
    "CURSOR_SCRIPT", Path.home() / ".claude/skills/capturar-evidencia/scripts/cursor_do_sistema.py"))
cursor = json.loads(subprocess.run(
    ["python3", "-B", str(script_cursor), str(raiz / "public/cursor.png"), "--tamanho", "48"],
    capture_output=True, text=True, check=True).stdout)


def copiar(caminho):
    if not caminho:
        return None
    destino = raiz / "public/capturas" / Path(caminho).name
    shutil.copyfile(caminho, destino)
    return f"capturas/{destino.name}"


cenas = []
for r in registros:
    realces = [{"x": b["x"], "y": b["y"], "w": b["w"], "h": b["h"], "rotulo": b["rotulo"],
                "lupa": b.get("lupa", False), "lado": b.get("lado") or "acima"} for b in r["realces"]]
    cena = {"etapa": r["etapa"], "legenda": r["legenda"], "pausaMs": r["pausa"],
            "antes": copiar(r.get("antes")), "depois": copiar(r["depois"]), "realces": realces,
            "semPonteiro": r.get("semPonteiro", False), "arquivo": r.get("arquivo")}
    if r.get("alvo"):
        alvo = r["alvo"]
        cena["alvo"] = {"x": alvo["x"], "y": alvo["y"], "caixa": alvo["caixa"], "rotulo": alvo["rotulo"]}
    cenas.append(cena)

x, y = (int(v) for v in a.ponteiro.split(","))
dados = {"titulo": a.titulo, "ponteiroInicial": {"x": x, "y": y},
         "cursor": {"natural": cursor["largura"], "xhot": cursor["xhot"], "yhot": cursor["yhot"]},
         "cenas": cenas}
(raiz / "src/dados.json").write_text(json.dumps(dados, ensure_ascii=False, indent=2))
print(len(cenas), "cenas; cursor", cursor["tema"], cursor["largura"], "px")
