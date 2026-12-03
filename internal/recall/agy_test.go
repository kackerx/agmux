package recall

import (
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
	"time"
)

const agyID = "15543a49-aaaa-4bbb-8ccc-000000000001"

func TestAgyIndexGroupsAndRefreshesHistory(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "history.jsonl")
	cache := t.TempDir()
	data := readFixture(t, "agy-history.jsonl")
	putTranscript(t, path, data)
	putTranscript(t, filepath.Join(dir, "conversations", agyID+".db"), []byte("unused"))
	src := &agySpy{Agy: Agy{Dir: dir}}
	open := func() *Index {
		ix := &Index{Dir: cache, Sources: []Source{src}}
		updateIndex(t, ix)
		return ix
	}
	ix := open()
	if files, err := src.Files(); err != nil || !slices.Equal(files, []string{path}) {
		t.Errorf("Files: %v, %v", files, err)
	}
	recent := ix.Search("")
	if len(recent) != 2 || recent[0].ID != agyID || recent[1].Title() != "Track the nightly reports." {
		t.Fatalf("recent sessions: %+v", recent)
	}
	e := recent[0].Entry
	if e.Source != "agy" || e.CWD != "/work/archive" || e.Name != "Find the missing archive checksum." || e.Path != path ||
		len(e.Replies) != 0 || !slices.Equal(sentences(e.Users), []string{e.Name, "Check the staging archive too."}) {
		t.Errorf("session %+v", e)
	}
	if len(e.Users) == 2 && (!e.Users[0].At.Equal(time.UnixMilli(1795510150910)) || e.MTime != time.UnixMilli(1795510150930).UnixNano()) {
		t.Errorf("timestamps: %v, %d", e.Users, e.MTime)
	}
	if got := ix.Resume(e); !slices.Equal(got, []string{"agy", "--conversation", agyID}) {
		t.Errorf("resume %q", got)
	}
	for _, q := range []string{"'model", "'no conversation"} {
		if got := ix.Search(q); len(got) != 0 {
			t.Errorf("ignored input was searchable: %q: %+v", q, got)
		}
	}
	if again := open().Search("'staging"); len(again) != 1 || again[0].ID != agyID || src.reads != 1 {
		t.Errorf("cache reuse: %+v, read %d times", again, src.reads)
	}

	// A same-size rewrite with a new mtime must re-read the whole history.
	newData := []byte(strings.Replace(string(data), "Find the missing", "List the missing", 1))
	putTranscript(t, path, newData)
	later := time.Now().Add(time.Hour)
	if err := os.Chtimes(path, later, later); err != nil {
		t.Fatal(err)
	}
	if got := open().Search("'List"); len(got) != 1 || got[0].Title() != "List the missing archive checksum." || src.reads != 2 {
		t.Errorf("same-size rewrite: %+v, read %d times", got, src.reads)
	}

	putTranscript(t, path, []byte(`{"display":"Only the replacement remains.","timestamp":1795510150950,"workspace":"/work/new","conversationId":"new"}`+"\n"))
	recent = open().Search("")
	if len(recent) != 1 || recent[0].ID != "new" || src.reads != 3 {
		t.Errorf("replaced history: %+v, read %d times", recent, src.reads)
	}
	if err := os.Remove(path); err != nil {
		t.Fatal(err)
	}
	if got := open().Entries(); len(got) != 0 {
		t.Errorf("deleted history: %v", got)
	}
	if files, err := os.ReadDir(cache); err != nil || len(files) != 0 {
		t.Errorf("deleted history left a cache: %v, %v", files, err)
	}
}

type agySpy struct {
	Agy
	reads int
}

func (s *agySpy) Read(path string) ([]historySession, error) {
	s.reads++
	return s.Agy.Read(path)
}
