package board

import (
	"bytes"
	"errors"
	"os"
	"os/exec"
	"strings"
	"testing"
	"testing/fstest"
	"time"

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
	m.up = &imgUpload{out: out, req: map[string]bool{}}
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

func TestUploadFailureIsSaidAndTheSetIsNotRetried(t *testing.T) {
	useThree(t)
	var out bytes.Buffer
	m := uploadModel(&out, store.Session{ID: "a", AvatarID: "s1"})
	m.up.busy = true
	m = m.uploaded(uploadedMsg{id: "s1", err: errors.New("boom")})
	if !strings.Contains(m.msg, "boom") || m.up.busy {
		t.Errorf("msg %q busy %v", m.msg, m.up.busy)
	}
	m.up.req["s1"] = true
	if m.uploadNext() != nil {
		t.Error("a failed set is asked for again")
	}
}

// d hands the terminal to hunk: no upload write goes out until it is back.
func TestNoUploadWriteWhileReviewHasTheTerminal(t *testing.T) {
	f, err := os.CreateTemp(t.TempDir(), "out")
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	m := uploadModel(&bytes.Buffer{})
	out := rawOut{&cursorOut{File: f}, &m.up.gate}
	_, done := m.review(exec.Command("true"), store.Session{})
	wrote := make(chan struct{})
	go func() { out.Write([]byte("x")); close(wrote) }()
	select {
	case <-wrote:
		t.Fatal("an upload wrote while the child had the terminal")
	case <-time.After(100 * time.Millisecond):
	}
	done(nil)
	select {
	case <-wrote:
	case <-time.After(2 * time.Second):
		t.Fatal("the upload is still held after the child is back")
	}
}
