package recall

import (
	"os"
	"path/filepath"
	"reflect"
	"slices"
	"testing"
	"time"
)

const codexID = "019e0100-aaaa-7bbb-8ccc-000000000001"

func TestCodexRead(t *testing.T) {
	path := filepath.Join("testdata", "codex-rollout.jsonl")
	h, lines, end, err := (Codex{}).Read(path, 0)
	if err != nil {
		t.Fatal(err)
	}
	if h.ID != codexID || h.CWD != "/work/catalog" || h.Branch != "fix/catalog-index" || h.Path != path || h.Name != "Why does the catalog skip archived items?" {
		t.Errorf("head %+v", h)
	}
	want := []Line{
		{Role: '>', At: stamp("2026-12-02T01:00:06Z"), Text: "Why does the catalog skip archived items?"},
		{Role: '<', At: stamp("2026-12-02T01:00:10Z"), Text: "The catalog query filters archived items."},
	}
	if !reflect.DeepEqual(lines, want) {
		t.Errorf("sentences %+v, want %+v", lines, want)
	}
	if info, err := os.Stat(path); err != nil || end != info.Size() {
		t.Errorf("offset %d, stat %v %v", end, info, err)
	}
}

func TestCodexFallbackDirectory(t *testing.T) {
	path := writeLines(t,
		`{"type":"session_meta","payload":{"id":"legacy-id"}}`,
		`{"type":"turn_context", "payload":{"cwd":"/work/first"}}`,
		`{"type":"turn_context","payload":{"cwd":"/work/second"}}`,
		`{"type":"response_item","payload":{"type":"message","role":"system","content":[{"type":"input_text","text":"Skip this system message."}]}}`,
	)
	h, lines, _, err := (Codex{}).Read(path, 0)
	if err != nil || h.CWD != "/work/first" || h.ID != "legacy-id" || h.Branch != "" || len(lines) != 0 {
		t.Errorf("head %+v, lines %v, err %v", h, lines, err)
	}
}

func TestCodexIndexReadsOnFromOffset(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "sessions", "2026", "12", "02", "rollout-2026-12-02T01-00-00-"+codexID+".jsonl")
	data := readFixture(t, "codex-rollout.jsonl")
	putTranscript(t, path, data)
	src := &spy{transcriptSource: Codex{Dir: dir}}
	ix := &Index{Dir: t.TempDir(), Sources: []Source{src}}
	updateIndex(t, ix)
	first := ix.Search("'archived")
	if len(first) != 1 || first[0].Source != "codex" || first[0].Hits != 2 {
		t.Fatalf("first search: %+v", first)
	}

	more := "\n" + `{"type":"response_item","payload":{"type":"message","role":"user","content":[{"type":"input_text","text":"Add the catalog rollback test."}]}}`
	putTranscript(t, path, append(slices.Clone(data), more...))
	updateIndex(t, ix)
	if got := ix.Search("'rollback"); len(got) != 0 {
		t.Fatalf("the unfinished line was consumed: %+v", got)
	}
	putTranscript(t, path, append(slices.Clone(data), (more+"\n")...))
	updateIndex(t, ix)
	got := ix.Search("'rollback")
	if len(got) != 1 || got[0].Title() != first[0].Title() || got[0].Title() != "Why does the catalog skip archived items?" ||
		got[0].CWD != "/work/catalog" || !slices.Equal(ix.Resume(got[0].Entry), []string{"codex", "resume", codexID}) {
		t.Fatalf("search after completing the line: %+v", got)
	}
	if reads := src.readsOf(filepath.Base(path)); !slices.Equal(reads, []int64{0, int64(len(data)), int64(len(data) + 1)}) {
		t.Errorf("read offsets %v", reads)
	}
}

func TestCodexMetadataCanFillInAfterFirstRead(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "sessions", "2026", "12", "02", "rollout-example.jsonl")
	start := `{"type":"turn_context","payload":{"cwd":"/work/turn"}}` + "\n"
	putTranscript(t, path, []byte(start))
	ix := &Index{Dir: t.TempDir(), Sources: []Source{Codex{Dir: dir}}}
	updateIndex(t, ix)
	if e := ix.Entries()[0]; e.CWD != "/work/turn" || e.Project != "turn" {
		t.Fatalf("fallback entry %+v", e)
	}
	putTranscript(t, path, []byte(start+`{"type":"session_meta","payload":{"session_id":"late-id","cwd":"/work/original"}}`+"\n"))
	updateIndex(t, ix)
	if e := ix.Entries()[0]; e.CWD != "/work/original" || e.Project != "original" || e.ID != "late-id" {
		t.Errorf("entry updated with metadata %+v", e)
	}
}

func TestRecallNewSourceLocations(t *testing.T) {
	home := t.TempDir()
	override := filepath.Join(t.TempDir(), "codex [work]")
	t.Setenv("HOME", home)
	t.Setenv("XDG_CACHE_HOME", t.TempDir())
	t.Setenv("CLAUDE_CONFIG_DIR", "")
	t.Setenv("PI_CODING_AGENT_DIR", "")
	history := filepath.Join(home, ".gemini", "antigravity-cli", "history.jsonl")
	putTranscript(t, history, readFixture(t, "agy-history.jsonl"))
	rollout := "rollout-example.jsonl"
	defaultPath := filepath.Join(home, ".codex", "sessions", "2026", "12", "02", rollout)
	overridePath := filepath.Join(override, "sessions", "another-layout", rollout)
	putTranscript(t, defaultPath, readFixture(t, "codex-rollout.jsonl"))
	putTranscript(t, overridePath, readFixture(t, "codex-rollout.jsonl"))
	putTranscript(t, filepath.Join(override, "sessions", "not-a-rollout.jsonl"), []byte("{}\n"))
	for _, tc := range []struct{ home, want string }{{"", defaultPath}, {override, overridePath}} {
		t.Setenv("CODEX_HOME", tc.home)
		ix, err := Default()
		if err != nil {
			t.Fatal(err)
		}
		if len(ix.Sources) != 4 {
			t.Fatalf("default sources: %v", ix.Sources)
		}
		updateIndex(t, ix)
		if got := ix.Search("'catalog"); len(got) != 1 || got[0].Path != tc.want {
			t.Errorf("CODEX_HOME %q: got %+v, want %q", tc.home, got, tc.want)
		}
		if got := ix.Search("'checksum"); len(got) != 1 || got[0].Path != history || got[0].MTime != time.UnixMilli(1795510150930).UnixNano() {
			t.Errorf("agy history result %+v", got)
		}
	}
}

func readFixture(t *testing.T, name string) []byte {
	t.Helper()
	b, err := os.ReadFile(filepath.Join("testdata", name))
	if err != nil {
		t.Fatal(err)
	}
	return b
}

func putTranscript(t *testing.T, path string, data []byte) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, data, 0o644); err != nil {
		t.Fatal(err)
	}
}

func updateIndex(t *testing.T, ix *Index) {
	t.Helper()
	if err := ix.Update(); err != nil {
		t.Fatal(err)
	}
}

func TestDefaultWithExplicitDirectoriesAndNoHome(t *testing.T) {
	t.Setenv("HOME", "")
	t.Setenv("XDG_CACHE_HOME", t.TempDir())
	t.Setenv("CLAUDE_CONFIG_DIR", t.TempDir())
	t.Setenv("PI_CODING_AGENT_DIR", t.TempDir())
	t.Setenv("CODEX_HOME", t.TempDir())
	ix, err := Default()
	if err != nil {
		t.Fatal(err)
	}
	var names []string
	for _, src := range ix.Sources {
		names = append(names, src.Name())
	}
	if !slices.Equal(names, []string{"claude", "pi", "codex"}) {
		t.Errorf("sources with explicit directories: %q", names)
	}
}

func TestCodexChildResumesItsOwnRollout(t *testing.T) {
	const id = "019e0100-aaaa-7bbb-8ccc-000000000002"
	dir := t.TempDir()
	path := filepath.Join(dir, "sessions", "2026", "11", "18", "rollout-2026-11-18T19-23-37-"+id+".jsonl")
	putTranscript(t, path, readFixture(t, "codex-child-rollout.jsonl"))
	ix := &Index{Dir: t.TempDir(), Sources: []Source{Codex{Dir: dir}}}
	updateIndex(t, ix)

	got := ix.Search("'child")
	if len(got) != 1 {
		t.Fatalf("child search returned %d sessions", len(got))
	}
	if argv := ix.Resume(got[0].Entry); got[0].ID != id || !slices.Equal(argv, []string{"codex", "resume", id}) {
		t.Errorf("resume %q, session ID %q", argv, got[0].ID)
	}
	if got[0].Title() != "Check the child catalog job." || len(got[0].Users) != 1 || len(ix.Search("'interrupted")) != 0 {
		t.Error("Codex indexed the aborted-turn boilerplate")
	}
}

func TestCodexUnreadableDirectoryDoesNotBlockOtherSources(t *testing.T) {
	dir := t.TempDir()
	blocked := filepath.Join(dir, "codex", "sessions", "00-unreadable")
	putTranscript(t, filepath.Join(blocked, "rollout-junk.jsonl"), []byte("{}\n"))
	if err := os.Chmod(blocked, 0); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { os.Chmod(blocked, 0o700) })
	if _, err := os.ReadDir(blocked); err == nil {
		t.Skip("process can read a chmod 000 directory")
	}

	putTranscript(t, filepath.Join(dir, "codex", "sessions", "2026", "rollout-readable.jsonl"), readFixture(t, "codex-rollout.jsonl"))
	putTranscript(t, filepath.Join(dir, "claude", "projects", "x", "test.jsonl"), readFixture(t, "claude-session.jsonl"))
	putTranscript(t, filepath.Join(dir, "pi", "sessions", "x", "test.jsonl"), readFixture(t, "pi-session.jsonl"))
	putTranscript(t, filepath.Join(dir, "agy", "history.jsonl"), readFixture(t, "agy-history.jsonl"))
	ix := &Index{Dir: t.TempDir(), Sources: []Source{
		Codex{Dir: filepath.Join(dir, "codex")}, Claude{Dir: filepath.Join(dir, "claude")},
		Pi{Dir: filepath.Join(dir, "pi")}, Agy{Dir: filepath.Join(dir, "agy")},
	}}
	updateIndex(t, ix)
	var names []string
	for _, entry := range ix.Entries() {
		if !slices.Contains(names, entry.Source) {
			names = append(names, entry.Source)
		}
	}
	slices.Sort(names)
	if !slices.Equal(names, []string{"agy", "claude", "codex", "pi"}) {
		t.Errorf("sources indexed %v", names)
	}
}
