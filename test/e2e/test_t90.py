"""T90 after a resume the user's shell stays in the session's directory (T91, tester side; written from the spec before the code: specs/m6-recall/design.md §2「resume 结束后 shell 留在会话目录」, specs/m3-config/tasks.md 第十七批 T90):
a child process cannot change its parent shell's directory, so `eval "$(agmux shell zsh)"` defines a shell function `agmux` that sets `$AGMUX_CWD_FILE` to a temp file for the call, lets agmux write the session directory into it just
before it execs the resume command in place (`agmux -r` and the board in an ordinary pane; NOT the new-window path of a popup / `--stay`, where the command already runs in the right directory), and `cd`s there when agmux
is gone; the file is removed, the exit status is agmux's (= the resumed program's, it was exec'd). `agmux shell bash` prints the same; fish is not done. `agmux setup` says how to turn it on and touches no rc file.
Black box, three layers: (1) the protocol: `$AGMUX_CWD_FILE` written / not written by the real binary on a real pty; (2) the printed function, evaluated by a REAL zsh (`zsh -f`, no rc files) and a real bash (`--norc`)
in a pane, with a fake `claude` that exits at once: `pwd` after is the session's directory, without the eval the directory is unchanged, no temp file is left in `$TMPDIR` either way; (3) `agmux shell` / `agmux setup` output.
`GUESS:` marks what the spec leaves open (the wording of the setup hint; an unwritable `$AGMUX_CWD_FILE`; what `agmux shell fish` says). Skipped until T90 is in the binary (lib_recall.t90_ready())."""
import os, pathlib, re, shlex, shutil, subprocess, time, unittest, uuid
from lib import wait, Term, tm
from lib_recall import *

needs = unittest.skipUnless(t90_ready(), "T90 is not in this binary yet: written from the spec")
PLAIN = dict(TMUX="/tmp/fake-tmux,1,0", TMUX_PANE="%1")
POPUP = dict(TMUX="/tmp/fake-tmux,1,0")
FUNCTION = r'''agmux() { local f d; f=$(mktemp) || return; AGMUX_CWD_FILE=$f command agmux "$@"; local rc=$?; [[ -s $f ]] && d=$(<"$f") && cd -- "$d"; rm -f -- "$f"; return $rc; }'''
FUNCTION_ZSH = r'''agmux() { local f d rc; f=$(mktemp) || return; { AGMUX_CWD_FILE=$f command agmux "$@"; rc=$?; [[ -s $f ]] && d=$(<"$f") && cd -- "$d"; } always { rm -f -- "$f"; }; return $rc; }'''  # 7c33aec: zsh's own form (a ctrl+c in the middle still removes the file); bash keeps the spec's FUNCTION
SHELLS = {"zsh": ("zsh", "-f", "-i"), "bash": ("bash", "--norc", "--noprofile", "-i")}
squash = lambda s: re.sub(r"\s+", " ", s).strip()
real = os.path.realpath


def have(shell): return shutil.which(shell) is not None


class Sh(Term):
    """an interactive shell in a pane (a real pty): PATH = the recall fakes (claude, ...) + a directory that holds `agmux` (the binary under test) [+ the fake tmux]; `$TMPDIR` is a directory of its own so that a
    leftover temp file is seen; `say(cmd)` types a line; `sync()` waits until the shell is back at its prompt (a sentinel it echoes)"""

    def __init__(self, env, shell, w=220, h=40, cwd=None, tmux=False, slow=False, **extra):
        self.env, self.w, self.h, self.name, self.n = env, w, h, "s" + uuid.uuid4().hex[:8], 0
        self.shim = env.tmp / "shim"; self.shim.mkdir(exist_ok=True)
        if slow: (self.shim / "agmux").write_text(f"#!/bin/sh\n[ \"$1\" = show ] && sleep 30\nexec {shlex.quote(BIN)} \"$@\"\n"); (self.shim / "agmux").chmod(0o755)  # a call that is still running when ctrl+c comes
        elif not (self.shim / "agmux").exists(): (self.shim / "agmux").symlink_to(BIN)
        self.tmpdir = env.tmp / "tmpdir"; self.tmpdir.mkdir(exist_ok=True)
        mk = self.shim / "mktemp"  # macOS mktemp ignores $TMPDIR (it asks the system for the user's temp dir): this one puts the file where the test looks, so that "no temp file left" is a real check
        mk.write_text('#!/bin/sh\nexec /usr/bin/mktemp "${TMPDIR:-/tmp}/tmp.XXXXXXXX"\n'); mk.chmod(0o755)
        base = env.environ(tmux=tmux); path = f"{base['PATH'].split(':')[0]}:{self.shim}:" + ":".join(base["PATH"].split(":")[1:])
        e = env.environ(tmux=tmux, PATH=path, TMPDIR=str(self.tmpdir), PS1="$ ", PROMPT="$ ", **extra)
        cmd = "env -i " + " ".join(f"{k}={shlex.quote(v)}" for k, v in e.items()) + " " + " ".join(map(shlex.quote, (shutil.which(SHELLS[shell][0]), *SHELLS[shell][1:])))
        r = tm("start-server", ";", "set", "-g", "remain-on-exit", "on", ";", "new-session", "-d", "-s", self.name, "-x", w, "-y", h, "-c", str(cwd or env.home), cmd)
        if r.returncode: raise RuntimeError(r.stderr)
        self.sync()

    def say(self, line): self.lit(line); self.keys("Enter")

    def sync(self, timeout=10):
        """type `echo SYNC-<n>` split by quotes so the typed line does not contain the word it prints; wait for it"""
        self.n += 1; self.say(f'echo SYN""C-{self.n}'); ok = wait(lambda: re.search(rf"(?m)^SYNC-{self.n}$", self.text()), timeout); assert ok, "the shell does not answer:\n" + self.text(); return ok

    def joined(self): return tm("capture-pane", "-p", "-J", "-t", self.name).stdout

    def reports(self): return re.findall(r"(?m)^RC\[(\d+)\] CWD\[(.*)\]$", self.joined())

    def report(self, timeout=15):
        """what `echo "RC[$?] CWD[$PWD]"` said after the last command: (rc, pwd); the typed line has `$` in it, the answer has the values"""
        m = wait(lambda: re.findall(r"(?m)^RC\[(\d+)\] CWD\[(.*)\]$", self.joined()), timeout); assert m, "no report:\n" + self.joined(); return int(m[-1][0]), m[-1][1]


class Layer:
    """host helpers: self.env (RecallEnv), self.ids, self.dirs of the wrap corpus"""

    def corpus_wrap(self, n=2):
        w = wrap_corpus(self.env, n); self.ids, self.dirs = [x[0] for x in w], [x[1] for x in w]

    def leftovers(self): return sorted(p.name for p in (self.env.tmp / "tmpdir").glob("*")) if (self.env.tmp / "tmpdir").exists() else []

    def at_resume_screen(self, t, *names):
        self.assertTrue(wait(lambda: all(n in t.text() for n in names), 12), t.text()); time.sleep(0.6)


@needs
class Protocol(Layer, unittest.TestCase):
    """the file protocol on the real binary: `$AGMUX_CWD_FILE` is written with the session's directory just before the in-place exec, and only then"""

    def setUp(self):
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); self.corpus_wrap(); self.f = self.env.tmp / "cwdfile"

    def term(self, args="-r wrap", **kw):
        t = RTerm(self.env, args=args, w=140, h=40, **{"AGMUX_CWD_FILE": str(self.f), **kw}); self.addCleanup(t.close); return t

    def test_agmux_r_writes_the_directory_of_the_resumed_session_into_the_file(self):
        t = self.term(); self.at_resume_screen(t, "wrap-1", "wrap-2"); t.keys("Enter"); self.assertTrue(wait(lambda: self.env.ran("claude"), 8), t.text())
        self.assertTrue(self.f.exists(), "written before the exec"); self.assertEqual(real(self.f.read_text().strip()), real(self.dirs[0]), "the directory of wrap-1, the selected one, nothing else in it"); self.assertEqual(len(self.f.read_text().strip().splitlines()), 1)
        self.assertEqual(real(self.env.ran("claude")[0]["cwd"]), real(self.dirs[0]), "and that is where the resumed claude ran")

    def test_the_second_session_the_one_that_is_selected_is_the_one_written(self):
        t = self.term(); self.at_resume_screen(t, "wrap-1", "wrap-2"); t.keys("Down"); time.sleep(0.5); t.keys("Enter"); self.assertTrue(wait(lambda: self.env.ran("claude"), 8), t.text()); self.assertEqual(real(self.f.read_text().strip()), real(self.dirs[1]))

    def test_a_typed_query_resume_writes_it_too(self):
        t = self.term(args="-r"); self.at_resume_screen(t, "wrap-1"); t.lit("'wrap test"); time.sleep(0.5); t.keys("Enter"); time.sleep(0.6); t.keys("Enter"); self.assertTrue(wait(lambda: self.env.ran("claude"), 8), t.text()); self.assertEqual(real(self.f.read_text().strip()), real(self.dirs[0]))

    def test_leaving_without_resuming_writes_nothing(self):
        t = self.term(); self.at_resume_screen(t, "wrap-1"); t.keys("C-c"); self.assertIsNotNone(t.exit_status(6), "ctrl+c quits"); time.sleep(0.5)
        self.assertFalse(self.f.exists() and self.f.read_text().strip(), "no directory when nothing was resumed"); self.assertEqual(self.env.ran("claude"), [])

    def test_a_directory_that_is_gone_resumes_nothing_and_writes_nothing(self):
        shutil.rmtree(self.dirs[0]); t = self.term(); self.at_resume_screen(t, "wrap-1"); t.keys("Enter"); time.sleep(1.2); self.assertFalse(self.f.exists() and self.f.read_text().strip()); self.assertEqual(self.env.ran("claude"), []); self.assertTrue(t.alive())

    def test_without_the_variable_nothing_is_written_anywhere_and_resume_works(self):
        before = set(p.name for p in self.env.tmp.iterdir()); t = RTerm(self.env, args="-r wrap", w=140, h=40); self.addCleanup(t.close); self.at_resume_screen(t, "wrap-1"); t.keys("Enter"); self.assertTrue(wait(lambda: self.env.ran("claude"), 8), t.text())
        self.assertFalse(self.f.exists()); self.assertEqual(set(p.name for p in self.env.tmp.iterdir()) - before - {"rec"}, set(), "no new file in the test's temp tree (the fakes' own records aside)")

    def test_an_unwritable_file_does_not_stop_the_resume(self):
        t = self.term(AGMUX_CWD_FILE="/nonexistent-dir/x/cwd"); self.at_resume_screen(t, "wrap-1"); t.keys("Enter"); self.assertTrue(wait(lambda: self.env.ran("claude"), 8), "GUESS: a note for the user's shell must not cost the resume\n" + t.text())

    def test_the_board_in_an_ordinary_pane_writes_it_when_it_execs_in_place(self):
        self.env.reg("live1", name="live-one", nameSource="user", tmux="sess:@1.%51", cwd=str(self.env.home / "work" / "live"))
        t = RTerm(self.env, args="board", w=140, h=40, tmux=True, AGMUX_CWD_FILE=str(self.f), **PLAIN); self.addCleanup(t.close); self.assertTrue(wait(lambda: "live-one" in t.text(), 10), t.text()); time.sleep(0.5)
        t.keys("?"); self.at_resume_screen(t, "wrap-1"); t.lit("'wrap test"); time.sleep(0.6); t.keys("Enter"); time.sleep(0.6); t.keys("Enter"); self.assertTrue(wait(lambda: self.env.ran("claude"), 8), t.text()); self.assertEqual(real(self.f.read_text().strip()), real(self.dirs[0]))

    def test_the_new_window_path_of_a_popup_does_not_write_it(self):
        self.env.reg("live1", name="live-one", nameSource="user", tmux="sess:@1.%51", cwd=str(self.env.home / "work" / "live")); (self.env.fake / "tmux.newwindow").write_text("%88\n")
        t = RTerm(self.env, args="board", w=140, h=40, tmux=True, AGMUX_CWD_FILE=str(self.f), **POPUP); self.addCleanup(t.close); self.assertTrue(wait(lambda: "live-one" in t.text(), 10), t.text()); time.sleep(0.5)
        t.keys("?"); self.at_resume_screen(t, "wrap-1"); t.lit("'wrap test"); time.sleep(0.6); t.keys("Enter"); time.sleep(0.6); t.keys("Enter")
        self.assertTrue(wait(lambda: [c for c in self.env.tmux_calls() if c and c[0] == "new-window"], 8), "the resume went through a new tmux window:\n" + t.text()); time.sleep(0.8)
        self.assertFalse(self.f.exists() and self.f.read_text().strip(), "nothing for the user's shell to cd to: the window is already in the session's directory")


class InShell(Layer):
    """host: SHELL = "zsh" | "bash"; the cases the user lives: eval the function, run agmux, look where the shell is"""
    SHELL = "zsh"

    def setUp(self):
        if not have(SHELLS[self.SHELL][0]): self.skipTest(f"no {self.SHELL} on this machine")
        self.env = RecallEnv(); self.addCleanup(self.env.cleanup); self.corpus_wrap(); self.start_dir = self.env.home / "elsewhere"; self.start_dir.mkdir()

    def shell(self, **kw):
        t = Sh(self.env, self.SHELL, cwd=self.start_dir, **kw); self.addCleanup(t.close); return t

    def enable(self, t):
        t.say(f'eval "$(agmux shell {self.SHELL})"'); t.sync()

    def run_ui(self, t, line="agmux -r wrap", keys=("Enter",), wait_for=("wrap-1", "wrap-2")):
        """type `line; echo RC CWD`, wait for the screen of the UI, press keys, wait for the shell's report: (rc, pwd)"""
        n0 = len(t.reports()); t.say(line + '; echo "RC[$?] CWD[$PWD]"'); self.at_resume_screen(t, *wait_for)
        for k in keys: t.keys(k); time.sleep(0.4)
        if keys[-1] == "Enter" and not wait(lambda: len(t.reports()) > n0, 5): t.keys("Enter")  # an enter while the index is still being built is ignored (design: window in the making): once more
        return t.report()

    def test_after_the_eval_a_resume_leaves_the_shell_in_the_session_directory(self):
        t = self.shell(); self.enable(t); rc, cwd = self.run_ui(t); self.assertEqual(real(cwd), real(self.dirs[0]), "`pwd` is the directory of wrap-1"); self.assertEqual(rc, 0); r = self.env.ran("claude")
        self.assertEqual(len(r), 1); self.assertEqual((real(r[0]["cwd"]), r[0]["argv"]), (real(self.dirs[0]), ["--resume", self.ids[0]])); self.assertEqual(self.leftovers(), [], "the temp file is removed")

    def test_the_directory_is_the_selected_sessions_not_the_first(self):
        t = self.shell(); self.enable(t); rc, cwd = self.run_ui(t, keys=("Down", "Enter")); self.assertEqual(real(cwd), real(self.dirs[1])); self.assertEqual(self.leftovers(), [])

    def test_the_exit_status_of_the_resumed_program_comes_back_through_the_function(self):
        f = self.env.rbin / "claude"; f.write_text(f.read_text().replace("exit 0", "exit 7")); t = self.shell(); self.enable(t); rc, cwd = self.run_ui(t)
        self.assertEqual(rc, 7, "return $rc: the function is as transparent as the program"); self.assertEqual(real(cwd), real(self.dirs[0]), "and the shell still went there"); self.assertEqual(self.leftovers(), [])

    def test_without_the_eval_the_directory_does_not_change_and_nothing_is_left_behind(self):
        t = self.shell(); rc, cwd = self.run_ui(t); self.assertEqual(real(cwd), real(str(self.start_dir)), "no function: the shell is where it was"); self.assertEqual(rc, 0); self.assertEqual(len(self.env.ran("claude")), 1, "the resume itself worked")
        self.assertEqual(self.leftovers(), [], "no temp file anywhere in $TMPDIR")

    def test_quitting_the_screen_keeps_the_directory_and_leaves_no_file(self):
        t = self.shell(); self.enable(t); rc, cwd = self.run_ui(t, keys=("C-c",)); self.assertEqual(real(cwd), real(str(self.start_dir)), "nothing resumed, nothing to go to"); self.assertEqual(self.env.ran("claude"), []); self.assertEqual(self.leftovers(), [])

    def test_a_second_resume_goes_to_the_second_directory_and_a_quit_after_it_stays_there(self):
        t = self.shell(); self.enable(t); self.assertEqual(real(self.run_ui(t)[1]), real(self.dirs[0])); rc, cwd = self.run_ui(t, keys=("Down", "Enter")); self.assertEqual(real(cwd), real(self.dirs[1]), "wrap-2 this time")
        rc, cwd = self.run_ui(t, keys=("C-c",)); self.assertEqual(real(cwd), real(self.dirs[1]), "a call that resumes nothing leaves the shell where the last one put it"); self.assertEqual(self.leftovers(), [])

    def test_a_directory_with_spaces_dollars_and_quotes_in_its_name(self):
        d = self.env.home / "work" / "we ird $x ;q 'quote' `bt`"; d.mkdir(parents=True); sid = "dddd0001-0000-4000-8000-000000000001"
        self.env.claude_file(str(d), sid, claude_lines(sid, str(d), "main", [("u", "unique sentence zebra")], title="weirdname"), age=1); t = self.shell(); self.enable(t)
        rc, cwd = self.run_ui(t, "agmux -r weirdname", wait_for=("weirdname",)); self.assertEqual(real(cwd), real(str(d)), "cd -- \"$d\": every character survives the file and the shell"); self.assertEqual(self.leftovers(), [])

    def test_the_board_in_an_ordinary_pane_does_it_too(self):
        self.env.reg("live1", name="live-one", nameSource="user", tmux="sess:@1.%51", cwd=str(self.env.home / "work" / "live")); t = self.shell(tmux=True, **PLAIN); self.enable(t)
        t.say('agmux board; echo "RC[$?] CWD[$PWD]"'); self.assertTrue(wait(lambda: "live-one" in t.text(), 10), t.text()); time.sleep(0.5); t.keys("?"); self.at_resume_screen(t, "wrap-1"); t.lit("'wrap test"); time.sleep(0.6); t.keys("Enter"); time.sleep(0.6); t.keys("Enter")
        rc, cwd = t.report(); self.assertEqual(real(cwd), real(self.dirs[0]), "the board execs the resume in this pane: same as -r"); self.assertEqual(len(self.env.ran("claude")), 1); self.assertEqual(self.leftovers(), [])

    def test_the_board_in_a_popup_stays_where_it_is_the_window_is_made_elsewhere(self):
        self.env.reg("live1", name="live-one", nameSource="user", tmux="sess:@1.%51", cwd=str(self.env.home / "work" / "live")); (self.env.fake / "tmux.newwindow").write_text("%88\n"); t = self.shell(tmux=True, **POPUP); self.enable(t)
        t.say('agmux board; echo "RC[$?] CWD[$PWD]"'); self.assertTrue(wait(lambda: "live-one" in t.text(), 10), t.text()); time.sleep(0.5); t.keys("?"); self.at_resume_screen(t, "wrap-1"); t.lit("'wrap test"); time.sleep(0.6); t.keys("Enter"); time.sleep(0.6); t.keys("Enter")
        self.assertTrue(wait(lambda: [c for c in self.env.tmux_calls() if c and c[0] == "new-window"], 8), t.text()); time.sleep(0.8); t.keys("Q"); rc, cwd = t.report(); self.assertEqual(real(cwd), real(str(self.start_dir)), "the new-window path writes nothing"); self.assertEqual(self.leftovers(), [])


@needs
class Zsh(InShell, unittest.TestCase):
    SHELL = "zsh"

    def test_a_ctrl_c_in_the_middle_of_a_call_leaves_no_temp_file_and_the_shell_stays_put(self):
        t = Sh(self.env, "zsh", cwd=self.start_dir, slow=True); self.addCleanup(t.close); self.enable(t); t.say("agmux show"); self.assertTrue(wait(lambda: self.leftovers(), 6), "the function made its temp file and the call is running"); t.keys("C-c"); time.sleep(0.8); t.sync()
        self.assertEqual(self.leftovers(), [], "`always`: the file goes also when the call is interrupted"); t.say('echo "RC[0] CWD[$PWD]"'); self.assertTrue(wait(lambda: t.reports(), 8)); self.assertEqual(real(t.reports()[-1][1]), real(str(self.start_dir)), "and the shell is where it was")


@needs
class Bash(InShell, unittest.TestCase): SHELL = "bash"


@needs
class Printed(unittest.TestCase):
    def sh(self, *args, home=None):
        return subprocess.run([BIN, "shell", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10, env={"PATH": "/usr/bin:/bin", "HOME": home or "/nonexistent", "LANG": "en_US.UTF-8"})

    def test_zsh_prints_the_function_of_the_spec_and_nothing_else(self):
        r = self.sh("zsh"); self.assertEqual(r.returncode, 0, r.stderr); self.assertEqual(r.stderr, ""); self.assertEqual(squash(r.stdout), squash(FUNCTION_ZSH), "zsh: the function with `{ ... } always { rm -f }` (whitespace aside)")

    def test_bash_prints_the_function_of_the_spec(self):
        b = self.sh("bash"); self.assertEqual(b.returncode, 0, b.stderr); self.assertEqual(b.stderr, ""); self.assertEqual(squash(b.stdout), squash(FUNCTION), "bash: the spec's text, unchanged"); self.assertNotEqual(b.stdout, self.sh("zsh").stdout, "7c33aec: the two differ (`always` is zsh's)")

    def test_the_output_is_deterministic_and_has_no_side_effects(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            a = self.sh("zsh", home=d); b = self.sh("zsh", home=d); self.assertEqual(a.stdout, b.stdout); self.assertEqual(list(pathlib.Path(d).iterdir()), [], "nothing written: no rc file, no state")

    def test_fish_and_anything_else_is_refused_with_a_usage_error_and_no_function(self):
        for args in (("fish",), ("tcsh",), ("",), ()):
            with self.subTest(args=args):
                r = self.sh(*args); self.assertNotEqual(r.returncode, 0, "GUESS: fish is not done (design); a shell that is not there is an error, not an empty eval"); self.assertEqual(r.stdout, "", "nothing on stdout: eval of it must do nothing"); self.assertNotEqual(r.stderr, "")

    def test_setup_tells_how_to_turn_it_on_and_touches_no_rc_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            h = pathlib.Path(d); (h / ".claude").mkdir(); before = sorted(str(p.relative_to(h)) for p in h.rglob("*"))
            r = subprocess.run([BIN, "setup"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=15, env={"PATH": "/usr/bin:/bin", "HOME": d, "LANG": "en_US.UTF-8", "XDG_STATE_HOME": d + "/st"})
            out = r.stdout + r.stderr; self.assertIn("agmux shell", out, "GUESS: the hint names the command"); self.assertIn("eval", out, "and says it is eval'd"); self.assertEqual(sorted(str(p.relative_to(h)) for p in h.rglob("*")), before, "a dry run changes nothing, and no .zshrc / .bashrc is written")
            r = subprocess.run([BIN, "setup", "--write"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=15, env={"PATH": "/usr/bin:/bin", "HOME": d, "LANG": "en_US.UTF-8", "XDG_STATE_HOME": d + "/st"})
            self.assertIn("agmux shell", r.stdout + r.stderr); self.assertFalse(any((h / n).exists() for n in (".zshrc", ".bashrc", ".bash_profile", ".zprofile", ".profile")), "`--write` does not edit the user's rc files either")


if __name__ == "__main__":
    unittest.main()
