"""T103 `agmux -r` with the codex and agy sources (T102). Spec: specs/m6-recall/design.md §3 (codex: $CODEX_HOME/sessions/**/rollout-*.jsonl, sentences = response_item message user input_text /
assistant output_text minus codex's injected blocks, cwd from session_meta else the first turn_context, resume `codex resume <id>` in the session's directory; agy: ~/.gemini/antigravity-cli/history.jsonl,
only your inputs, slash_command lines and lines without conversationId dropped, resume `agy --conversation <id>` in the workspace), specs/m3-config/tasks.md T103.

A throw-away HOME holds the standard Claude / pi corpus (lib_recall.corpus) plus two codex rollouts (an interactive one with a branch, an `exec` one whose cwd is only in turn_context) and one agy history
with two conversations and the lines that must not count. The program runs in a real tmux pane (capture-pane is the screen); PATH holds fake codex / agy that write down their argv and cwd."""
import os, re, shlex, time, unittest
from lib import wait
from lib_recall import *

CX, CX_EXEC = "019e0100-aaaa-7bbb-8ccc-0000000000c1", "019e0100-aaaa-7bbb-8ccc-0000000000c2"
AG, AG2 = "15543a49-aaaa-4bbb-8ccc-0000000000a1", "15543a49-aaaa-4bbb-8ccc-0000000000a2"
# what shows of each session in the list (the name column is cut at ~28 columns); the corpus' Claude / pi sessions as in test_t76
NAMES = {"cx": "the invoice pdf", "cx_exec": "flaky nightly build", "ag": "rotate the signing", "ag2": "track the nightly",
         "cart": "cart-fix", "audit": "Audit log", "gone": "vanished helper", "pi_audit": "audit-owner", "pi_plain": "checkout flow"}
IDS = {"cx": CX, "cx_exec": CX_EXEC, "ag": AG, "ag2": AG2}
OLD = {"cart", "audit", "gone", "pi_audit", "pi_plain"}
CODEX, AGY = {"cx", "cx_exec"}, {"ag", "ag2"}


def fixture(env, codex_home=None):
    c = corpus(env); shop, ledger = (str(env.home / "work" / n) for n in ("shopcart", "ledger"))
    reports = env.home / "work" / "reports"; reports.mkdir(parents=True, exist_ok=True)
    env.codex_file(CX, codex_lines(CX, shop, [("u", "the invoice pdf renders blank pages"), ("a", "The renderer drops the embedded fonts."), ("u", "keep the fonts in the bundle")],
                                   branch="fix/invoice"), age=5, home=codex_home)
    env.codex_file(CX_EXEC, codex_lines(CX_EXEC, ledger, [("u", "flaky nightly build on arm runners"), ("a", "The arm job reuses a stale cache key.")], meta_cwd=False, source="exec"),
                   age=15, home=codex_home, day="2026/12/01")
    env.agy_history([agy_line(None, ledger, "/help", 30, "slash_command"), agy_line(AG2, str(reports), "/model", 26, "slash_command"),
                     agy_line(AG2, str(reports), "track the nightly reports in one table", 25), agy_line(AG, ledger, "rotate the signing keys before friday", 8),
                     agy_line(None, ledger, "orphan input nobody owns", 7), agy_line(AG, ledger, "/compact", 6, "slash_command"), agy_line(AG, ledger, "also update the key docs", 3)])
    return c, shop, ledger, str(reports)


def halves(t):
    """(list, preview): the text left and right of the `┃┃` where the two boxes meet, row by row"""
    rows = [l.split("┃┃", 1) for l in t.text().splitlines() if "┃┃" in l]; return "\n".join(r[0] for r in rows), "\n".join(r[1] for r in rows)


class Base(unittest.TestCase):
    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); self.c, self.shop, self.ledger, self.reports = fixture(self.env)

    def ui(self, w=140, h=40, cwd=None, **kw):
        t = RTerm(self.env, args="-r", w=w, h=h, cwd=cwd, **kw); self.addCleanup(t.close)
        self.assertTrue(wait(lambda: self.shown(t) == set(NAMES), 10), "every session of the fixture is listed:\n" + t.text()); return t

    def shown(self, t):
        lst = halves(t)[0]; return {k for k, n in NAMES.items() if n in lst}

    def settle(self, t, want, timeout=5):
        """with no query: the list shows exactly these sessions (names are whole only without a query: a hit cuts the name around itself)"""
        self.assertTrue(wait(lambda: self.shown(t) == set(want), timeout), f"want {sorted(want)}, list shows {sorted(self.shown(t))}:\n{t.text()}")

    def none(self, t, timeout=5):
        self.assertTrue(wait(lambda: re.search(r"━ 0/\d+ ", t.text()) and "no session matches" in t.text(), timeout), t.text())

    def find(self, t, q, want):
        """type q: exactly one session matches and it is `want` (its id is in the preview); returns the preview"""
        t.lit(q); self.assertTrue(wait(lambda: re.search(r"━ 1/\d+ ", t.text()) and IDS[want] in halves(t)[1], 5), f"{q} finds only {want}:\n{t.text()}"); time.sleep(0.3); return halves(t)[1]

    def real(self, p): return os.path.realpath(p)


class Search(Base):
    def test_dump_lists_both_new_sources_with_their_ids_and_source_labels(self):
        rows, r = self.env.dump(); self.assertEqual(r.returncode, 0, r.stderr); got = {(x.source, x.id) for x in rows}
        self.assertLessEqual({("codex", CX), ("codex", CX_EXEC), ("agy", AG), ("agy", AG2)}, got, rows); self.assertEqual(len(rows), 9, "5 claude / pi + 2 codex + 2 agy, each once")
        by = {x.id: x for x in rows}; self.assertEqual((by[CX].project, by[CX].branch), ("shopcart", "fix/invoice")); self.assertEqual(by[CX_EXEC].project, "ledger", "exec session: cwd from turn_context")
        self.assertEqual(by[AG].project, "ledger"); self.assertEqual(by[AG2].project, "reports")

    def test_a_codex_session_is_found_by_what_you_said_and_the_preview_says_codex(self):
        t = self.ui(); pv = self.find(t, "'blank pages", "cx")
        self.assertRegex(pv, r"codex · fix/invoice"); self.assertIn(CX, pv); self.assertIn("~/work/shopcart", pv)
        self.assertIn("the invoice pdf renders blank pages", pv); self.assertIn("The renderer drops the embedded fonts.", pv, "codex keeps the agent's answers")

    def test_a_codex_session_is_found_by_what_the_agent_said_too(self):
        self.find(self.ui(), "'embedded fonts", "cx")

    def test_a_codex_exec_session_is_found_and_its_directory_comes_from_turn_context(self):
        pv = self.find(self.ui(), "'arm runners", "cx_exec"); self.assertIn("~/work/ledger", pv); self.assertIn("codex", pv)

    def test_what_codex_injects_and_its_tool_calls_reasoning_events_are_not_sentences(self):
        t = self.ui(); t.lit("'codex-noise"); self.none(t); self.assertRegex(t.text(), r"━ 0/9 ")

    def test_an_agy_conversation_is_found_by_either_of_your_messages_and_the_preview_says_agy_your_messages_only(self):
        t = self.ui(); pv = self.find(t, "'signing keys", "ag")
        self.assertIn("agy (your messages only)", pv); self.assertIn(AG, pv); self.assertIn("~/work/ledger", pv)
        t.keys("Escape"); time.sleep(0.3); self.find(t, "'key docs", "ag")

    def test_the_agy_preview_has_only_your_messages_in_order_and_no_slash_commands(self):
        pv = self.find(self.ui(), "'signing keys", "ag"); said = [l.strip(" ┃") for l in pv.splitlines() if l.strip(" ┃")[:1] in ("›", "‹", "<", ">")]
        self.assertEqual(said, ["› rotate the signing keys before friday", "› also update the key docs"], pv); self.assertNotIn("/compact", pv)

    def test_agy_lines_without_a_conversation_and_slash_commands_are_not_found(self):
        t = self.ui()
        for q in ("'orphan input", "'/compact", "'/model"):
            t.lit(q); time.sleep(0.8); self.none(t); t.keys("Escape"); self.settle(t, NAMES)

    def test_zh_labels_agy_as_your_messages_only(self):
        pv = self.find(self.ui(lang="zh"), "'signing keys", "ag"); self.assertIn("agy（仅用户消息）", pv)

    def test_codex_home_moves_the_codex_tree_and_home_codex_is_then_not_read(self):
        cx_home = self.env.tmp / "codexhome"; moved = "0aaa0100-aaaa-7bbb-8ccc-0000000000c9"
        self.env.codex_file(moved, codex_lines(moved, self.shop, [("u", "the moved codex home holds this")]), age=2, home=cx_home)
        rows, _ = self.env.dump(CODEX_HOME=str(cx_home)); ids = {x.id for x in rows if x.source == "codex"}; self.assertEqual(ids, {moved}, "only $CODEX_HOME/sessions")
        t = RTerm(self.env, args="-r", w=140, h=40, CODEX_HOME=str(cx_home)); self.addCleanup(t.close)
        self.assertTrue(wait(lambda: "the moved codex" in halves(t)[0], 10), t.text()); self.assertNotIn(NAMES["cx"], halves(t)[0])


class Panel(Base):
    def panel(self, t, downs):
        t.keys("C-f"); time.sleep(0.5)
        for _ in range(downs): t.keys("Down"); time.sleep(0.15)
        t.keys("Space"); time.sleep(0.4); t.keys("Escape"); time.sleep(0.4)

    def test_the_panel_lists_agy_claude_codex_pi_all_ticked_with_agy_marked_your_messages_only(self):
        t = self.ui(); t.keys("C-f"); time.sleep(0.6); txt = t.text()
        rows = re.findall(r"\[(x| )\] (agy \(your messages only\)|claude|codex|pi)(?= )", txt); self.assertEqual(rows, [("x", "agy (your messages only)"), ("x", "claude"), ("x", "codex"), ("x", "pi")], txt)

    def test_unticking_codex_hides_only_the_codex_sessions_and_ticking_it_brings_them_back(self):
        t = self.ui(); self.panel(t, 2); self.settle(t, set(NAMES) - CODEX); self.assertIn("[ ] codex", (t.keys("C-f"), time.sleep(0.5), t.text())[2])
        t.keys("a"); time.sleep(0.4); t.keys("Escape"); self.settle(t, NAMES)  # the panel's cursor starts on the first row again: `a` ticks all

    def test_unticking_agy_hides_only_the_agy_sessions(self):
        t = self.ui(); self.panel(t, 0); self.settle(t, set(NAMES) - AGY)

    def test_codex_and_agy_both_unticked_leave_claude_and_pi_and_a_search_stays_inside_them(self):
        t = self.ui(); self.panel(t, 0); self.panel(t, 2); self.settle(t, OLD); t.lit("'nightly"); time.sleep(0.8); self.none(t)


class Resume(Base):
    def enter(self, q, want):
        t = self.ui(); self.find(t, q, want); t.record(); t.keys("Enter"); time.sleep(0.6); t.keys("Enter"); return t  # T80: the first enter locks the query, the second resumes

    def test_enter_on_a_codex_session_execs_codex_resume_id_in_its_directory(self):
        t = self.enter("'blank pages", "cx"); self.assertTrue(wait(lambda: self.env.ran("codex"), 6), t.text()); r = self.env.ran("codex")
        self.assertEqual((len(r), r[0]["argv"], self.real(r[0]["cwd"])), (1, ["resume", CX], self.real(self.shop))); self.assertEqual(t.exit_status(5), 0)
        raw = t.recorded(); i, j = raw.find(b"\x1b[?1049l"), raw.find(b"FAKE-CODEX resume " + CX.encode()); self.assertTrue(0 <= i < j, "the alternate screen is left before codex prints")

    def test_enter_on_a_codex_exec_session_runs_in_the_turn_context_directory(self):
        t = self.enter("'arm runners", "cx_exec"); self.assertTrue(wait(lambda: self.env.ran("codex"), 6), t.text()); r = self.env.ran("codex")[0]
        self.assertEqual((r["argv"], self.real(r["cwd"])), (["resume", CX_EXEC], self.real(self.ledger)))

    def test_enter_on_an_agy_conversation_execs_agy_conversation_id_in_its_workspace(self):
        t = self.enter("'signing keys", "ag"); self.assertTrue(wait(lambda: self.env.ran("agy"), 6), t.text()); r = self.env.ran("agy")
        self.assertEqual((len(r), r[0]["argv"], self.real(r[0]["cwd"])), (1, ["--conversation", AG], self.real(self.ledger))); self.assertEqual(t.exit_status(5), 0)
        self.assertEqual((self.env.ran("codex"), self.env.ran("claude")), ([], []))

    def test_enter_on_the_other_agy_conversation_uses_its_own_id_and_workspace(self):
        t = self.enter("'nightly reports", "ag2"); self.assertTrue(wait(lambda: self.env.ran("agy"), 6), t.text()); r = self.env.ran("agy")[0]
        self.assertEqual((r["argv"], self.real(r["cwd"])), (["--conversation", AG2], self.real(self.reports)))

    def test_the_resume_does_not_touch_the_rollout_or_the_history(self):
        files = [*self.env.home.joinpath(".codex").rglob("rollout-*.jsonl"), self.env.home / ".gemini" / "antigravity-cli" / "history.jsonl"]
        before = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in files}; self.enter("'signing keys", "ag"); wait(lambda: self.env.ran("agy"), 6)
        self.assertEqual({p: (p.stat().st_size, p.stat().st_mtime_ns) for p in files}, before)


KEY = "AIzaSy" + "Q7rT2mW9xK4bN1cV8hJ3fL6dP0sZ5gY2e"  # Google API key shape (AIza + 35): a made-up one
SUB, PARENT = "019e0100-aaaa-7bbb-8ccc-0000000000d2", "019e0100-aaaa-7bbb-8ccc-0000000000d1"


class Fixes(unittest.TestCase):
    """the review fixes on top of a0f73a9 (orchestrator 2026-12-03): a codex sub-agent resumes with its own id; secret-shaped strings are [redacted] before they reach the cache;
    codex `<turn_aborted>` is no sentence; an unreadable codex directory does not stop the index"""

    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); self.c, self.shop, self.ledger, self.reports = fixture(self.env)

    def ui(self):
        """the screen is up with all 10 sessions (the 9 of the fixture + the test's own) before anything is typed"""
        t = RTerm(self.env, args="-r", w=140, h=40); self.addCleanup(t.close); self.assertTrue(wait(lambda: "━ 10/10 " in t.text(), 10), t.text()); time.sleep(0.3); return t

    def test_a_codex_sub_agent_session_resumes_with_its_own_id_not_the_parents(self):
        self.env.codex_file(SUB, codex_lines(SUB, self.shop, [("u", "subagent checks the refund ledger")], parent=PARENT, source="exec"), age=1)
        rows, _ = self.env.dump("'refund ledger"); self.assertEqual([(x.source, x.id) for x in rows], [("codex", SUB)], rows)
        t = self.ui(); t.lit("'refund ledger")
        self.assertTrue(wait(lambda: re.search(r"━ 1/\d+ ", t.text()) and SUB in halves(t)[1], 10), t.text()); time.sleep(0.3); t.keys("Enter"); time.sleep(0.6); t.keys("Enter")
        self.assertTrue(wait(lambda: self.env.ran("codex"), 6), t.text()); self.assertEqual(self.env.ran("codex")[0]["argv"], ["resume", SUB])

    def test_a_key_in_an_agy_input_is_redacted_in_the_preview_the_dump_and_the_cache(self):
        AK = "15543a49-aaaa-4bbb-8ccc-0000000000a3"
        hist = self.env.home / ".gemini" / "antigravity-cli" / "history.jsonl"; self.env.append(hist, [agy_line(AK, self.ledger, f"call the maps api with {KEY} please", 1)])
        rows, _ = self.env.dump("'maps api"); self.assertEqual([x.id for x in rows], [AK]); self.assertNotIn(KEY, "\n".join(map(str, rows))); self.assertIn("[redacted]", rows[0].snippet + rows[0].name)
        t = self.ui(); t.lit("'maps api")
        self.assertTrue(wait(lambda: AK in halves(t)[1], 10), t.text()); time.sleep(0.3); pv = halves(t)[1]; self.assertIn("[redacted]", pv); self.assertNotIn(KEY[:12], t.text())
        self.assertEqual([p.name for p in self.env.recall_dir.rglob("*") if p.is_file() and KEY in p.read_text(errors="replace")], [], "the key never reaches the cache")

    def test_a_key_in_a_codex_sentence_is_redacted_too(self):
        self.env.codex_file(SUB, codex_lines(SUB, self.shop, [("u", f"geocoder fails with {KEY} set")]), age=1)
        rows, _ = self.env.dump("'geocoder fails"); self.assertEqual([x.id for x in rows], [SUB]); self.assertNotIn(KEY, "\n".join(map(str, rows)))
        self.assertEqual([p.name for p in self.env.recall_dir.rglob("*") if p.is_file() and KEY in p.read_text(errors="replace")], [])

    def test_codex_turn_aborted_is_no_sentence(self):
        self.env.codex_file(SUB, codex_lines(SUB, self.shop, [("u", "start the slow migration"), ("raw", "<turn_aborted>\nturnaborted-token: the user interrupted\n</turn_aborted>")]), age=1)
        rows, _ = self.env.dump("'turnaborted-token"); self.assertEqual(rows, []); rows, _ = self.env.dump("'slow migration"); self.assertEqual([x.id for x in rows], [SUB])

    def test_an_unreadable_codex_directory_does_not_stop_the_index(self):
        bad = self.env.home / ".codex" / "sessions" / "2026" / "11"; bad.mkdir(parents=True); bad.chmod(0); self.addCleanup(bad.chmod, 0o755)
        rows, r = self.env.dump(); got = {x.id for x in rows}; self.assertLessEqual({CX, CX_EXEC, AG, AG2}, got, (rows, r.stderr)); self.assertEqual(len(rows), 9, r.stderr)


if __name__ == "__main__":
    unittest.main()
