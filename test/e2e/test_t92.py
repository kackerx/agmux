"""T92 tab moves the focus input box -> list -> preview -> input box (T91, tester side; written from the spec before the code: specs/m6-recall/design.md §2「tab 切焦点」, specs/m3-config/tasks.md 第十七批 T92):
`focus_preview` (tab) turns the three frames into three states: the input box = typing, the list = selecting, the preview = PREVIEWING. The frame that has the focus is `recall_focus` (the preview too), the others as T88 says
(input box and list without it `recall_border`, the preview without it `recall_preview`). Previewing: `down` / `up` (j / k, arrows) scroll the preview ONE row, `preview_down` / `preview_up` (ctrl+n / ctrl+p, pgdown / pgup) three,
enter resumes the selected session, esc goes back to the list (the query stays), `search` (/) goes to the input box. Under 100 columns there is no preview: tab turns between the two others only. The footer of the previewing
state is one row. The colours are read from the screen as a three-letter signature: F = focus colour, G = grey (border), V = violet (preview), input / list / preview: typing FGV, selecting GFV, previewing GGF.
Hosts: `agmux -r` and the board's `?` (an ordinary pane). Skipped until the batch is in the binary (lib_recall.t88_ready(): T92 ships with T88; if T88 lands first these will be red, not skipped).
A resize to under 100 columns in the previewing state goes back to the list; with the filter panel open tab does nothing (both added to design §2 by 535c4ab)."""
import time, unittest
from lib import wait
from lib_recall import *
from test_t81 import first_line
from test_t82 import boxes, near
from test_t88 import GREY, FOCUS, VIOLET, frames

needs = unittest.skipUnless(t88_ready(), "T88 / T92 are not in this binary yet: written from the spec")
PLAIN = dict(TMUX="/tmp/fake-tmux,1,0", TMUX_PANE="%1")
Q = "'wrap test"
TYPING, SELECTING, PREVIEWING = "FGV", "GFV", "GGF"


def sig(t, n=3):
    """the colour signature of the frames on the screen, input / list / preview: 'FGV' and so on ('?' for a colour that is none of the three); None when there are not n frames"""
    bs = sorted(boxes(t), key=lambda b: (b["c"], b["r"]))
    if len(bs) != n or not all(b["whole"] for b in bs): return None
    return "".join("F" if near(b["fg"], FOCUS) else "G" if near(b["fg"], GREY) else "V" if near(b["fg"], VIOLET) else "?" for b in bs)


class Tab:
    """host: start(w=140, h=40, scroll=False, args=None) -> a terminal on the recall screen in the typing state, wrap-1 .. wrap-4 (+ scroll-session with `scroll`) listed; self.ids; self.write(config)"""

    def is_(self, t, want, msg="", n=3):
        got = []
        self.assertTrue(wait(lambda: got.append(sig(t, n)) or got[-1] == want, 4), f"{msg}: want {want}, the frames say {got[-1]}\n{t.text()}")

    def sel(self, t): return selected_id(t, self.ids)

    def test_tab_goes_input_list_preview_and_round(self):
        t = self.start(); self.is_(t, TYPING, "start")
        for want, name in ((SELECTING, "list"), (PREVIEWING, "preview"), (TYPING, "input box again"), (SELECTING, "list again")): t.keys("Tab"); time.sleep(0.4); self.is_(t, want, f"tab -> {name}")

    def test_the_rotation_does_not_depend_on_a_query_and_keeps_it(self):
        t = self.start(); t.lit(Q); time.sleep(0.6)
        for want in (SELECTING, PREVIEWING, TYPING):
            t.keys("Tab"); time.sleep(0.5); self.is_(t, want); line = t.text().split("\n")[sorted(boxes(t), key=lambda b: (b["c"], b["r"]))[0]["r"] + 1]; self.assertIn(Q, line, f"the query is still in the box ({want})"); self.assertEqual(line.split(Q, 1)[1].strip(" ┃"), "", "and nothing went in after it (no tab character)"); self.assertEqual(len(t.visible({str(i): f"wrap-{i + 1}" for i in range(4)})), 4, "all four are still hits")
        self.assertEqual(self.sel(t), self.ids[0], "the selection is where it was after the round")

    def test_a_round_from_the_selecting_state(self):
        t = self.start(); t.lit(Q); time.sleep(0.5); t.keys("Enter"); time.sleep(0.5); self.is_(t, SELECTING, "locked")
        for want in (PREVIEWING, TYPING, SELECTING): t.keys("Tab"); time.sleep(0.4); self.is_(t, want)

    def test_the_preview_never_wears_a_second_colour_it_is_focus_or_violet(self):
        t = self.start(); seen = set()
        for _ in range(6): t.keys("Tab"); time.sleep(0.4); seen.add(sig(t)[2])
        self.assertEqual(seen, {"F", "V"}, seen)

    # ---- previewing
    def test_j_and_k_scroll_one_row_ctrl_n_and_ctrl_p_three_pgdown_and_pgup_three(self):
        t = self.start(scroll=True); t.lit("'scrollme"); self.assertTrue(wait(lambda: first_line(t) == 1, 6), t.text()); time.sleep(0.4); t.keys("Tab", "Tab"); time.sleep(0.5); self.is_(t, PREVIEWING)
        steps = [("j", 2), ("j", 3), ("k", 2), ("Down", 3), ("Up", 2), ("C-n", 5), ("C-p", 2), ("PageDown", 5), ("PageUp", 2), ("k", 1), ("k", 1)]
        for key, want in steps: t.keys(key); self.assertTrue(wait(lambda: first_line(t) == want, 4), f"{key}: the preview is at row {want}, not {first_line(t)}\n{t.text()}")
        self.is_(t, PREVIEWING, "scrolling does not change the focus")

    def test_scrolling_the_preview_does_not_move_the_selection_and_esc_gives_the_keys_back_to_the_list(self):
        t = self.start(); t.lit(Q); time.sleep(0.6); self.assertEqual(self.sel(t), self.ids[0]); t.keys("Tab", "Tab"); time.sleep(0.5); self.is_(t, PREVIEWING)
        for k in ("j", "j", "k", "Down", "Up", "C-n"): t.keys(k); time.sleep(0.2)
        time.sleep(0.4); self.assertEqual(self.sel(t), self.ids[0], "j / k in the previewing state scroll, they do not choose a session"); t.esc(); time.sleep(0.5); self.is_(t, SELECTING, "esc: back to the list")
        t.keys("j"); self.assertTrue(wait(lambda: self.sel(t) == self.ids[1], 4), "and now j chooses"); self.assertTrue(t.alive())

    def test_enter_in_the_previewing_state_resumes_the_selected_session(self):
        t = self.start(); t.lit(Q); time.sleep(0.6); t.keys("Down"); time.sleep(0.4); self.assertEqual(self.sel(t), self.ids[1]); t.keys("Tab", "Tab"); time.sleep(0.5); self.is_(t, PREVIEWING); self.assertEqual(self.env.ran("claude"), [], "tab resumed nothing")
        t.keys("Enter"); self.assertTrue(wait(lambda: self.env.ran("claude"), 8), t.text()); r = self.env.ran("claude"); self.assertEqual((len(r), r[0]["argv"][-1]), (1, self.ids[1]), "wrap-2, the one that was selected")

    def test_esc_leaves_the_preview_for_the_list_then_clears_the_query_and_only_then_leaves(self):
        t = self.start(); t.lit(Q); time.sleep(0.6); t.keys("Tab", "Tab"); time.sleep(0.5); t.esc(); time.sleep(0.5); self.is_(t, SELECTING, "esc 1"); self.assertIsNotNone(row_of(t, Q), "the query is kept")
        t.esc(); time.sleep(0.5); self.is_(t, TYPING, "esc 2: the list's esc as ever (clears the query, back to typing)"); self.assertIsNone(row_of(t, Q)); self.assertTrue(t.alive())

    def test_slash_goes_from_the_preview_to_the_input_box_with_the_query_and_letters_are_text_again(self):
        t = self.start(); t.lit(Q); time.sleep(0.6); t.keys("Tab", "Tab"); time.sleep(0.5); t.keys("/"); time.sleep(0.5); self.is_(t, TYPING, "`/`"); self.assertIsNotNone(row_of(t, Q), "the query is as it was"); self.assertIsNone(row_of(t, Q + "/"), "the `/` is not text")
        t.lit("x"); self.assertTrue(wait(lambda: row_of(t, Q + "x"), 4), t.text())

    def test_the_other_letters_do_nothing_in_the_previewing_state(self):
        t = self.start(); t.lit(Q); time.sleep(0.6); t.keys("Tab", "Tab"); time.sleep(0.5); t.lit("xqz"); time.sleep(0.6); self.assertIsNotNone(row_of(t, Q)); self.assertIsNone(row_of(t, Q + "x")); self.is_(t, PREVIEWING); self.assertTrue(t.alive()); self.assertEqual(self.env.ran("claude"), [])

    def test_the_footer_of_the_previewing_state_is_one_row_the_frames_are_as_tall_as_always(self):
        for w in (140, 100):
            t = self.start(w=w); bs = boxes(t); h0 = max(b["r2"] for b in bs); self.assertLessEqual(h0, t.h - 2, "typing: the frames end above the footer row"); t.keys("Tab", "Tab"); time.sleep(0.6); self.is_(t, PREVIEWING)
            self.assertEqual(max(b["r2"] for b in boxes(t)), h0, f"{w} columns: the previewing footer takes one row, like the others"); rows = t.text().split("\n"); self.assertTrue(rows[t.h - 1].strip(), "the footer row has text"); t.close()

    def test_the_colours_come_from_the_config_in_each_state(self):
        self.write('[colors]\nrecall_focus = "#112233"\nrecall_border = "#445566"\nrecall_preview = "#778899"\n'); A, B, C = (0x11, 0x22, 0x33), (0x44, 0x55, 0x66), (0x77, 0x88, 0x99); t = self.start()
        for want in ((A, B, C), (B, A, C), (B, B, A), (A, B, C)):
            bs = sorted(boxes(t), key=lambda b: (b["c"], b["r"])); self.assertTrue(wait(lambda: len(boxes(t)) == 3 and all(near(b["fg"], c) for b, c in zip(sorted(boxes(t), key=lambda b: (b["c"], b["r"])), want)), 4), f"want {want}, got {[b['fg'] for b in bs]}"); t.keys("Tab"); time.sleep(0.5)

    def test_focus_preview_is_the_key_of_the_rotation_and_can_be_rebound(self):
        self.write('[keys]\nfocus_preview = ["ctrl+g"]\n'); t = self.start(); t.keys("Tab"); time.sleep(0.6); self.is_(t, TYPING, "tab is nothing now"); t.keys("C-g"); time.sleep(0.4); self.is_(t, SELECTING); t.keys("C-g"); time.sleep(0.4); self.is_(t, PREVIEWING)

    # ---- no preview
    def test_under_100_columns_tab_turns_between_the_input_box_and_the_list_only(self):
        t = self.start(w=99); self.is_(t, "FG", "typing", n=2)
        for want in ("GF", "FG", "GF", "FG"): t.keys("Tab"); time.sleep(0.4); self.is_(t, want, "no previewing state", n=2)
        t.lit(Q); time.sleep(0.5); t.keys("Tab"); time.sleep(0.5); self.is_(t, "GF", n=2); t.keys("j"); time.sleep(0.5); self.assertIsNotNone(row_of(t, Q)); self.assertTrue(t.alive())

    def test_shrinking_the_window_under_100_columns_in_the_previewing_state_goes_back_to_the_list(self):
        t = self.start(); t.lit(Q); time.sleep(0.5); t.keys("Tab", "Tab"); time.sleep(0.5); self.is_(t, PREVIEWING); t.resize(90, 40); time.sleep(0.8); self.is_(t, "GF", "no preview any more: the list has the focus (design: 回选择态)", n=2)
        t.keys("j"); time.sleep(0.4); t.resize(140, 40); time.sleep(0.8); self.is_(t, SELECTING, "wide again: still the list"); self.assertTrue(wait(lambda: self.sel(t) == self.ids[1], 4), "its keys were the list's: j chose wrap-2 (it did not scroll a preview that was not there)")
        t.resize(90, 40); time.sleep(0.6); t.keys("Tab"); time.sleep(0.4); self.is_(t, "FG", "the next tab goes to the input box, not to a preview that is not there", n=2)

    def test_with_the_filter_panel_open_tab_does_nothing_in_either_state(self):
        t = self.start()
        for state, want in (("typing", TYPING), ("selecting", SELECTING)):
            if state == "selecting": t.lit(Q); time.sleep(0.5); t.keys("Enter"); time.sleep(0.5)
            self.is_(t, want, state); t.keys("C-f"); time.sleep(0.8); self.assertIn("╭", t.text(), "the panel is open"); t.keys("Tab", "Tab", "Tab"); time.sleep(0.6)
            self.assertIn("╭", t.text(), f"{state}: tab did not close the panel"); t.esc(); time.sleep(0.6); self.assertNotIn("╭", t.text()); self.is_(t, want, f"{state}: three tabs behind the panel moved no focus"); self.assertTrue(t.alive())

    def test_at_exactly_100_columns_the_preview_is_there_and_tab_reaches_it(self):
        t = self.start(w=100); self.is_(t, TYPING); t.keys("Tab", "Tab"); time.sleep(0.5); self.is_(t, PREVIEWING)


@needs
class RecallScreen(Tab, unittest.TestCase):
    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); w = wrap_corpus(self.env); self.ids, self.dirs = [x[0] for x in w], [x[1] for x in w]

    def write(self, text): self.env.cfg.joinpath("agmux", "config.toml").write_text(text)

    def start(self, w=140, h=40, scroll=False):
        if scroll: scroll_corpus(self.env)
        t = RTerm(self.env, args="-r", w=w, h=h); self.addCleanup(t.close); self.assertTrue(wait(lambda: t.visible({"a": "wrap-1", "b": "wrap-2"}), 10), t.text()); time.sleep(0.5); return t

    def test_agmux_r_with_a_query_starts_in_the_list_and_tab_goes_on_to_the_preview(self):
        t = RTerm(self.env, args="-r wrap", w=140, h=40); self.addCleanup(t.close); self.assertTrue(wait(lambda: t.visible({"a": "wrap-1"}), 10), t.text()); time.sleep(0.5); self.is_(t, SELECTING, "-r <query>")
        for want in (PREVIEWING, TYPING, SELECTING): t.keys("Tab"); time.sleep(0.4); self.is_(t, want)


@needs
class BoardRecall(Tab, unittest.TestCase):
    """the board's `?` in an ordinary pane: the board's own tab (focus_preview: pass keys to the previewed pane) is not what the recall screen does with it"""

    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); w = wrap_corpus(self.env); self.ids, self.dirs = [x[0] for x in w], [x[1] for x in w]; self.env.reg("live1", name="live-one", nameSource="user", tmux="sess:@1.%51", cwd=str(self.env.home / "work" / "live"))

    def write(self, text): self.env.cfg.joinpath("agmux", "config.toml").write_text(text)

    def start(self, w=140, h=40, scroll=False):
        if scroll: scroll_corpus(self.env)
        t = RTerm(self.env, args="board", w=w, h=h, tmux=True, **PLAIN); self.addCleanup(t.close); self.assertTrue(wait(lambda: "live-one" in t.text(), 10), t.text()); time.sleep(0.5); t.keys("?")
        self.assertTrue(wait(lambda: t.visible({"a": "wrap-1", "b": "wrap-2"}), 10), t.text()); time.sleep(0.5); return t

    def test_the_boards_cards_are_not_touched_by_a_tab_on_the_recall_screen(self):
        t = self.start(); t.keys("Tab", "Tab", "Tab"); time.sleep(0.5); self.assertTrue(t.alive()); self.assertNotIn("live-one", t.text(), "still the recall screen"); self.assertEqual([c for c in self.env.tmux_calls() if c and c[0] == "send-keys"], [], "no keys sent to a pane (the board's tab would pass them to a previewed pane)")


if __name__ == "__main__":
    unittest.main()
