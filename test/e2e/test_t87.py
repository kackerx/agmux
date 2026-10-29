"""T87 a wheel sequence that arrives in two pieces must not end up in the input box (T91, tester side; written from the spec before the code: specs/m3-config/tasks.md 第十七批 T87).
The bug (kitty + tmux): the mouse wheel over the preview put `<64;174;28M<64;174;28M` into the input box: bubbletea v1 sometimes reads one SGR mouse sequence `ESC [ < 64 ; x ; y M` in two pieces,
`ESC [` becomes alt+[ (the box ignores it) and `<64;x;yM` is taken for typed characters. The fix: the shared input box drops a rune string that is the tail of a mouse report.
Black box: the sequence is written to the pane's pty (a real pty; lib.Term.lit = one `tmux send-keys -l` = one write) in TWO writes, `ESC [`, a pause of 30 ms (more than the program's read loop needs to
return what it has), then `<64;x;yM`; a number of them, over the list, the preview, the input box and the footer, up and down; the text of the input box and the real cursor stay where they were and the
screen shows no `<64;x;yM`. Typing goes on afterwards. The same on the four hosts of the shared input box: `agmux -r` typing, `agmux -r <query>` (selecting: letters are no text), the board's `?`, the board's `/`.
Skipped until the batch is in the binary (lib_recall.t87_ready(); AGMUX_T91_FORCE=1 runs it anyway: that is how the red state of the old binary was checked)."""
import re, time, unittest
from lib import wait, Term, find_cards, build_fixture, disp_width
from lib_recall import *

needs = unittest.skipUnless(t87_ready(), "T87 is not in this binary yet: written from the spec")
PLAIN = dict(TMUX="/tmp/fake-tmux,1,0", TMUX_PANE="%1")
TAIL = re.compile(r"<\d+;\d+;\d+[Mm]")  # what the bug typed
TEXT = "qxq"


def split_wheel(t, x, y, up, gap=0.03):
    """one SGR wheel report at 0-based cell (x, y), written in two pieces: `ESC [`, a pause, the rest"""
    t.lit("\x1b["); time.sleep(gap); t.lit(f"<{64 if up else 65};{x + 1};{y + 1}M")


class Split:
    """host: start() -> (terminal with TEXT in the input box [typing hosts], places) where places = [(name, x, y)] on the screen: list, preview, input, footer"""

    def places(self, t):
        return [("list", 20, 8), ("preview", int(t.w * 0.75), 8), ("preview lower", int(t.w * 0.75), t.h - 8), ("input", 20, 2), ("footer", 20, t.h - 1)]

    def clean(self, t, msg):
        txt = t.text(); self.assertIsNone(TAIL.search(txt), f"{msg}: the tail of a mouse report is on the screen:\n{txt}")

    def test_split_wheel_sequences_leave_the_input_box_alone(self):
        t = self.start(); f0 = row_of(t, TEXT); self.assertIsNotNone(f0, t.text()); n = 0
        for rnd in range(3):
            for name, x, y in self.places(t):
                for up in (False, True): split_wheel(t, x, y, up); n += 1
        time.sleep(0.8); self.clean(t, f"after {n} split sequences"); f = row_of(t, TEXT); self.assertEqual(f, f0, "the input box holds the same text on the same row"); self.cursor_ok(t, f)
        self.assertIsNone(row_of(t, TEXT + "<"), "nothing is appended to it")

    def test_each_one_is_checked_alone_so_a_late_one_cannot_hide_behind_a_scroll(self):
        t = self.start()
        for name, x, y in self.places(t):
            split_wheel(t, x, y, False); time.sleep(0.4); self.clean(t, f"one split wheel over the {name}")

    def cursor_ok(self, t, f):
        x, y, vis = cursor(t)
        if vis: self.assertEqual((y, x), (f[0], f[1] + disp_width(TEXT)), "the real cursor stands right after the text")



class Typing(Split):
    def test_the_input_box_still_takes_text_afterwards_and_the_split_ones_are_not_in_the_middle_of_a_word(self):
        t = self.start()
        for name, x, y in self.places(t)[:3]: split_wheel(t, x, y, False)
        time.sleep(0.5); t.lit("z"); self.assertTrue(wait(lambda: row_of(t, TEXT + "z"), 4), t.text()); self.type_between(t)

    def test_unsplit_wheel_sequences_still_work_as_before(self):
        t = self.start()
        for name, x, y in self.places(t): t.wheel(x, y, up=False); t.wheel(x, y, up=True)
        time.sleep(0.6); self.clean(t, "whole sequences"); self.assertIsNotNone(row_of(t, TEXT)); self.cursor_ok(t, row_of(t, TEXT))


    def type_between(self, t):
        """a split sequence between two typed characters: both characters arrive, nothing else"""
        t.lit("1"); split_wheel(t, 20, 8, False); t.lit("2"); self.assertTrue(wait(lambda: row_of(t, TEXT + "z12"), 4), "the characters on both sides arrive, the report in between does not:\n" + t.text()); self.clean(t, "between characters")


@needs
class RecallTyping(Typing, unittest.TestCase):
    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); self.c = corpus(self.env)

    def start(self):
        t = RTerm(self.env, args="-r", w=140, h=40); self.addCleanup(t.close); self.assertTrue(wait(lambda: t.visible({"a": "cart-fix"}), 10), t.text()); time.sleep(0.5); t.lit(TEXT); time.sleep(0.5); return t


@needs
class BoardRecallTyping(Typing, unittest.TestCase):
    """the board's `?` in an ordinary pane"""

    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); self.c = corpus(self.env); self.env.reg("live1", name="live-one", nameSource="user", tmux="sess:@1.%51", cwd=str(self.env.home / "work" / "live"))

    def start(self):
        t = RTerm(self.env, args="board", w=140, h=40, tmux=True, **PLAIN); self.addCleanup(t.close); self.assertTrue(wait(lambda: "live-one" in t.text(), 10), t.text()); time.sleep(0.5); t.keys("?")
        self.assertTrue(wait(lambda: t.visible({"a": "cart-fix"}), 10), t.text()); time.sleep(0.5); t.lit(TEXT); time.sleep(0.5); return t


@needs
class BoardSearchTyping(Typing, unittest.TestCase):
    """the board's own `/`: the same box"""

    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); build_fixture(self.env)

    def places(self, t): return [("cards", 20, 8), ("cards right", int(t.w * 0.75), 8), ("cards low", 60, t.h - 8), ("footer", 20, t.h - 1), ("top bar", 20, 0)]

    def start(self):
        t = Term(self.env, w=200, h=40); self.addCleanup(t.close); self.assertTrue(wait(lambda: len([c for c in find_cards(t.snap()) if c.ok]) >= 1, 10), t.text()); time.sleep(0.5); t.keys("/"); time.sleep(0.4); t.lit(TEXT); time.sleep(0.5); return t


@needs
class RecallSelecting(Split, unittest.TestCase):
    """`agmux -r <query>` starts in the selecting state: letters are no text there, so the tail of a report must not be a command either (no search, no selection change beyond what a wheel does)"""

    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); w = wrap_corpus(self.env); self.ids = [x[0] for x in w]

    def start(self):
        t = RTerm(self.env, args="-r wrap", w=140, h=40); self.addCleanup(t.close); self.assertTrue(wait(lambda: t.visible({"a": "wrap-1", "b": "wrap-2"}), 10), t.text()); time.sleep(0.5); return t

    def test_split_wheel_sequences_leave_the_input_box_alone(self):
        t = self.start(); q0 = row_of(t, "wrap"); self.assertIsNotNone(q0)
        for rnd in range(3):
            for name, x, y in self.places(t):
                for up in (False, True): split_wheel(t, x, y, up)
        time.sleep(0.8); self.clean(t, "selecting"); self.assertTrue(t.alive(), "the screen is still there"); self.assertIsNotNone(row_of(t, "wrap"), "the query is still in the box")
        t.keys("Enter"); self.assertTrue(wait(lambda: self.env.ran("claude"), 6), "enter still resumes, and not by a letter that was swallowed into a command: " + t.text())

    def cursor_ok(self, t, f): pass

    def test_each_one_is_checked_alone_so_a_late_one_cannot_hide_behind_a_scroll(self):
        t = self.start()
        for name, x, y in self.places(t): split_wheel(t, x, y, False); time.sleep(0.4); self.clean(t, f"one split wheel over the {name}")
        self.assertTrue(t.alive())


if __name__ == "__main__":
    unittest.main()
