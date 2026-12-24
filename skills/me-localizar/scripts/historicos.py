#!/usr/bin/env python3
"""Busca local, somente leitura, em mensagens públicas de três históricos.

Python 3.9+, biblioteca padrão, mais grep e zstd, presentes no Linux Mint.
Não escreve índice, não copia históricos e não interpreta conclusão de trabalho.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import unicodedata
from urllib.parse import unquote


UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
PROVIDERS = ("codex", "claude", "antigravity")
APP_CLAUDE = Path.home() / ".config/Claude/claude-code-sessions"
# Origens abertas pela pessoa; as demais são revisões automáticas e subagentes.
ORIGENS_DA_PESSOA = (None, "user", "chatgpt_handoff")
BLOCKS = re.compile(
    r"<(system-reminder|environment_context|INSTRUCTIONS|skills_instructions|"
    r"environment_details|system|local-command-caveat)\b[^>]*>.*?</\1>", re.S | re.I
)


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def clean_text(text):
    text = BLOCKS.sub("", text).strip()
    if text.startswith(("# AGENTS.md instructions", "<command-name>",
                        "<local-command-stdout>", "<environment_context>")):
        return ""
    # O contexto automático do Codex pode vir junto do pedido, em um só item.
    for start, end in (("========= MEMORY_SUMMARY BEGINS =========",
                        "========= MEMORY_SUMMARY ENDS ========="),):
        text = re.sub(re.escape(start) + r".*?" + re.escape(end), "", text, flags=re.S)
    return text.strip()


def text_blocks(content):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    # Nunca recursar em tool_result, thinking, imagens ou metadados.
    return "\n".join(x.get("text", "") for x in content if isinstance(x, dict)
                     and x.get("type") in ("text", "input_text", "output_text"))


def public_message(provider, record):
    if not isinstance(record, dict):
        return None
    role = stamp = text = uid = None
    if provider == "codex":
        if record.get("type") != "response_item":
            return None  # event_msg repete as mensagens; reasoning é privado.
        payload = record.get("payload", {})
        if not isinstance(payload, dict):
            return None
        if payload.get("type") != "message" or payload.get("channel") in ("analysis", "summary"):
            return None
        role = payload.get("role")
        stamp, uid = record.get("timestamp"), payload.get("id")
        text = text_blocks(payload.get("content"))
    elif provider == "claude":
        if record.get("isCompactSummary"):
            return None  # Resumo automático não é um pedido novo da pessoa.
        role = record.get("type")
        message = record.get("message", {})
        if not isinstance(message, dict):
            return None
        stamp, uid = record.get("timestamp"), record.get("uuid")
        text = text_blocks(message.get("content"))
    elif provider == "antigravity":
        kind = record.get("type")
        if kind == "USER_INPUT":
            role = "user"
        elif kind == "PLANNER_RESPONSE":
            role = "assistant"
        else:
            return None  # GENERIC pode ser saída de ferramenta.
        stamp, uid = record.get("created_at"), str(record.get("step_index", ""))
        text = text_blocks(record.get("content"))
    if role not in ("user", "assistant") or not text:
        return None
    text = clean_text(text)
    if not text:
        return None
    return {"papel": role, "data": stamp, "mensagem": uid, "texto": text}


def native_message(row):
    record = json.loads(row["item_json"])
    kind = record.get("type")
    if kind == "userMessage":
        role, text = "user", text_blocks(record.get("content"))
    elif kind == "agentMessage" and record.get("phase") not in ("analysis", "summary"):
        role, text = "assistant", record.get("text", "")
    else:
        return None
    text = clean_text(text)
    if not text:
        return None
    stamp = row["created_at_ms"]
    date = datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat() if stamp else None
    return {"papel": role, "data": date, "mensagem": row["item_id"], "texto": text}


def open_snapshot(path, notes):
    # O banco principal é lido sem criar arquivos WAL/SHM ou obter permissão de escrita.
    # Havendo journal ativo, a limitação é exposta em vez de copiar o perfil.
    if Path(str(path) + "-wal").exists() and Path(str(path) + "-wal").stat().st_size:
        notes.add(f"{path.name}: leitura do banco principal; alterações no journal ativo podem faltar.")
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def file_session(provider, path):
    if provider == "antigravity":
        parts = path.parts
        return parts[parts.index("brain") + 1]
    matches = UUID.findall(path.name)
    return matches[-1].lower() if matches else path.stem


def claude_catalog(files, notes):
    """Título e identificador do aplicativo, que diferem do nome do arquivo."""
    known, info = {file_session("claude", p) for p in files}, {}
    for path in APP_CLAUDE.glob("*/*/local_*.json"):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            notes.add("Um registro de título do aplicativo Claude não pôde ser lido.")
            continue
        sid = data.get("cliSessionId")
        if sid in known:
            info[sid] = {"id": sid, "title": data.get("title"), "cwd": data.get("cwd"),
                         "archived": data.get("isArchived"), "app_id": data.get("sessionId")}
    for path in files:
        if "subagents" in path.parts:
            info[file_session("claude", path)] = {"thread_source": "subagent"}
    return info


def antigravity_catalog(base, notes):
    """Títulos vistos no aplicativo; conversa com mãe registrada é de subagente."""
    info = {}
    for db in sorted((base / "gemini").glob("antigravity*/conversation_summaries.db")):
        try:
            with open_snapshot(db, notes) as conn:
                for row in conn.execute("SELECT conversation_id,title,preview,workspace_uris,"
                                        "parent_conversation_id FROM conversation_summaries"):
                    known = info.get(row["conversation_id"], {})
                    if known.get("title") or (known.get("preview") and not row["title"]):
                        continue  # A mesma conversa pode estar, incompleta, em outro banco.
                    pastas = json.loads(row["workspace_uris"] or "[]") or [""]
                    info[row["conversation_id"]] = {
                        "title": row["title"] or None, "preview": row["preview"] or None,
                        "cwd": unquote(pastas[0].removeprefix("file://")) or None,
                        "thread_source": "subagent" if row["parent_conversation_id"] else None}
        except (sqlite3.Error, ValueError) as exc:
            notes.add("Títulos do Antigravity indisponíveis: " + str(exc))
    return info


def codex_continuations(files):
    """Conversa longa do Codex vira vários arquivos: ..._<continuação>. Só a primeira tem título."""
    pairs = (UUID.findall(p.name) for p in files)
    return {ids[1].lower(): ids[0].lower() for ids in pairs if len(ids) == 2}


def how_to_open(provider, sid, info):
    if provider == "claude" and info.get("app_id"):
        return "claude://claude.ai/epitaxy/" + info["app_id"]
    if provider == "codex" and info.get("cwd"):
        return f"codex resume {sid} --cd {shlex.quote(info['cwd'])}"
    return None


def discover(base, selected):
    result, coverage, notes = {}, {}, set()
    for provider in selected:
        roots = ([base / "codex" / "sessions", base / "codex" / "archived_sessions"]
                 if provider == "codex" else [base / "claude" / "projects"]
                 if provider == "claude" else
                 [base / "gemini" / x / "brain" for x in
                  ("antigravity", "antigravity-cli", "antigravity-ide")])
        files = {}
        for root in roots:
            if not root.exists():
                continue
            patterns = ("transcript_full.jsonl",) if provider == "antigravity" else ("*.jsonl", "*.jsonl.zst")
            for pattern in patterns:
                for path in root.rglob(pattern):
                    real = path.resolve()
                    # Impede ler arquivos externos introduzidos por um link no histórico.
                    if not real.is_relative_to(base.resolve()):
                        notes.add("Um link para fora da base foi ignorado.")
                        continue
                    files[str(real)] = real
        info = {}
        db = base / "codex" / "state_5.sqlite"
        if provider == "codex" and db.exists():
            try:
                with open_snapshot(db, notes) as conn:
                    columns = {r[1] for r in conn.execute("PRAGMA table_info(threads)")}
                    wanted = [x for x in ("id", "title", "name", "cwd", "archived", "agent_path", "thread_source",
                                          "attached_thread_parent_id") if x in columns]
                    for row in conn.execute("SELECT " + ",".join(wanted) + " FROM threads"):
                        data = dict(row)
                        # "name" é o título visto no aplicativo; "title" pode ser o primeiro pedido.
                        data["title"] = data.get("name") or data.get("title")
                        info[data["id"]] = data
            except sqlite3.Error as exc:
                notes.add("Catálogo Codex indisponível: " + str(exc))
        if provider == "claude":
            info = claude_catalog(files.values(), notes)
        if provider == "antigravity":
            info = antigravity_catalog(base, notes)
        result[provider] = {"files": list(files.values()), "info": info, "native_ids": set(),
                            "continues": codex_continuations(files.values()) if provider == "codex" else {}}
        native = base / "codex" / "thread_history_1.sqlite"
        if provider == "codex" and native.exists():
            try:
                with open_snapshot(native, notes) as conn:
                    ids = {r[0] for r in conn.execute(
                        "SELECT DISTINCT thread_id FROM thread_items WHERE item_type IN ('userMessage','agentMessage')")}
                result[provider]["native_ids"] = ids
                result[provider]["native_db"] = native
                # Com journal ativo o instantâneo pode estar atrasado: conferir também
                # os arquivos evita perder uma retomada recente. Não se copia o banco.
                wal = Path(str(native) + "-wal")
                if not (wal.exists() and wal.stat().st_size):
                    result[provider]["files"] = [p for p in result[provider]["files"]
                                                  if file_session(provider, p) not in ids]
            except sqlite3.Error as exc:
                notes.add("Mensagens nativas Codex indisponíveis: " + str(exc))
        coverage[provider] = {
            "catalogadas": len(info) if info else None,
            "sessoes_com_mensagens_nativas": len(result[provider]["native_ids"]),
            "arquivos_localizados": len(files),
            "arquivos_alternativos_a_pesquisar": len(result[provider]["files"]),
            "estado": ("disponivel" if files or result[provider]["native_ids"] else
                       "somente_catalogo" if info else "indisponivel"),
        }
    return result, coverage, notes


def snippet(text, terms, width=650):
    folded = normalized(text)
    positions = [folded.find(normalized(t)) for t in terms]
    positions = [p for p in positions if p >= 0]
    # Uma coincidência no fim de um relatório não deve esconder a conclusão do início.
    start = max(0, min(positions, default=0) - 150)
    return ("…" if start else "") + text[start:start + width] + ("…" if len(text) > start + width else "")


def matches(text, terms):
    folded = normalized(text)
    return sum(normalized(term) in folded for term in terms)


def native_hits(data, terms, notes):
    path = data.get("native_db")
    if not path:
        return []
    hits = []
    # SQL é parametrizado; são consultados apenas os dois tipos públicos de mensagem.
    candidates = candidate_terms(terms)
    clause = " OR ".join("instr(lower(item_json), lower(?)) > 0" for _ in candidates)
    try:
        with open_snapshot(path, notes) as conn:
            query = ("SELECT thread_id,item_id,item_json,created_at_ms,rollout_ordinal FROM thread_items "
                     "WHERE item_type IN ('userMessage','agentMessage') AND (" + clause + ")")
            for row in conn.execute(query, candidates):
                msg = native_message(row)
                if msg and matches(msg["texto"], terms):
                    hits.append((row["thread_id"], msg, {"tipo": "sqlite", "arquivo": str(path),
                                 "sessao": row["thread_id"], "item": row["item_id"]}))
    except (sqlite3.Error, ValueError) as exc:
        notes.add("Busca Codex incompleta: " + str(exc))
    return hits


def candidate_terms(terms):
    # Históricos podem gravar acentos literalmente ou como escapes JSON.
    return list(dict.fromkeys(value for term in terms for value in
                              (term, json.dumps(term, ensure_ascii=True)[1:-1])))


def matching_lines(path, terms):
    """(linhas numeradas que contêm algum termo, erro). O filtro é do grep, não do Python."""
    command = ["grep", "-naiF"]
    for term in candidate_terms(terms):
        command += ["-e", term]
    env = dict(os.environ, LC_ALL="C")
    unzip = None
    if path.suffix == ".zst":
        unzip = subprocess.Popen(["zstd", "-dcq", "--", str(path)], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL)
        found = subprocess.run(command, stdin=unzip.stdout, capture_output=True, env=env)
        unzip.stdout.close()
        unzip.wait()
    else:
        found = subprocess.run(command + ["--", str(path)], capture_output=True, env=env)
    lines = []
    for line in found.stdout.decode("utf-8", "replace").split("\n"):
        number, sep, content = line.partition(":")
        if sep and number.isdigit():
            lines.append((int(number), content))
    return lines, found.returncode > 1 or bool(unzip and unzip.returncode)


def file_hits(provider, paths, terms):
    hits, notes, raw, rejected, failed = [], set(), 0, 0, 0
    if not paths:
        return hits, notes, raw, rejected
    if not shutil.which("grep"):
        return [], {f"{provider}: grep ausente; arquivos não pesquisados."}, 0, 0
    if not shutil.which("zstd"):
        missing = sum(p.suffix == ".zst" for p in paths)
        if missing:
            notes.add(f"{provider}: zstd ausente; {missing} arquivos compactados não pesquisados.")
            paths = [p for p in paths if p.suffix != ".zst"]
    # Variações de acentos são expandidas pelo chamador com --termo; não se inventa sinônimo.
    with ThreadPoolExecutor(max_workers=4) as pool:
        for path, (lines, error) in zip(paths, pool.map(lambda p: matching_lines(p, terms), paths)):
            failed += error
            for number, content in lines:
                raw += 1
                try:
                    msg = public_message(provider, json.loads(content))
                except (ValueError, KeyError, TypeError):
                    msg = None
                if not msg or not matches(msg["texto"], terms):
                    rejected += 1
                    continue
                hits.append((file_session(provider, path), msg,
                             {"tipo": "arquivo", "arquivo": str(path), "linha": number}))
    if failed:
        notes.add(f"{provider}: busca parcial; {failed} arquivos não puderam ser lidos por inteiro.")
    return hits, notes, raw, rejected


def search(found, terms, limit, notes):
    grouped, raw, rejected = {}, 0, 0
    jobs = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for provider, data in found.items():
            jobs.append((provider, pool.submit(file_hits, provider, data["files"], terms)))
            if provider == "codex":
                for sid, msg, loc in native_hits(data, terms, notes):
                    add_hit(grouped, provider, sid, msg, loc, data, terms)
        for provider, job in jobs:
            hits, warnings, count, ignored = job.result()
            notes.update(warnings)
            raw, rejected = raw + count, rejected + ignored
            for sid, msg, loc in hits:
                add_hit(grouped, provider, sid, msg, loc, found[provider], terms)
    output = []
    for group in grouped.values():
        messages = sorted(group.pop("_hits").values(), key=lambda m: (m["data"] or "", str(m["referencia"])))
        # Conserva primeira ocorrência e as últimas: não confundir história com retomada.
        chosen = messages if len(messages) <= 5 else messages[:1] + messages[-4:]
        group["ocorrencias"] = len(messages)
        group["mensagens_da_pessoa"] = sum(m["papel"] == "user" for m in messages)
        group["ultima_mensagem_correspondente"] = messages[-1]["data"]
        group["evidencias"] = chosen
        output.append(group)
    for provider, data in found.items():
        for sid, info in data["info"].items():
            if (provider, sid) not in grouped and matches(info.get("title") or "", terms):
                output.append({"provedor": provider, "sessao": sid, "titulo": info.get("title"),
                               "pasta": info.get("cwd"), "abrir": how_to_open(provider, sid, info),
                               "automatica": info.get("thread_source") not in ORIGENS_DA_PESSOA,
                               "mensagens_da_pessoa": 0,
                               "correspondencia": "somente_titulo; abrir a conversa antes de concluir",
                               "ocorrencias": 0, "evidencias": []})
    # Revisões automáticas e subagentes não são conversas da pessoa: só contam no total.
    automatic = sum(g["automatica"] for g in output)
    output = [g for g in output if not g["automatica"]]
    # Sem título costuma ser execução pelo terminal, muitas vezes iniciada por outro agente.
    output.sort(key=lambda g: (not g["titulo"], -g["mensagens_da_pessoa"], -g["ocorrencias"],
                               g["provedor"], g["sessao"]))
    return {"resultados": output[:limit], "sessoes_encontradas": len(output),
            "sessoes_automaticas_ignoradas": automatic,
            "sessoes_omitidas_pelo_limite": max(0, len(output) - limit),
            "linhas_de_arquivo_correspondentes": raw, "linhas_nao_publicas_ou_contexto_descartadas": rejected}


def add_hit(groups, provider, sid, msg, loc, data, terms):
    # A referência mantém o identificador da continuação, exigido por "ler".
    sid = data["continues"].get(sid, sid)
    info = data["info"].get(sid, {})
    group = groups.setdefault((provider, sid), {
        "provedor": provider, "sessao": sid, "titulo": info.get("title"),
        "pasta": info.get("cwd"), "arquivada": info.get("archived"),
        "abrir": how_to_open(provider, sid, info),
        "automatica": info.get("thread_source") not in ORIGENS_DA_PESSOA
        or bool(info.get("agent_path") and info["agent_path"].rstrip("/") != "/root"),
        "sessao_pai_registrada": info.get("attached_thread_parent_id"), "_hits": {}})
    if not group["titulo"] and info.get("preview"):
        group["primeiro_pedido"] = info["preview"][:200]
    stamp = msg["data"]
    try:
        date = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        stamp = int(date.timestamp()*1000) if date.tzinfo else stamp
    except (ValueError, AttributeError):
        pass
    key = ((msg["papel"], stamp, msg["texto"]) if stamp is not None else
           (msg["mensagem"] or (msg["papel"], msg["texto"])))
    # A mesma mensagem no banco e no arquivo pode ter identificadores diferentes.
    if key in group["_hits"]:
        return
    group["_hits"][key] = {"papel": msg["papel"], "data": msg["data"],
                           "trecho": snippet(msg["texto"], terms), "referencia": loc}


def file_lines(path):
    if path.suffix == ".zst":
        if not shutil.which("zstd"):
            raise ValueError("zstd ausente; não é possível ler esse arquivo compactado")
        process = subprocess.Popen(["zstd", "-dc", "--", str(path)], stdout=subprocess.PIPE, text=True)
        try:
            yield from process.stdout
        finally:
            process.stdout.close()
            process.terminate()
            process.wait()
    else:
        with path.open() as stream:
            yield from stream


def read_reference(base, args, found, notes):
    if args.item:
        data = found.get("codex", {})
        if not data.get("native_db") or not args.sessao:
            raise ValueError("Leitura de item exige --provedor codex, --sessao e banco nativo disponível")
        with open_snapshot(data["native_db"], notes) as conn:
            rows = conn.execute("SELECT * FROM thread_items WHERE thread_id=? AND item_type IN "
                                "('userMessage','agentMessage') ORDER BY rollout_ordinal", (args.sessao,))
            messages = []
            for row in rows:
                msg = native_message(row)
                if msg:
                    messages.append((row["item_id"], msg))
        indices = [i for i, (uid, _) in enumerate(messages) if uid == args.item]
        if not indices:
            raise ValueError("Item público não encontrado na sessão informada")
        i = indices[0]
        selected = [m for _, m in messages[max(0, i-args.antes):i+args.depois+1]]
    else:
        if not args.arquivo or not args.linha:
            raise ValueError("Leitura de arquivo exige --arquivo e --linha")
        path = Path(args.arquivo).resolve()
        permitted = {p for data in found.values() for p in data["files"]}
        # Arquivos substituídos pela projeção nativa não são usados silenciosamente.
        if path not in permitted:
            raise ValueError("Arquivo não pertence aos históricos de conversa selecionados")
        messages = []
        target = None
        for line_no, line in enumerate(file_lines(path), 1):
            try:
                msg = public_message(args.provedor, json.loads(line))
            except (ValueError, TypeError):
                msg = None
            if msg:
                msg["linha"] = line_no
                messages.append(msg)
                if line_no == args.linha:
                    target = len(messages)-1
            if target is not None and len(messages)-target > args.depois:
                break
        if target is None:
            raise ValueError("A linha indicada não contém uma mensagem pública reconhecida")
        selected = messages[max(0, target-args.antes):target+args.depois+1]
    for msg in selected:
        msg["truncado"] = len(msg["texto"]) > args.max_caracteres
        msg["texto"] = msg["texto"][:args.max_caracteres]
    return {"mensagens": selected}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path.home()/"repos/agentes/.sessions")
    sub = parser.add_subparsers(dest="command", required=True)
    inv = sub.add_parser("inventariar")
    inv.add_argument("--provedor", choices=PROVIDERS, action="append")
    query = sub.add_parser("buscar")
    query.add_argument("assunto")
    query.add_argument("--termo", action="append", default=[])
    query.add_argument("--provedor", choices=PROVIDERS, action="append")
    query.add_argument("--limite", type=int, default=12)
    reader = sub.add_parser("ler")
    reader.add_argument("--provedor", choices=PROVIDERS, required=True)
    reader.add_argument("--arquivo")
    reader.add_argument("--linha", type=int)
    reader.add_argument("--sessao")
    reader.add_argument("--item")
    reader.add_argument("--antes", type=int, default=1)
    reader.add_argument("--depois", type=int, default=2)
    reader.add_argument("--max-caracteres", type=int, default=8000)
    args = parser.parse_args(argv)
    if args.command == "buscar" and (not args.assunto.strip() or args.limite < 1):
        parser.error("Assunto deve ser preenchido e limite deve ser positivo")
    if args.command == "ler" and (args.antes < 0 or args.depois < 0 or args.max_caracteres < 1):
        parser.error("Limites de leitura inválidos")
    providers = [args.provedor] if args.command == "ler" else (args.provedor or PROVIDERS)
    found, coverage, notes = discover(args.base.resolve(), providers)
    output = {"cobertura": coverage}
    if args.command == "buscar":
        terms = list(dict.fromkeys([args.assunto] + args.termo))
        output.update(search(found, terms, args.limite, notes))
    elif args.command == "ler":
        try:
            output.update(read_reference(args.base, args, found, notes))
        except ValueError as exc:
            parser.error(str(exc))
    output["limitacoes"] = sorted(notes) + [
        "Somente históricos locais descobertos; contas web e formatos não reconhecidos não estão cobertos.",
        "A ordem segue quantas mensagens da pessoa citam o termo; a última ocorrência não comprova avanço no assunto.",
        "A projeção nativa e as mensagens reconhecidas podem ser parciais; ausência de resultado não prova ausência de conversa."
    ]
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
