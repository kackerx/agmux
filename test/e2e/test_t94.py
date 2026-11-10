"""T94 (follows T93) ten static rpg image sets in the built-in list: rpg-swordsman / paladin / ranger / cleric / arcanist / scholar / alchemist / merchant / rogue / bard, each one idle frame, after itachi and before the
pixel sprites. `agmux avatars` lists 30 sets then the 5 sprites; every state of a session bound to one of them shows its idle frame (the fallback); a user set of the same id replaces it in place.
The order and the counts are written out here from the spec (tasks.md T93), not read from the product; the picker, the 291-frame upload and the hash are test_t49 / test_t52. Spec: specs/m3-config/tasks.md T93 / T94."""
import re, subprocess, unittest
from lib import *
import test_t30 as t30
from test_t28 import IMG_DIMS
from test_t49 import SETS20, RPG10, SETS30
from test_t18 import IDS

RPG_LINE = "{}  builtin  idle 1 · think 0 · read 0 · write 0 · tool 0 · hi 0 · success 0"  # one idle frame; the other states have none and fall back


class Listing(unittest.TestCase):
    def setUp(self):
        self.env = Env(); self.addCleanup(self.env.cleanup); self.cfg = self.env.tmp / "cfg"; self.cfg.mkdir()

    def sets(self):
        r = subprocess.run([BIN, "avatars"], env={"PATH": "/usr/bin:/bin", "HOME": str(self.env.home), "XDG_CONFIG_HOME": str(self.cfg), "XDG_STATE_HOME": str(self.env.state), "LANG": "en_US.UTF-8"}, capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr); head, _, rest = r.stdout.partition("\n\n"); return head.split("\n"), rest

    def test_the_ten_rpg_sets_come_after_itachi_in_manifest_order_then_the_sprites(self):
        lines, rest = self.sets(); ids = [l.split("  ")[0] for l in lines]
        self.assertEqual(len(ids), 30); self.assertEqual(ids[:20], SETS20, "the first 20 are where they were"); self.assertEqual(ids[19], "itachi"); self.assertEqual(ids[20:], RPG10)
        self.assertEqual(re.findall(r"^(bot-\d\d)  ", rest, re.M), IDS, "the five sprites still follow the sets")

    def test_each_rpg_set_is_a_builtin_with_one_idle_frame_and_nothing_else(self):
        lines, _ = self.sets(); self.assertEqual(lines[20:], [RPG_LINE.format(i) for i in RPG10])

    def test_the_source_tree_has_only_idle_png_in_each(self):
        root = SRC / "internal" / "avatar" / "sets"
        for sid in RPG10:
            with self.subTest(set=sid):
                self.assertEqual([p.name for p in (root / sid).iterdir()], ["idle"]); self.assertEqual([p.name for p in (root / sid / "idle").iterdir()], ["idle.png"])

    def test_a_user_set_with_an_rpg_id_replaces_it_and_keeps_its_place(self):
        write_avatar_set(self.cfg, "rpg-paladin", {"idle": 2, "hi": 1}); lines, _ = self.sets()
        self.assertEqual([l.split("  ")[0] for l in lines], SETS30, "same 30 ids, same positions")
        self.assertEqual(lines[21], "rpg-paladin  user  idle 2 · think 0 · read 0 · write 0 · tool 0 · hi 1 · success 0"); self.assertEqual(lines[20], RPG_LINE.format("rpg-swordsman")); self.assertEqual(lines[22], RPG_LINE.format("rpg-ranger"))


class Frames(t30.Base):
    def test_the_17_sessions_cover_all_seven_states(self):  # the premise of the next test
        self.assertEqual(set(self.expect.values()), set(AVATAR_STATES))

    def test_every_state_of_a_session_bound_to_an_rpg_set_shows_its_idle_frame(self):
        table, _ = frame_table(self.env, self.cfg); idle = {s: table[(s, "idle", "idle.png")] for s in RPG10}
        self.assertEqual(len(set(idle.values())), 10, "ten different faces"); self.assertTrue(all(k[1:] == ("idle", "idle.png") for k in table if k[0] in RPG10), "no other frame in any of them")
        for sid in RPG10:
            with self.subTest(set=sid):
                t = self.states_board(sid); seen = sample_steady(lambda: self.ids_by_card(t), 1.0, 0.05); t.close()
                for name, state in self.expect.items():
                    self.assertEqual({s[name] for _, s in seen}, {idle[sid]}, f"{sid}: {name} ({state}) shows the idle frame, always the same one (one frame: no blink)")

    def test_the_rpg_frames_are_the_126x84_crops_of_the_source_files(self):
        table, imgs = frame_table(self.env, self.cfg)
        for sid in RPG10:
            with self.subTest(set=sid):
                data = imgs[table[(sid, "idle", "idle.png")]]["data"]; src = (SRC / "internal" / "avatar" / "sets" / sid / "idle" / "idle.png").read_bytes()
                self.assertEqual(IMG_DIMS(data), (126, 84)); self.assertEqual(data, src, "stored already cropped: sent as it is")


if __name__ == "__main__":
    unittest.main()
