"""T88 the frame that has the focus is the lit one (T91, tester side; written from the spec before the code: specs/m6-recall/design.md §2「边框」, specs/m3-config/tasks.md 第十七批 T88):
before it the input box and the list were both lit, so nobody saw which one the keys went to. Now: a box without the focus is grey (`[colors] recall_border`, #6272a4); the input box in the TYPING state and the list
box in the SELECTING state are `recall_focus` (#ff8ebe); the preview box is `recall_preview` (#bd93f9) in both of them (T92 added a third state, the preview having the focus: test_t92). With the filter panel open the colours do not change. `recall_input` / `recall_list` are gone: the old keys
are rejected by the rule every unknown colour name goes through (`colors.<name>: unknown color ...`, one line, exit 1; the spec says "unknown setting": the test wants the key named and `unknown`).
Two states × three boxes on both hosts (`agmux -r` and the board's `?`), with the defaults and with every colour set in the config; the state follows enter / `/` / esc, not the mouse. The colours of the typing state with
the OLD names are test_t82's (it reads `lib_recall.t88_ready()` to pick the names). Skipped until T88 is in the binary (lib_recall.t88_ready())."""
import pathlib, subprocess, tempfile, time, unittest
from lib import wait, plain_config
from lib_recall import *
from test_t82 import boxes, near, STYLES
from test_t84 import list_row

needs = unittest.skipUnless(t88_ready(), "T88 is not in this binary yet: written from the spec")
PLAIN = dict(TMUX="/tmp/fake-tmux,1,0", TMUX_PANE="%1")
GREY, FOCUS, VIOLET = (98, 114, 164), (255, 142, 190), (189, 147, 249)  # recall_border, recall_focus, recall_preview defaults
Q = "'coupon"  # one hit in the standard corpus: cart-fix


def frames(t):
    """the three frames of a wide screen by role: {input, list, preview}: boxes by column, then row"""
    bs = sorted(boxes(t), key=lambda b: (b["c"], b["r"])); assert len(bs) == 3, f"three boxes:\n{t.text()}"; return dict(zip(("input", "list", "preview"), bs))


class Focus:
    """host: start(w=140) -> a terminal on the recall screen in the typing state (standard corpus, cart-fix first); self.write(config text)"""

    def want(self, t, input_, list_, preview=VIOLET, msg=""):
        got = {}

        def ok():
            try: fr = frames(t)
            except AssertionError: return False
            got.update({k: v["fg"] for k, v in fr.items()}); return all(v["whole"] for v in fr.values()) and near(fr["input"]["fg"], input_) and near(fr["list"]["fg"], list_) and near(fr["preview"]["fg"], preview)
        self.assertTrue(wait(ok, 4), f"{msg}: want input {input_}, list {list_}, preview {preview}; found {got}\n{t.text()}")

    def lock(self, t):
        t.lit(Q); time.sleep(0.5); t.keys("Enter"); time.sleep(0.6)

    def test_typing_state_the_input_box_is_lit_the_list_is_grey(self):
        t = self.start(); self.want(t, FOCUS, GREY, VIOLET, "typing, nothing typed"); t.lit(Q); time.sleep(0.5); self.want(t, FOCUS, GREY, VIOLET, "typing, with a query")

    def test_selecting_state_the_list_is_lit_the_input_box_is_grey(self):
        t = self.start(); self.lock(t); self.want(t, GREY, FOCUS, VIOLET, "after enter")

    def test_the_colours_follow_the_state_through_slash_enter_and_esc(self):
        t = self.start(); self.lock(t); self.want(t, GREY, FOCUS, msg="selecting")
        t.keys("/"); time.sleep(0.5); self.want(t, FOCUS, GREY, msg="`/` goes back to the input box")
        t.keys("Enter"); time.sleep(0.6); self.want(t, GREY, FOCUS, msg="enter again")
        t.esc(); time.sleep(0.5); self.want(t, FOCUS, GREY, msg="esc clears the query and goes back to typing")

    def test_the_preview_box_keeps_its_colour_in_the_two_states_of_the_input_and_the_list(self):
        t = self.start(); seen = []
        for step in (lambda: None, lambda: self.lock(t), lambda: t.keys("/"), lambda: t.keys("Enter"), lambda: t.esc()):
            step(); time.sleep(0.6); seen.append(frames(t)["preview"]["fg"])
        self.assertTrue(all(near(c, VIOLET) for c in seen), seen)

    def test_one_box_is_lit_at_a_time(self):
        t = self.start()
        for state, step in (("typing", lambda: None), ("selecting", lambda: self.lock(t))):
            step(); time.sleep(0.6); fr = frames(t); lit = [k for k in ("input", "list") if near(fr[k]["fg"], FOCUS)]; self.assertEqual(len(lit), 1, f"{state}: exactly one of input / list is lit: {lit}")

    def test_a_click_on_a_list_row_moves_no_focus(self):
        t = self.start(); t.keys("Down"); time.sleep(0.4); x, y = list_row(t, "Audit log export"); t.click(x, y); time.sleep(0.6); self.want(t, FOCUS, GREY, msg="typing stays typing")
        self.lock(t); x, y = list_row(t, "cart-fix") or (None, None)
        if x is not None: t.click(x, y); time.sleep(0.6); self.want(t, GREY, FOCUS, msg="selecting stays selecting")

    def test_with_the_filter_panel_open_the_frames_keep_their_colours_in_both_states(self):
        t = self.start()
        for state, step in (("typing", lambda: None), ("selecting", lambda: self.lock(t))):
            step(); time.sleep(0.5); before = {k: (v["c"], v["r"], v["fg"]) for k, v in frames(t).items()}; t.keys("C-f"); time.sleep(0.8)
            after = {(b["c"], b["r"]): b["fg"] for b in boxes(t)}; kept = [k for k, (c, r, fg) in before.items() if (c, r) in after]
            self.assertTrue(kept, f"{state}: some frame is still drawn behind / beside the panel:\n{t.text()}")
            for k in kept: self.assertEqual(after[(before[k][0], before[k][1])], before[k][2], f"{state}: the {k} frame keeps its colour with the panel open")
            t.esc(); time.sleep(0.6); self.want(t, *((FOCUS, GREY) if state == "typing" else (GREY, FOCUS)), msg=f"{state}: the panel closed")
            if state == "selecting": break

    def test_every_colour_comes_from_the_config_and_which_one_follows_the_state(self):
        self.write('[colors]\nrecall_focus = "#112233"\nrecall_border = "#445566"\nrecall_preview = "#778899"\n'); A, B, C = (0x11, 0x22, 0x33), (0x44, 0x55, 0x66), (0x77, 0x88, 0x99)
        t = self.start(); self.want(t, A, B, C, "typing: input = recall_focus, list = recall_border"); self.lock(t); self.want(t, B, A, C, "selecting: swapped, the preview is the same")

    def test_an_ansi_index_is_a_colour_for_each_of_the_three(self):
        self.write('[colors]\nrecall_focus = "2"\nrecall_border = "5"\nrecall_preview = "6"\n'); t = self.start()
        fr = lambda: {k: v["fg"] for k, v in frames(t).items()}; self.assertTrue(wait(lambda: fr() == {"input": ("idx", 2), "list": ("idx", 5), "preview": ("idx", 6)}, 4), fr())
        self.lock(t); self.assertTrue(wait(lambda: fr() == {"input": ("idx", 5), "list": ("idx", 2), "preview": ("idx", 6)}, 4), fr())

    def test_one_colour_set_leaves_the_others_at_their_defaults(self):
        self.write('[colors]\nrecall_focus = "#00ff00"\n'); t = self.start(); self.want(t, (0, 255, 0), GREY, VIOLET, "typing"); self.lock(t); self.want(t, GREY, (0, 255, 0), VIOLET, "selecting")

    def test_under_100_columns_with_two_boxes_the_focus_still_moves(self):
        t = self.start(w=99); fr = lambda: sorted(boxes(t), key=lambda b: b["r"])
        self.assertTrue(wait(lambda: len(fr()) == 2 and near(fr()[0]["fg"], FOCUS) and near(fr()[1]["fg"], GREY), 4), t.text()); self.lock(t)
        self.assertTrue(wait(lambda: len(fr()) == 2 and near(fr()[0]["fg"], GREY) and near(fr()[1]["fg"], FOCUS), 4), t.text())


@needs
class RecallScreen(Focus, unittest.TestCase):
    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); self.c = corpus(self.env)

    def write(self, text): self.env.cfg.joinpath("agmux", "config.toml").write_text(text)

    def start(self, w=140, args="-r"):
        t = RTerm(self.env, args=args, w=w, h=40); self.addCleanup(t.close); self.assertTrue(wait(lambda: t.visible({"a": "cart-fix"}), 10), t.text()); time.sleep(0.5); return t

    def test_agmux_r_with_a_query_starts_in_the_selecting_state_so_the_list_is_lit(self):
        t = self.start(args="-r coupon"); self.want(t, GREY, FOCUS, VIOLET, "`agmux -r <query>`")
        t.keys("/"); time.sleep(0.5); self.want(t, FOCUS, GREY, VIOLET, "and `/` hands the focus to the input box")


@needs
class BoardRecall(Focus, unittest.TestCase):
    """the board's `?` in an ordinary pane: the same colours"""

    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); self.c = corpus(self.env); self.env.reg("live1", name="live-one", nameSource="user", tmux="sess:@1.%51", cwd=str(self.env.home / "work" / "live"))

    def write(self, text): self.env.cfg.joinpath("agmux", "config.toml").write_text(text)

    def start(self, w=140):
        t = RTerm(self.env, args="board", w=w, h=40, tmux=True, **PLAIN); self.addCleanup(t.close); self.assertTrue(wait(lambda: "live-one" in t.text(), 10), t.text()); time.sleep(0.5); t.keys("?")
        self.assertTrue(wait(lambda: t.visible({"a": "cart-fix"}), 10), t.text()); time.sleep(0.5); return t


@needs
class OldKeys(unittest.TestCase):
    """`recall_input` / `recall_list` were published a day before they went: no alias, the usual error"""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.addCleanup(self.d.cleanup); self.cfg = pathlib.Path(self.d.name) / "agmux"; self.cfg.mkdir()

    def run_cli(self, text, *args):
        (self.cfg / "config.toml").write_text(text)
        return subprocess.run([BIN, *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10, env={"PATH": "/usr/bin:/bin", "HOME": self.d.name, "XDG_CONFIG_HOME": self.d.name, "TERM": "xterm-256color"})

    def test_the_old_keys_are_unknown_one_line_exit_1_on_config_and_on_board(self):
        for key in ("recall_input", "recall_list"):
            for args in (("config",), ("board",)):
                with self.subTest(key=key, args=args):
                    r = self.run_cli(f'[colors]\n{key} = "#112233"\n', *args); self.assertEqual(r.returncode, 1, (r.stdout, r.stderr)); lines = r.stderr.rstrip("\n").split("\n")
                    self.assertEqual(len(lines), 1, r.stderr); self.assertIn(f"colors.{key}", lines[0]); self.assertIn("unknown", lines[0]); self.assertEqual(r.stdout, "")

    def test_the_old_keys_are_unknown_for_agmux_r_too_and_the_screen_is_not_taken_over(self):
        env = RecallEnv(); self.addCleanup(env.cleanup); corpus(env); env.cfg.joinpath("agmux", "config.toml").write_text('[colors]\nrecall_list = "#112233"\n')
        t = RTerm(env, args="-r", w=140, h=40); self.addCleanup(t.close); self.assertEqual(t.exit_status(8), 1, "GUESS: `agmux -r` reads the config before it draws, like the board (test_t17)")
        hist = tm("capture-pane", "-p", "-S", "-", "-t", t.name).stdout; self.assertIn("recall_list", hist)

    def test_the_template_has_the_new_names_and_no_trace_of_the_old_ones(self):
        r = self.run_cli("", "config"); self.assertEqual(r.returncode, 0, r.stderr); self.assertNotIn("recall_input", r.stdout); self.assertNotIn("recall_list", r.stdout)
        out = plain_config(r.stdout); colours = out.split("[colors]")[1].split("[layout]")[0]
        for k, v in (("recall_border", "#6272a4"), ("recall_focus", "#ff8ebe"), ("recall_preview", "#bd93f9")): self.assertIn(f'{k} = "{v}"', colours)

    def test_a_bad_value_for_each_of_the_two_new_colours_is_one_line_naming_the_key(self):
        for key in ("recall_focus", "recall_border"):
            with self.subTest(key=key):
                r = self.run_cli(f'[colors]\n{key} = "#12345"\n', "config"); self.assertEqual(r.returncode, 1, key); self.assertEqual(len(r.stderr.strip().splitlines()), 1, r.stderr); self.assertIn(f"colors.{key}", r.stderr)


if __name__ == "__main__":
    unittest.main()
