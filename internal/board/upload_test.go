package board

import (
	"bytes"
	"errors"
	"strings"
	"testing"
	"testing/fstest"

	"github.com/kackerx/agmux/internal/avatar"
	"github.com/kackerx/agmux/internal/store"
)

// T99: a running board sends a set to the terminal when a card or the picker first needs it.

// useThree loads sets s1, s2, s3 of one idle frame each (picker order: s1, s2, s3, then the sprites).
func useThree(t *testing.T) {
	t.Helper()
	avatar.LoadSetsFrom(fstest.MapFS{}, fstest.MapFS{
		"s1/idle/1.png": pngFile("1"), "s2/idle/1.png": pngFile("2"), "s3/idle/1.png": pngFile("3"),
	})
	t.Cleanup(func() { avatar.LoadSetsFrom(fstest.MapFS{}, fstest.MapFS{}); useImages = false })
	t.Setenv("TMUX", "")
}

// step runs the upload uploadNext starts, as the board does: it returns what was written and the
// model after the answer is taken; "" and the same model when nothing was started.
func step(t *testing.T, m Model) (Model, string, bool) {
	t.Helper()
	cmd := m.uploadNext()
	if cmd == nil {
		return m, "", false
	}
	msg, ok := cmd().(uploadedMsg)
	if !ok {
		t.Fatalf("an upload answers with an uploadedMsg, got %T", cmd())
	}
	return m.uploaded(msg), msg.id, true
}

func uploadModel(out *bytes.Buffer, ss ...store.Session) Model {
	m := New(staticSrc(ss), &fakeRunner{})
	m.up = &imgUpload{img: ImageMode{On: true}, out: out, req: map[string]bool{}}
	return m
}

func TestUploadsOnlyWhatIsNeededAndOnlyOnce(t *testing.T) {
	useThree(t)
	var out bytes.Buffer
	m := uploadModel(&out, store.Session{ID: "a", AvatarID: "s2"}, store.Session{ID: "b", AvatarID: "s2"}, store.Session{ID: "c", AvatarID: "wearing-a-sprite"})
	m, id, ok := step(t, m)
	if !ok || id != "s2" || strings.Count(out.String(), "\x1b_Ga=T") != 1 {
		t.Fatalf("first upload %q (started %v), %d frames written", id, ok, strings.Count(out.String(), "\x1b_Ga=T"))
	}
	if strings.Contains(out.String(), "\x1b[?1049") {
		t.Errorf("a running board is on the alternate screen already: %q", out.String()[:20])
	}
	if _, id, ok := step(t, m); ok {
		t.Errorf("%q uploaded with every card's set there and the picker shut", id)
	}
	// a new session wearing s1 turns up: s1 goes, s2 does not go again
	m.attached.Source = staticSrc{{ID: "a", AvatarID: "s2"}, {ID: "d", AvatarID: "s1"}}
	m, id, ok = step(t, m)
	if !ok || id != "s1" || strings.Count(out.String(), "\x1b_Ga=T") != 2 {
		t.Errorf("a new card's set: %q (started %v), %d frames written", id, ok, strings.Count(out.String(), "\x1b_Ga=T"))
	}
	if _, id, ok := step(t, m); ok {
		t.Errorf("%q again", id)
	}
}

func TestPickerUploadsTheCursorSetFirstThenTheRest(t *testing.T) {
	useThree(t)
	var out bytes.Buffer
	m := uploadModel(&out, store.Session{ID: "a", AvatarID: "s1"})
	m, _, _ = step(t, m) // s1, the card's
	m.mode, m.pick = pickAvatar, 2
	var got []string
	for {
		var id string
		var ok bool
		if m, id, ok = step(t, m); !ok {
			break
		}
		got = append(got, id)
		if len(got) == 1 {
			m.pick = 1 // the cursor moves meanwhile: what is left follows the cursor, not the order of the first ask
		}
	}
	if strings.Join(got, ",") != "s3,s2" {
		t.Errorf("picker uploads %v, want the cursor's s3 first, then s2 (s1 is there)", got)
	}
}

func TestOneUploadAtATimeAndNoneWithoutPictures(t *testing.T) {
	useThree(t)
	var out bytes.Buffer
	m := uploadModel(&out, store.Session{ID: "a", AvatarID: "s1"})
	if m.uploadNext() == nil {
		t.Fatal("nothing started")
	}
	if m.uploadNext() != nil {
		t.Error("a second upload started while the first is on its way")
	}
	m.up = nil // pixel mode, tests: no uploader
	if m.uploadNext() != nil {
		t.Error("an upload without pictures")
	}
}

func TestUploadFailureIsSaidOnceAndTheSetIsNotRetried(t *testing.T) {
	useThree(t)
	var out bytes.Buffer
	m := uploadModel(&out, store.Session{ID: "a", AvatarID: "s1"})
	m.up.img.TTY = "/dev/ttys001"
	m.up.busy = true
	m = m.uploaded(uploadedMsg{id: "s1", err: errors.New("boom")})
	if !strings.Contains(m.msg, "boom") || m.up.busy {
		t.Errorf("msg %q busy %v", m.msg, m.up.busy)
	}
	m.up.req["s1"] = true
	if m.uploadNext() != nil {
		t.Error("a failed set is asked for again")
	}
	m = m.uploaded(uploadedMsg{id: "s1", note: "avatars: cannot write to /dev/ttys001"})
	if m.up.img.TTY != "" || !strings.Contains(m.msg, "cannot write") {
		t.Errorf("a tty that stopped reading is tried again: TTY %q, msg %q", m.up.img.TTY, m.msg)
	}
}

// In tmux the picker sends only the cursor's set (a bulk write to the client's tty is cut into by tmux's drawing).
func TestPickerInTmuxUploadsOnlyTheCursorSet(t *testing.T) {
	useThree(t)
	t.Setenv("TMUX", "/tmp/tmux-1/default,1,0")
	var out bytes.Buffer
	m := uploadModel(&out, store.Session{ID: "a", AvatarID: "s1"})
	m, _, _ = step(t, m)
	m.mode, m.pick = pickAvatar, 2
	var got []string
	for {
		var id string
		var ok bool
		if m, id, ok = step(t, m); !ok {
			break
		}
		got = append(got, id)
	}
	if strings.Join(got, ",") != "s3" {
		t.Errorf("picker in tmux uploads %v, want only s3", got)
	}
}
