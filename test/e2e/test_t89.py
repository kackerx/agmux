"""T89 the three recall frames are thick or rounded as the config says (T91, tester side; written from the spec before the code: specs/m6-recall/design.md §2「边框」, specs/m3-config/tasks.md 第十七批 T89):
`[layout] recall_border = "thick"` (default, ┏━┓ ┃ ┗━┛) or `"rounded"` (╭─╮ │ ╰─╯); the input box, the list box and the preview box change together; the filter panel was always rounded and stays so; a bad value is
one line on stderr naming the setting, exit 1 (the way `layout.flow` is). Colours, titles, geometry, the narrow and the short screens are the same in both styles: what changes is the glyphs only.
(`[colors] recall_border` is a colour (T88) and `[layout] recall_border` a style: the same name in two sections, each section checks its own value.)
Hosts: `agmux -r` and the board's `?`. Skipped until T89 is in the binary (lib_recall.t89_ready())."""
import pathlib, subprocess, tempfile, time, unittest
from lib import wait, plain_config
from lib_recall import *
from test_t82 import boxes, near, STYLES
from test_t88 import GREY, FOCUS, VIOLET, frames

needs = unittest.skipUnless(t89_ready(), "T89 is not in this binary yet: written from the spec")
PLAIN = dict(TMUX="/tmp/fake-tmux,1,0", TMUX_PANE="%1")
OTHER = {"thick": "╭╮╰╯│─", "rounded": "┏┓┗┛┃━"}  # what must NOT be on the screen in the style
SHAPE = lambda bs: [(b["c"], b["r"], b["c2"], b["r2"]) for b in sorted(bs, key=lambda b: (b["c"], b["r"]))]


class Style:
    """host: start(w=140, h=40) -> a terminal on the recall screen in the typing state (standard corpus); self.write(config text)"""

    def conf(self, style): self.write(f'[layout]\nrecall_border = "{style}"\n')

    def three(self, t, style):
        bs = boxes(t, style); self.assertEqual(len(bs), 3, f"three {style} boxes:\n{t.text()}"); inp, lst, prv = sorted(bs, key=lambda b: (b["c"], b["r"])); return inp, lst, prv

    def only(self, t, style, msg=""):
        """none of the other style's glyphs is on the screen (the footer and the sentences use none of them)"""
        stray = sorted(set(t.text()) & set(OTHER[style])); self.assertEqual(stray, [], f"{msg}: glyphs of the other style on a {style} screen:\n{t.text()}")

    def test_the_default_is_thick(self):
        t = self.start(); inp, lst, prv = self.three(t, "thick"); self.assertTrue(all(b["whole"] for b in (inp, lst, prv))); self.only(t, "thick", "no config")

    def test_thick_written_out_is_the_same_as_none(self):
        self.conf("thick"); t = self.start(); inp, lst, prv = self.three(t, "thick"); self.assertTrue(all(b["whole"] for b in (inp, lst, prv))); self.only(t, "thick", "explicit thick")

    def test_rounded_all_three_boxes_are_rounded_with_whole_frames_and_no_thick_glyph_is_left(self):
        self.conf("rounded"); t = self.start(); inp, lst, prv = self.three(t, "rounded")
        for name, b in (("input", inp), ("list", lst), ("preview", prv)): self.assertTrue(b["whole"], f"{name}: every side │ and the bottom corner ╯ in the corner's colour: {b}")
        self.only(t, "rounded", "rounded")

    def test_the_colours_and_titles_do_not_depend_on_the_style(self):
        for style in ("thick", "rounded"):
            self.write(f'[layout]\nrecall_border = "{style}"\n'); t = self.start(); inp, lst, prv = self.three(t, style)
            self.assertTrue(near(inp["fg"], FOCUS) and near(lst["fg"], GREY) and near(prv["fg"], VIOLET), f"{style}: {[b['fg'] for b in (inp, lst, prv)]}")
            self.assertEqual((inp["title"], lst["title"]), ("", "5/5"), style); self.assertIn("cart-fix", prv["title"], style)
            t.lit("'coupon"); time.sleep(0.5); t.keys("Enter"); time.sleep(0.6); inp, lst, prv = self.three(t, style); self.assertTrue(near(inp["fg"], GREY) and near(lst["fg"], FOCUS) and near(prv["fg"], VIOLET), f"{style} selecting: {[b['fg'] for b in (inp, lst, prv)]}")
            self.assertEqual(lst["title"], "1/5", style); t.close()

    def test_configured_colours_show_on_rounded_frames_too(self):
        self.write('[layout]\nrecall_border = "rounded"\n[colors]\nrecall_focus = "#112233"\nrecall_border = "#445566"\nrecall_preview = "#778899"\n'); t = self.start(); inp, lst, prv = self.three(t, "rounded")
        self.assertTrue(near(inp["fg"], (0x11, 0x22, 0x33)) and near(lst["fg"], (0x44, 0x55, 0x66)) and near(prv["fg"], (0x77, 0x88, 0x99)), [b["fg"] for b in (inp, lst, prv)])

    def test_the_geometry_is_the_same_in_both_styles_wide_narrow_and_short(self):
        for w, h in ((140, 40), (99, 40), (100, 24), (140, 12)):
            shapes = {}
            for style in ("thick", "rounded"):
                self.conf(style); t = self.start(w, h); shapes[style] = SHAPE(boxes(t, style)); self.assertEqual(len(shapes[style]), 2 if w < 100 else 3, f"{w}x{h} {style}:\n{t.text()}"); self.assertLessEqual(max(s[3] for s in shapes[style]), h - 2); t.close()
            self.assertEqual(shapes["thick"], shapes["rounded"], f"{w}x{h}: the same rectangles")

    def test_the_panel_is_rounded_in_both_styles_and_the_thick_boxes_stay_thick(self):
        t = self.start(); self.assertNotIn("╭", t.text()); t.keys("C-f"); time.sleep(0.8); self.assertIn("╭", t.text(), "the filter panel's own (rounded) border"); self.assertIn("╯", t.text()); self.assertGreaterEqual(len(boxes(t, "thick")), 1, "the frames behind it are thick")
        t.esc(); time.sleep(0.5); self.assertNotIn("╭", t.text(), "gone with the panel"); t.close()
        self.conf("rounded"); t = self.start(); t.keys("C-f"); time.sleep(0.8); self.assertIn("╭", t.text()); self.assertEqual(sorted(set(t.text()) & set(OTHER["rounded"])), [], "rounded frames + the panel: still no thick glyph")

    def test_the_style_holds_when_the_selection_moves_the_query_changes_and_the_screen_is_resized(self):
        self.conf("rounded"); t = self.start(); t.keys("Down"); time.sleep(0.4); t.lit("'audit"); time.sleep(0.6); self.three(t, "rounded"); self.only(t, "rounded", "after typing")
        t.keys("Enter"); time.sleep(0.5); self.only(t, "rounded", "selecting"); t.resize(110, 30); time.sleep(0.8); self.three(t, "rounded"); self.only(t, "rounded", "after a resize")
        t.lit("zz"); time.sleep(0.3); t.keys("/"); time.sleep(0.3); t.lit("zzqqxx-nothing"); time.sleep(0.8); self.only(t, "rounded", "no match"); self.assertGreaterEqual(len(boxes(t, "rounded")), 2)


@needs
class RecallScreen(Style, unittest.TestCase):
    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); self.c = corpus(self.env)

    def write(self, text): self.env.cfg.joinpath("agmux", "config.toml").write_text(text)

    def start(self, w=140, h=40):
        t = RTerm(self.env, args="-r", w=w, h=h); self.addCleanup(t.close); self.assertTrue(wait(lambda: t.visible({"a": "cart-fix"}), 10), t.text()); time.sleep(0.5); return t


@needs
class BoardRecall(Style, unittest.TestCase):
    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); self.c = corpus(self.env); self.env.reg("live1", name="live-one", nameSource="user", tmux="sess:@1.%51", cwd=str(self.env.home / "work" / "live"))

    def write(self, text): self.env.cfg.joinpath("agmux", "config.toml").write_text(text)

    def start(self, w=140, h=40):
        t = RTerm(self.env, args="board", w=w, h=h, tmux=True, **PLAIN); self.addCleanup(t.close); self.assertTrue(wait(lambda: "live-one" in t.text(), 10), t.text()); time.sleep(0.5); t.keys("?")
        self.assertTrue(wait(lambda: t.visible({"a": "cart-fix"}), 10), t.text()); time.sleep(0.5); return t


@needs
class Config(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); self.addCleanup(self.d.cleanup); self.file = pathlib.Path(self.d.name) / "agmux" / "config.toml"; self.file.parent.mkdir()

    def cli(self, text, *args):
        self.file.write_text(text)
        return subprocess.run([BIN, *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10, env={"PATH": "/usr/bin:/bin", "HOME": self.d.name, "XDG_CONFIG_HOME": self.d.name, "TERM": "xterm-256color", "LANG": "en_US.UTF-8"})

    def test_the_template_has_the_style_in_layout_with_its_default_note(self):
        r = self.cli("", "config"); self.assertEqual(r.returncode, 0, r.stderr); layout = r.stdout.split("\n[layout]\n")[1].split("\n[ui]\n")[0]; self.assertRegex(layout, r'(?m)^recall_border = "thick" +# default: "thick"')
        self.assertIn("rounded", [l for l in layout.splitlines() if l.startswith("recall_border")][0], "the note says what the other choice is"); self.assertRegex(r.stdout.split("\n[colors]\n")[1].split("\n[layout]\n")[0], r'(?m)^recall_border = "#6272a4"', "the colour keeps its own [colors] line")

    def test_rounded_is_read_back_and_the_output_is_a_working_config(self):
        r = self.cli('[layout]\nrecall_border = "rounded"\n', "config"); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('recall_border = "rounded"', plain_config(r.stdout).split("\n[layout]\n")[1]); r2 = self.cli(r.stdout, "config"); self.assertEqual(r2.stdout, r.stdout, "idempotent")
        self.assertIn('recall_border = "#6272a4"', plain_config(r.stdout).split("\n[layout]\n")[0], "the colour of the same name is untouched")

    def test_a_bad_style_is_one_line_naming_the_setting_exit_1_on_config_and_board(self):
        for bad in ("double", "round", "Square", ""):
            for args in (("config",), ("board",)):
                with self.subTest(value=bad, args=args):
                    r = self.cli(f'[layout]\nrecall_border = "{bad}"\n', *args); self.assertEqual(r.returncode, 1, (r.stdout[:80], r.stderr)); lines = r.stderr.rstrip("\n").split("\n")
                    self.assertEqual(len(lines), 1, r.stderr); self.assertTrue(lines[0].startswith("agmux: "), lines[0]); self.assertIn("recall_border", lines[0]); self.assertIn(str(self.file), lines[0]); self.assertEqual(r.stdout, "")

    def test_each_section_checks_its_own_value(self):
        r = self.cli('[colors]\nrecall_border = "thick"\n', "config"); self.assertEqual(r.returncode, 1); self.assertIn("colors.recall_border", r.stderr); self.assertEqual(len(r.stderr.strip().splitlines()), 1)
        r = self.cli('[layout]\nrecall_border = "#6272a4"\n', "config"); self.assertEqual(r.returncode, 1); self.assertIn("layout.recall_border", r.stderr); self.assertEqual(len(r.stderr.strip().splitlines()), 1)
        r = self.cli('[layout]\nrecall_border = "rounded"\n[colors]\nrecall_border = "#112233"\n', "config"); self.assertEqual(r.returncode, 0, r.stderr); p = plain_config(r.stdout)
        self.assertIn('recall_border = "#112233"', p.split("\n[layout]\n")[0]); self.assertIn('recall_border = "rounded"', p.split("\n[layout]\n")[1], "both set: both kept")

    def test_a_bad_style_in_agmux_r_never_takes_the_screen_over(self):
        env = RecallEnv(); self.addCleanup(env.cleanup); corpus(env); env.cfg.joinpath("agmux", "config.toml").write_text('[layout]\nrecall_border = "double"\n')
        t = RTerm(env, args="-r", w=140, h=40); self.addCleanup(t.close); self.assertEqual(t.exit_status(8), 1, "GUESS: `agmux -r` reads the config before it draws, like the board (test_t17)")
        self.assertIn("recall_border", tm("capture-pane", "-p", "-S", "-", "-t", t.name).stdout)


if __name__ == "__main__":
    unittest.main()
