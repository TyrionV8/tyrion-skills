#!/usr/bin/env python3
"""Monta o cartão de localização a partir de um JSON recebido na entrada padrão.

Garante que o cartão saia igual em qualquer agente: mesma ordem, mesmos limites de
tamanho e nenhum código interno. Usa apenas a biblioteca padrão do Python 3.9+ e não
grava arquivos.

  python3 cartao.py --formato visual < dados.json   # HTML para o desenho no Claude
  python3 cartao.py --formato texto  < dados.json   # Markdown para os demais agentes

Campos:
  assunto   nome pelo qual a pessoa conhece o assunto
  estado    poucas palavras; se a evidência for antiga, inclua a data
  tom       tranquilo | andamento | atencao
  resumo    o que é e onde parou, com a data
  decisao   {"pergunta", "motivo"}; omitir se nada depender da pessoa
  falta     lista de {"item", "precisa", "icone"}; icone é opcional (nome Tabler)
  historia  lista de {"data": "DD/MM", "fato", "sessao", "origem"}; sessao é o título que a
            pessoa vê no aplicativo e origem é Codex, Claude ou Antigravity. Momentos
            seguidos da mesma sessão saem juntos, sem repetir o nome nem a data
  sugestoes lista de {"acao", "porque", "quem"}, da mais recomendada para a menos; quem é
            "agente" (pode ser feita agora) ou "pessoa" (depende dela)
"""
import argparse
from html import escape
from itertools import groupby
import json
import re
import sys

# Limites medidos no cartão aprovado, com pequena folga.
LIMITE_PALAVRAS = {"assunto": 5, "estado": 7, "resumo": 32, "pergunta": 12, "motivo": 25,
                   "item": 14, "precisa": 14, "fato": 20, "acao": 12, "porque": 16}
LIMITE_TOTAL = 180  # sem contar as sugestões, que têm limite próprio
MAXIMO_FALTA = 3
MOMENTOS = (3, 6)
ORIGENS = ("Codex", "Claude", "Antigravity")
LETRAS_SESSAO = 70
MAXIMO_SUGESTOES = 3
QUEM = {"agente": "Posso fazer agora", "pessoa": "Depende de você"}
TONS = {"tranquilo": "success", "andamento": "accent", "atencao": "warning"}
TITULO_HISTORIA = "Como chegou até aqui"
TITULO_SUGESTOES = "O que fazer em seguida"
CONVITE = "Responda com o número para começar."

PROIBIDOS = (
    (re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b"), "código de commit ou identificador"),
    (re.compile(r"(?:^|\s)[~.]?/\w[\w.-]*/"), "caminho de pasta"),
    (re.compile(r"\b[\w-]+\.(?:md|py|js|ts|json|jsonl|html|sh|rs|sql|toml|ya?ml)\b", re.I), "nome de arquivo"),
    (re.compile(r"`"), "trecho de código"),
)


def palavras(texto):
    return len(texto.split())


def conferir(dados):
    """Lista o que impede o cartão de sair no formato aprovado."""
    problemas, vistos = [], []

    def campo(origem, chave, rotulo, obrigatorio=True):
        valor = origem.get(chave) if isinstance(origem, dict) else None
        if not isinstance(valor, str) or not valor.strip():
            if obrigatorio:
                problemas.append(f"{rotulo}: falta preencher")
            return
        vistos.append(valor)
        limite = LIMITE_PALAVRAS[chave]
        if palavras(valor) > limite:
            problemas.append(f"{rotulo}: {palavras(valor)} palavras; o máximo é {limite}")
        for padrao, nome in PROIBIDOS:
            achado = padrao.search(valor)
            if achado:
                problemas.append(f"{rotulo}: contém {nome} ({achado.group().strip()}); diga em palavras comuns")

    for chave in ("assunto", "estado", "resumo"):
        campo(dados, chave, chave)
    if dados.get("tom", "tranquilo") not in TONS:
        problemas.append("tom: use " + ", ".join(TONS))
    decisao = dados.get("decisao")
    if decisao:
        campo(decisao, "pergunta", "decisao.pergunta")
        campo(decisao, "motivo", "decisao.motivo")
        if not str(decisao.get("pergunta", "")).rstrip().endswith("?"):
            problemas.append("decisao.pergunta: escreva como pergunta; recomendação não é decisão")
    falta = dados.get("falta") or []
    if len(falta) > MAXIMO_FALTA:
        problemas.append(f"falta: {len(falta)} itens; escolha os {MAXIMO_FALTA} que mais importam")
    for i, item in enumerate(falta, 1):
        campo(item, "item", f"falta {i}")
        campo(item, "precisa", f"falta {i}, o que precisa")
        if isinstance(item, dict) and not re.fullmatch(r"[a-z0-9-]*", str(item.get("icone", ""))):
            problemas.append(f"falta {i}: icone inválido")
    historia = dados.get("historia") or []
    if not MOMENTOS[0] <= len(historia) <= MOMENTOS[1]:
        problemas.append(f"historia: {len(historia)} momentos; use de {MOMENTOS[0]} a {MOMENTOS[1]}")
    for i, momento in enumerate(historia, 1):
        campo(momento, "fato", f"momento {i}")
        if not re.fullmatch(r"\d{2}/\d{2}(?:/\d{4})?", str(momento.get("data", "") if isinstance(momento, dict) else "")):
            problemas.append(f"momento {i}: data no formato DD/MM ou DD/MM/AAAA")
        sessao, origem = (momento.get(k) if isinstance(momento, dict) else None for k in ("sessao", "origem"))
        # O título é copiado do aplicativo: não conta no limite de palavras nem é reescrito.
        if not isinstance(sessao, str) or not sessao.strip():
            problemas.append(f"momento {i}: falta o nome da sessão")
        elif PROIBIDOS[0][0].search(sessao):
            problemas.append(f"momento {i}: use o título da sessão, não o identificador")
        if origem not in ORIGENS:
            problemas.append(f"momento {i}: origem deve ser " + ", ".join(ORIGENS))
    total = sum(palavras(v) for v in vistos)
    sugestoes = dados.get("sugestoes") or []
    if not 1 <= len(sugestoes) <= MAXIMO_SUGESTOES:
        problemas.append(f"sugestoes: {len(sugestoes)} itens; use de 1 a {MAXIMO_SUGESTOES}")
    for i, sugestao in enumerate(sugestoes, 1):
        campo(sugestao, "acao", f"sugestão {i}")
        campo(sugestao, "porque", f"sugestão {i}, o porquê")
        if not isinstance(sugestao, dict) or sugestao.get("quem") not in QUEM:
            problemas.append(f"sugestão {i}: quem deve ser " + " ou ".join(QUEM))
    if total > LIMITE_TOTAL:
        problemas.append(f"total: {total} palavras; o máximo é {LIMITE_TOTAL}")
    return problemas


def nome_sessao(momento):
    nome = " ".join(momento["sessao"].split())
    return nome if len(nome) <= LETRAS_SESSAO else nome[:LETRAS_SESSAO - 1].rstrip() + "…"


def conversas(historia):
    """[(origem, título, [(data ou "" se repetida, fato), ...]), ...], na ordem recebida."""
    blocos = []
    for (origem, titulo), momentos in groupby(historia, key=lambda m: (m["origem"], nome_sessao(m))):
        linhas, anterior = [], None
        for m in momentos:
            linhas.append(("" if m["data"] == anterior else m["data"], m["fato"]))
            anterior = m["data"]
        blocos.append((origem, titulo, linhas))
    return blocos


def texto(d):
    linhas = [f"**{d['assunto']}** · {d['estado']}", "", d["resumo"]]
    if d.get("decisao"):
        linhas += ["", f"> **Para decidir: {d['decisao']['pergunta']}**  ", f"> {d['decisao']['motivo']}"]
    if d.get("falta"):
        linhas.append("")
        linhas += [f"- **{f['item']}**  \n  {f['precisa']}" for f in d["falta"]]
    linhas += ["", f"**{TITULO_HISTORIA}**", ""]
    for origem, titulo, momentos in conversas(d["historia"]):
        fatos = [f"**{data}** {fato}" if data else fato for data, fato in momentos]
        linhas.append("  \n  ".join([f"- {origem}: *{titulo}*"] + fatos))
    linhas += ["", f"**{TITULO_SUGESTOES}**", ""]
    linhas += [f"{i}. **{s['acao']}** ({QUEM[s['quem']].lower()})  \n   {s['porque']}"
               for i, s in enumerate(d["sugestoes"], 1)]
    return "\n".join(linhas + ["", CONVITE])


ESTILO = """<style>
.row{display:flex;gap:12px;align-items:flex-start;padding:12px 0;border-top:0.5px solid var(--border)}
.row i{font-size:20px;line-height:24px;color:var(--text-secondary)}
.row p,.ev p{margin:0;font-size:15px;line-height:1.6}
.sub{color:var(--text-secondary)}
.ev{display:grid;grid-template-columns:auto 17px minmax(0,1fr);gap:0 10px}
.ev time{font-size:13px;line-height:24px;color:var(--text-secondary);text-align:right}
.ev .ln{display:flex;flex-direction:column;align-items:center}
.ev .dot{width:9px;height:9px;border-radius:50%;background:var(--border-stronger);margin-top:8px;flex:none}
.ev .bar{width:1px;flex:1;background:var(--border-strong)}
.ev .dot+.bar{margin-top:4px}
.ev p{padding-bottom:4px}
.ev .ses{font-size:13px;line-height:24px;padding:0;color:var(--text-secondary)}
.ev .ses b{font-weight:500;color:var(--text-primary)}
.num{min-width:20px;font-size:15px;line-height:24px;font-weight:500;color:var(--text-accent);text-align:center}
.quem{font-size:12px;color:var(--text-secondary);background:var(--bg-neutral);padding:2px 8px;border-radius:var(--radius);white-space:nowrap}
</style>"""


def visual(d):
    e = {k: escape(d[k]) for k in ("assunto", "estado", "resumo")}
    cor = TONS[d.get("tom", "tranquilo")]
    partes = [
        f'<h2 class="sr-only">Onde parou o assunto {e["assunto"]}: {e["estado"]}. {e["resumo"]}</h2>', ESTILO,
        '<div style="background:var(--surface-2);border:0.5px solid var(--border);border-radius:12px;padding:1.25rem 1.5rem">',
        '<div style="display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;margin-bottom:4px">'
        f'<h3 style="margin:0;font-size:18px;font-weight:500">{e["assunto"]}</h3>'
        f'<span style="background:var(--bg-{cor});color:var(--text-{cor});font-size:12px;padding:3px 10px;'
        f'border-radius:var(--radius)">{e["estado"]}</span></div>',
        f'<p class="sub" style="margin:0 0 14px;font-size:15px;line-height:1.6">{e["resumo"]}</p>']
    if d.get("decisao"):
        partes.append(
            '<div class="row" style="background:var(--bg-warning);border-top:0;border-radius:var(--radius);'
            'padding:12px;margin-bottom:4px"><i class="ti ti-help-circle" style="color:var(--text-warning)" aria-hidden="true"></i>'
            '<p style="color:var(--text-warning)"><span style="font-weight:500">Para decidir: '
            f'{escape(d["decisao"]["pergunta"])}</span><br>{escape(d["decisao"]["motivo"])}</p></div>')
    for i, f in enumerate(d.get("falta") or []):
        borda = ' style="border-top:0"' if i == 0 else ""
        partes.append(
            f'<div class="row"{borda}><i class="ti ti-{f.get("icone") or "circle-dashed"}" aria-hidden="true"></i>'
            f'<p><span style="font-weight:500">{escape(f["item"])}</span><br>'
            f'<span class="sub">{escape(f["precisa"])}</span></p></div>')
    titulo = ('<h4 style="margin:14px 0 10px;padding-top:16px;border-top:0.5px solid var(--border);'
              'font-size:16px;font-weight:500">{}</h4>')
    partes.append(titulo.format(TITULO_HISTORIA))
    largura = 72 if any(len(m["data"]) > 5 for m in d["historia"]) else 42
    linha = ('<div class="ev"><time style="min-width:' + str(largura) + 'px">{}</time><span class="ln">{}'
             '<span class="bar"></span></span>{}</div>')
    blocos = conversas(d["historia"])
    for i, (origem, nome, momentos) in enumerate(blocos):
        partes.append(linha.format("", '<span class="dot"></span>',
                                   f'<p class="ses"><b>{escape(origem)}</b> · {escape(nome)}</p>'))
        for j, (data, fato) in enumerate(momentos):
            fim = ' style="padding-bottom:16px"' if j == len(momentos) - 1 and i < len(blocos) - 1 else ""
            partes.append(linha.format(escape(data), "", f'<p{fim}>{escape(fato)}</p>'))
    partes.append(titulo.format(TITULO_SUGESTOES))
    for i, s in enumerate(d["sugestoes"], 1):
        borda = ' style="border-top:0;padding-top:0"' if i == 1 else ""
        partes.append(
            f'<div class="row"{borda}><span class="num">{i}</span><p><span style="font-weight:500">{escape(s["acao"])}</span> '
            f'<span class="quem">{QUEM[s["quem"]]}</span><br><span class="sub">{escape(s["porque"])}</span></p></div>')
    partes.append(f'<p class="sub" style="margin:4px 0 0;font-size:13px">{CONVITE}</p>')
    return "\n".join(partes + ["</div>"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--formato", choices=("visual", "texto"), required=True)
    args = parser.parse_args(argv)
    try:
        dados = json.load(sys.stdin)
    except ValueError as erro:
        parser.error(f"JSON inválido: {erro}")
    if not isinstance(dados, dict):
        parser.error("O JSON deve ser um objeto com os campos do cartão")
    problemas = conferir(dados)
    if problemas:
        print("O cartão não foi montado. Corrija e rode de novo:\n- " + "\n- ".join(problemas), file=sys.stderr)
        return 1
    print(visual(dados) if args.formato == "visual" else texto(dados))
    return 0


if __name__ == "__main__":
    sys.exit(main())
