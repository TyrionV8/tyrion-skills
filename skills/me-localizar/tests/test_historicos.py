"""Cenários sintéticos: seleção pública, continuidade, formatos e limites de leitura."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1]/"scripts/historicos.py"
spec = importlib.util.spec_from_file_location("historicos", SCRIPT)
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)


class HistoryScenarios(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def run_cli(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            h.main(["--base", str(self.base), *args])
        return json.loads(output.getvalue())

    def write(self, provider, records, sid="11111111-1111-4111-8111-111111111111", compressed=False):
        folder = self.base/provider/("projects" if provider == "claude" else "archived_sessions")
        folder.mkdir(parents=True, exist_ok=True)
        path = folder/(sid+".jsonl")
        path.write_text("\n".join(json.dumps(d, ensure_ascii=True) for d in records)+"\n")
        if compressed:
            subprocess.run(["zstd", "-q", str(path), "-o", str(path)+".zst"], check=True)
            path.unlink()
            path = Path(str(path)+".zst")
        return path

    def claude(self, role, content, uid):
        return {"type": role, "uuid": uid, "timestamp": "2026-01-01T12:00:00Z",
                "message": {"role": role, "content": content}}

    def test_public_selection_excludes_thinking_tool_output_and_context(self):
        self.write("claude", [
            self.claude("assistant", [{"type": "thinking", "thinking": "Assunto Segredo"}], "a"),
            self.claude("user", [{"type": "tool_result", "content": "Assunto Segredo"}], "b"),
            self.claude("user", "<system-reminder>Assunto Segredo</system-reminder>oi", "c"),
            self.claude("user", "# AGENTS.md instructions\nAssunto Segredo", "d"),
            dict(self.claude("user", "Resumo: Assunto Segredo", "e"), isCompactSummary=True)])
        result = self.run_cli("buscar", "Assunto Segredo")
        self.assertEqual(result["sessoes_encontradas"], 0)

    def test_localization_can_have_later_authorized_work(self):
        path = self.write("claude", [
            self.claude("user", "Quero me localizar no Projeto Exemplo", "a"),
            self.claude("assistant", "Projeto Exemplo: falta enviar a alteração", "b"),
            self.claude("user", "Pode enviar", "c"),
            self.claude("assistant", "Projeto Exemplo: envio concluído; falta conferir a tela", "d")])
        result = self.run_cli("buscar", "Projeto Exemplo")
        self.assertEqual(result["sessoes_encontradas"], 1)
        self.assertIn("envio concluído", result["resultados"][0]["evidencias"][-1]["trecho"])
        read = self.run_cli("ler", "--provedor", "claude", "--arquivo", str(path),
                            "--linha", "2", "--antes", "0", "--depois", "2")
        self.assertEqual([m["mensagem"] for m in read["mensagens"]], ["b", "c", "d"])

    def test_codex_private_and_duplicate_event_are_excluded(self):
        records = [
            {"type": "response_item", "payload": {"type": "message", "role": "assistant",
             "channel": "analysis", "content": [{"type": "output_text", "text": "Projeto Exemplo"}]}},
            {"type": "event_msg", "payload": {"type": "agent_message", "message": "Projeto Exemplo"}},
            {"type": "response_item", "timestamp": "2026-01-01T12:00:00Z", "payload": {
             "id": "public", "type": "message", "role": "assistant", "channel": "final",
             "content": [{"type": "output_text", "text": "Projeto Exemplo terminou a revisão"}]}}]
        self.write("codex", records)
        result = self.run_cli("buscar", "Projeto Exemplo")
        self.assertEqual(result["resultados"][0]["ocorrencias"], 1)

    @unittest.skipUnless(shutil.which("zstd"), "zstd ausente")
    def test_compressed_archived_transcript_and_json_accent(self):
        self.write("codex", [{"type": "response_item", "payload": {
            "type": "message", "role": "user", "content": [{"type": "input_text", "text": "Projeto Íris"}]}}], compressed=True)
        result = self.run_cli("buscar", "Projeto Íris")
        self.assertEqual(result["sessoes_encontradas"], 1)

    def test_antigravity_public_output_only(self):
        folder = self.base/"gemini/antigravity/brain/22222222-2222-4222-8222-222222222222/.system_generated/logs"
        folder.mkdir(parents=True)
        rows = [{"type": "GENERIC", "content": "Projeto Oculto"},
                {"type": "PLANNER_RESPONSE", "thinking": "Projeto Oculto"},
                {"type": "PLANNER_RESPONSE", "content": "Projeto Público: pronto", "step_index": 3}]
        (folder/"transcript_full.jsonl").write_text("\n".join(json.dumps(x) for x in rows))
        self.assertEqual(self.run_cli("buscar", "Projeto Oculto")["sessoes_encontradas"], 0)
        self.assertEqual(self.run_cli("buscar", "Projeto Público")["sessoes_encontradas"], 1)

    def native(self):
        folder = self.base/"codex"
        folder.mkdir(parents=True)
        conn = sqlite3.connect(folder/"thread_history_1.sqlite")
        conn.execute("CREATE TABLE thread_items(thread_id text,item_id text,item_json text,created_at_ms integer,rollout_ordinal integer,item_type text)")
        for ordinal, (kind, data) in enumerate([
            ("userMessage", {"type": "userMessage", "content": [{"type": "text", "text": "Projeto Exemplo"}]}),
            ("reasoning", {"type": "reasoning", "text": "Projeto Exemplo Privado"}),
            ("agentMessage", {"type": "agentMessage", "text": "Projeto Exemplo foi revisado", "phase": "final"})]):
            conn.execute("INSERT INTO thread_items VALUES(?,?,?,?,?,?)", ("sessao-nativa", str(ordinal), json.dumps(data), 1000000+ordinal, ordinal, kind))
        conn.commit();conn.close()

    def test_native_projection_and_specific_read(self):
        self.native()
        result = self.run_cli("buscar", "Projeto Exemplo")
        self.assertEqual(result["resultados"][0]["ocorrencias"], 2)
        read = self.run_cli("ler", "--provedor", "codex", "--sessao", "sessao-nativa", "--item", "0")
        self.assertEqual([m["mensagem"] for m in read["mensagens"]], ["0", "2"])
        self.assertNotIn("Privado", json.dumps(read))

    def test_active_journal_keeps_new_file_message_and_deduplicates_old_one(self):
        self.native()
        # Simula um journal ativo sem escrever no banco principal de leitura.
        (self.base/"codex/thread_history_1.sqlite-wal").write_text("pending")
        self.write("codex", [
            {"type": "response_item", "timestamp": "1970-01-01T00:16:40Z", "payload": {
                "type": "message", "role": "user", "content": [{"type": "input_text", "text": "Projeto Exemplo"}]}},
            {"type": "response_item", "timestamp": "1970-01-01T00:17:00Z", "payload": {
                "type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Projeto Exemplo: atualização nova"}]}}],
            sid="sessao-nativa")
        result = self.run_cli("buscar", "Projeto Exemplo")
        self.assertEqual(result["resultados"][0]["ocorrencias"], 3)
        self.assertIn("atualização nova", result["resultados"][0]["evidencias"][-1]["trecho"])
        self.assertTrue(any("journal ativo" in note for note in result["limitacoes"]))

    def test_cannot_read_unrelated_file_or_symlink(self):
        outside = self.base/"outside.jsonl"
        outside.write_text(json.dumps(self.claude("user", "Projeto Exemplo", "a")))
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                self.run_cli("ler", "--provedor", "claude", "--arquivo", str(outside), "--linha", "1")

    def test_repeatable_order_distinct_sessions_and_unavailable_sources(self):
        self.write("claude", [self.claude("user", "Projeto Exemplo", "a")])
        self.write("claude", [self.claude("user", "Projeto Exemplo", "a")], sid="33333333-3333-4333-8333-333333333333")
        first = self.run_cli("buscar", "Projeto Exemplo", "--limite", "1")
        self.assertEqual(first, self.run_cli("buscar", "Projeto Exemplo", "--limite", "1"))
        self.assertEqual(first["sessoes_encontradas"], 2)
        self.assertEqual(first["sessoes_omitidas_pelo_limite"], 1)
        self.assertEqual(first["cobertura"]["antigravity"]["estado"], "indisponivel")

    def test_missing_decompressor_marks_partial_search(self):
        with mock.patch.object(h.shutil, "which", side_effect=lambda name: "/bin/grep" if name == "grep" else None):
            hits, notes, _, _ = h.file_hits("codex", [self.base/"sample.jsonl.zst"], ["Exemplo"])
        self.assertEqual(hits, [])
        self.assertTrue(any("não pesquisados" in x for x in notes))

    def test_automatic_reviews_are_counted_but_not_listed(self):
        folder = self.base/"codex"
        folder.mkdir()
        conn = sqlite3.connect(folder/"state_5.sqlite")
        conn.execute("CREATE TABLE threads(id text,title text,name text,cwd text,thread_source text)")
        pessoa, revisao = "44444444-4444-4444-8444-444444444444", "55555555-5555-4555-8555-555555555555"
        conn.execute("INSERT INTO threads VALUES(?,?,?,?,?)", (pessoa, "primeiro pedido", "Título visto", "/meu projeto", "user"))
        conn.execute("INSERT INTO threads VALUES(?,?,?,?,?)", (revisao, "Guardian review", None, "/x", "guardian_review"))
        conn.commit();conn.close()
        message = [{"type": "response_item", "payload": {"type": "message", "role": "user",
                    "content": [{"type": "input_text", "text": "Projeto Exemplo"}]}}]
        self.write("codex", message, sid=pessoa)
        self.write("codex", message, sid=revisao)
        result = self.run_cli("buscar", "Projeto Exemplo")
        self.assertEqual([r["titulo"] for r in result["resultados"]], ["Título visto"])
        self.assertEqual(result["resultados"][0]["abrir"], f"codex resume {pessoa} --cd '/meu projeto'")
        self.assertEqual(result["sessoes_automaticas_ignoradas"], 1)

    def test_codex_continuation_uses_title_of_first_session(self):
        folder = self.base/"codex"
        folder.mkdir()
        first, later = "44444444-4444-4444-8444-444444444444", "55555555-5555-4555-8555-555555555555"
        conn = sqlite3.connect(folder/"state_5.sqlite")
        conn.execute("CREATE TABLE threads(id text,title text,name text,cwd text,thread_source text)")
        conn.execute("INSERT INTO threads VALUES(?,?,?,?,?)", (first, "", "Título visto", "/x", "user"))
        conn.commit();conn.close()
        def message(text):
            return [{"type": "response_item", "payload": {"type": "message", "role": "user",
                     "content": [{"type": "input_text", "text": text}]}}]
        self.write("codex", message("Projeto Exemplo"), sid="rollout-" + first)
        self.write("codex", message("Projeto Exemplo, parte 2"), sid=f"rollout-{first}_{later}")
        result = self.run_cli("buscar", "Projeto Exemplo")
        self.assertEqual([(r["titulo"], r["sessao"], r["ocorrencias"]) for r in result["resultados"]],
                         [("Título visto", first, 2)])

    def test_antigravity_title_and_subagent(self):
        folder = self.base/"gemini/antigravity"
        ids = {k: f"{k}"*8 + "-2222-4222-8222-222222222222" for k in "678"}
        for sid in ids.values():
            logs = folder/"brain"/sid/".system_generated/logs"
            logs.mkdir(parents=True)
            (logs/"transcript_full.jsonl").write_text(json.dumps(
                {"type": "USER_INPUT", "content": "Projeto Exemplo", "step_index": 1}))
        conn = sqlite3.connect(folder/"conversation_summaries.db")
        conn.execute("CREATE TABLE conversation_summaries(conversation_id text,title text,preview text,"
                     "workspace_uris text,parent_conversation_id text)")
        conn.executemany("INSERT INTO conversation_summaries VALUES(?,?,?,?,?)", [
            (ids["6"], "", "Pedido inicial", '["file:///minha%20pasta"]', ""),
            (ids["7"], "Título visto", "", "[]", ""), (ids["8"], "", "", "[]", ids["7"])])
        conn.commit();conn.close()
        result = self.run_cli("buscar", "Projeto Exemplo")
        self.assertEqual([(r["titulo"], r.get("primeiro_pedido")) for r in result["resultados"]],
                         [("Título visto", None), (None, "Pedido inicial")])
        self.assertEqual(result["resultados"][1]["pasta"], "/minha pasta")
        self.assertEqual(result["sessoes_automaticas_ignoradas"], 1)

    def test_corrupt_compressed_file_is_reported(self):
        path = self.write("codex", [])
        path.rename(str(path)+".zst")
        self.assertTrue(any("busca parcial" in x for x in self.run_cli("buscar", "Projeto Exemplo")["limitacoes"]))

    def test_title_only_is_candidate_without_fabricated_evidence(self):
        folder = self.base/"codex"
        folder.mkdir()
        conn = sqlite3.connect(folder/"state_5.sqlite")
        conn.execute("CREATE TABLE threads(id text,title text,cwd text)")
        conn.execute("INSERT INTO threads VALUES(?,?,?)", ("exemplo", "Projeto Íris", "/projeto"))
        conn.commit();conn.close()
        result = self.run_cli("buscar", "Projeto Íris")
        self.assertEqual(result["resultados"][0]["evidencias"], [])
        self.assertIn("somente_titulo", result["resultados"][0]["correspondencia"])
        self.assertEqual(result["cobertura"]["codex"]["estado"], "somente_catalogo")


if __name__ == "__main__":
    unittest.main()
