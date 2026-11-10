"""T94 / T96 the eleven rpg image sets in the built-in list: rpg-sister, then rpg-swordsman / paladin / ranger / cleric / arcanist / scholar / alchemist / merchant / rogue / bard, after itachi and before the pixel sprites.
T93 made them ten static one-frame sets; T95 replaced them with seven states x 2 frames each (and added rpg-sister); T97 with the uniform-framing 192x128 frames of ~/Pictures/pi-agent-portraits-rpg-uniform/agmux (same ids, order, counts). `agmux avatars` lists 31 sets then the 5 sprites, every rpg line is `idle 2 · think 2 · ... · success 2`; a session
bound to one of them shows the frames of its own state (cycling, the idle blink); a user set of the same id replaces it in place.
The order and the counts are written out here from the spec (tasks.md T93 / T95), not read from the product; the picker, the 435-frame upload and the hash are test_t49 / test_t52. Spec: specs/m3-config/tasks.md T93 / T94 / T95 / T96 / T97 / T98."""
import os, pathlib, re, subprocess, unittest
from lib import *
import test_t30 as t30
from test_t28 import IMG_DIMS
from test_t49 import SETS20, RPG11, SETS31
from test_t18 import IDS

UNIFORM = pathlib.Path(os.environ.get("AGMUX_RPG_SRC", pathlib.Path.home() / "Pictures" / "pi-agent-portraits-rpg-uniform" / "agmux"))  # T97: the source of the rpg sets, pre-cropped 192x128
RPG_LINE = "{}  builtin  idle 2 · think 2 · read 2 · write 2 · tool 2 · hi 2 · success 2"  # T95: every state has two frames


class Listing(unittest.TestCase):
    def setUp(self):
        self.env = Env(); self.addCleanup(self.env.cleanup); self.cfg = self.env.tmp / "cfg"; self.cfg.mkdir()

    def sets(self):
        r = subprocess.run([BIN, "avatars"], env={"PATH": "/usr/bin:/bin", "HOME": str(self.env.home), "XDG_CONFIG_HOME": str(self.cfg), "XDG_STATE_HOME": str(self.env.state), "LANG": "en_US.UTF-8"}, capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr); head, _, rest = r.stdout.partition("\n\n"); return head.split("\n"), rest

    def test_rpg_sister_then_the_ten_come_after_itachi_in_order_then_the_sprites(self):
        lines, rest = self.sets(); ids = [l.split("  ")[0] for l in lines]
        self.assertEqual(len(ids), 31); self.assertEqual(ids[:20], SETS20, "the first 20 are where they were"); self.assertEqual(ids[19], "itachi"); self.assertEqual(ids[20], "rpg-sister", "first of the rpg group"); self.assertEqual(ids[20:], RPG11)
        self.assertEqual(re.findall(r"^(bot-\d\d)  ", rest, re.M), IDS, "the five sprites still follow the sets")

    def test_each_rpg_set_is_a_builtin_with_two_frames_in_every_state(self):
        lines, _ = self.sets(); self.assertEqual(lines[20:], [RPG_LINE.format(i) for i in RPG11])

    def test_the_source_tree_has_the_seven_state_directories_with_two_frames_each(self):
        root = SRC / "internal" / "avatar" / "sets"
        for sid in RPG11:
            with self.subTest(set=sid):
                self.assertEqual(sorted(p.name for p in (root / sid).iterdir()), sorted(AVATAR_STATES))
                for st in AVATAR_STATES: self.assertEqual(len([p for p in (root / sid / st).iterdir() if p.suffix == ".png"]), 2, f"{sid}/{st}")

    def test_a_user_set_with_an_rpg_id_replaces_it_and_keeps_its_place(self):
        write_avatar_set(self.cfg, "rpg-sister", {"idle": 1, "hi": 3}); write_avatar_set(self.cfg, "rpg-paladin", {"idle": 2}); lines, _ = self.sets()
        self.assertEqual([l.split("  ")[0] for l in lines], SETS31, "same 31 ids, same positions")
        self.assertEqual(lines[20], "rpg-sister  user  idle 1 · think 0 · read 0 · write 0 · tool 0 · hi 3 · success 0"); self.assertEqual(lines[21], RPG_LINE.format("rpg-swordsman"))
        self.assertEqual(lines[22], "rpg-paladin  user  idle 2 · think 0 · read 0 · write 0 · tool 0 · hi 0 · success 0"); self.assertEqual(lines[23], RPG_LINE.format("rpg-ranger"))


class Frames(t30.Base):
    def test_the_17_sessions_cover_all_seven_states(self):  # the premise of the next test
        self.assertEqual(set(self.expect.values()), set(AVATAR_STATES))

    def test_every_session_bound_to_an_rpg_set_shows_the_frames_of_its_own_state(self):
        table, _ = frame_table(self.env, self.cfg)
        for sid in RPG11:
            with self.subTest(set=sid):
                frames = {st: [table[(sid, d, f)] for (s, d, f) in table if s == sid and d == st] for st in AVATAR_STATES}  # per state in file-name order (the table is in upload order)
                self.assertTrue(all(len(v) == 2 and v[0] != v[1] for v in frames.values()), f"{sid}: two different pictures in every state: {frames}")
                self.check_states(frames, default=sid)  # each card: only its state's frames, in order, one per tick (idle: the calm face, a blink now and then)

    def test_the_rpg_faces_differ_between_sets_in_every_state(self):
        table, _ = frame_table(self.env, self.cfg)
        for st in AVATAR_STATES:
            first = {sid: next(i for (s, d, f), i in table.items() if s == sid and d == st) for sid in RPG11}
            self.assertEqual(len(set(first.values())), 11, f"eleven different pictures in {st}")

    def test_the_rpg_frames_are_the_192x128_source_files_sent_as_they_are(self):  # T97 / T98: pre-cropped 3:2, embedsets neither crops nor scales them
        table, imgs = frame_table(self.env, self.cfg); n = 0
        for (sid, d, f), i in table.items():
            if sid not in RPG11: continue
            with self.subTest(frame=f"{sid}/{d}/{f}"):
                src = (SRC / "internal" / "avatar" / "sets" / sid / d / f).read_bytes(); n += 1
                self.assertEqual(IMG_DIMS(imgs[i]["data"]), (192, 128)); self.assertEqual(imgs[i]["data"], src, "stored already cropped: sent as it is")
        self.assertEqual(n, 11 * 7 * 2)

    @unittest.skipUnless(UNIFORM.is_dir(), f"no {UNIFORM}")
    def test_the_embedded_rpg_tree_is_the_uniform_source_tree_pixel_for_pixel(self):  # same file names, nothing left over from T95; embedsets re-encodes, so pixels not bytes
        root = SRC / "internal" / "avatar" / "sets"
        for sid in RPG11:
            with self.subTest(set=sid):
                names = sorted(str(p.relative_to(root / sid)) for p in (root / sid).rglob("*.png")); self.assertEqual(names, sorted(str(p.relative_to(UNIFORM / sid)) for p in (UNIFORM / sid).rglob("*.png")))
                for n in names: self.assertEqual(decode_png((root / sid / n).read_bytes()), decode_png((UNIFORM / sid / n).read_bytes()), f"{sid}/{n}: not cropped, scaled or recoloured")

if __name__ == "__main__":
    unittest.main()
