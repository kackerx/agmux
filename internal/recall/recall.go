// Package recall finds closed Claude Code, pi, Codex, and Antigravity CLI sessions
// by matching sentences from their transcripts or input history.
package recall

import (
	"bufio"
	"bytes"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"
	"unicode/utf8"
)

// Source locates and resumes one agent's sessions. A transcriptSource or historySource
// provides the corresponding reader.
type Source interface {
	Name() string             // "claude" | "pi" | "codex" | "agy"
	Files() ([]string, error) // every transcript or history file on this machine
	Resume(h Head) []string   // the command that opens the session again
}

type transcriptSource interface {
	Source
	Read(path string, from int64) (Head, []Line, int64, error) // from byte offset from to the end: what the head says there (it may be only part of it), the new sentences, the offset to go on from
}

// A historySource reads all the sessions in a shared file on each change.
type historySource interface {
	Source
	Read(path string) ([]historySession, error)
}

type historySession struct {
	Head
	Lines     []Line
	LastInput time.Time
}

// Head is what a transcript says about the session. Read gives only what it found in the part it
// read; Merge puts the parts together.
type Head struct {
	ID     string `json:"id"`
	CWD    string `json:"cwd"`
	Name   string `json:"name"`
	Branch string `json:"branch"`
	Agent  string `json:"agent"`
	Path   string `json:"path"`             // the transcript (Resume of pi needs it)
	Custom bool   `json:"custom,omitempty"` // Name was given by the user (Claude's custom-title), not made up (ai-title)
	Live   bool   `json:"-"`                // a running session: set by whoever knows what runs, never by a Source, never cached

	FallbackCWD bool `json:"fallback_cwd,omitempty"` // Codex's first turn directory, until session metadata supplies its cwd
	defaultName bool // an inferred title in this read, used only when no title is known yet
}

// Merge is h with what a later part of the transcript says: the session id and the directory it
// started in stay as first seen (a session may cd), with metadata preferred over a fallback cwd.
// The branch and agent are the latest. An inferred title fills a blank, and a custom title
// stays over an automatic title.
func (h Head) Merge(later Head) Head {
	if h.ID == "" {
		h.ID = later.ID
	}
	if later.CWD != "" && (h.CWD == "" || h.FallbackCWD && !later.FallbackCWD) {
		h.CWD = later.CWD
		h.FallbackCWD = later.FallbackCWD
	}
	if h.Path == "" {
		h.Path = later.Path
	}
	if later.Name != "" && (later.Custom || !h.Custom) && (!later.defaultName || h.Name == "") {
		h.Name, h.Custom = later.Name, later.Custom
	}
	for _, f := range []struct{ to, from *string }{{&h.Branch, &later.Branch}, {&h.Agent, &later.Agent}} {
		if *f.from != "" {
			*f.to = *f.from
		}
	}
	return h
}

// Line is one sentence of the conversation.
type Line struct {
	Role byte      `json:"-"` // '>' you, '<' the agent (not cached: the cache keeps yours and the agent's apart)
	At   time.Time `json:"t"` // zero when the transcript has no time
	Text string    `json:"x"` // one line, at most maxText characters
}

const (
	maxText  = 200 // characters of a sentence that are kept
	minText  = 4   // shorter ones are noise ("ok", "y")
	maxLines = 300 // sentences kept per role in a session
)

// pasted is a block of what the user pasted, which Claude Code wraps as <pasted_content id=…>…</pasted_content …>:
// the pasted text is not a sentence (it can be pages), what is written around it is.
var pasted = regexp.MustCompile(`(?s)<pasted_content\b[^>]*>.*?</pasted_content\b[^>]*>`)

// noise are the starts of what a transcript holds that nobody said: the harness's own messages.
// [Image #n] is not among them: the user said that.
var noise = []string{
	"This session is being continued", "<local-command", "<command-name", "<command-message", "<bash-",
	"<task-notification", "<system-reminder", "[Request interrupted",
}

// Match a credential plus its trailing separator so a fixed-length rule cannot match
// the prefix of a longer token. Preserve the separator when replacing the credential.
var secretToken = regexp.MustCompile(`\b(?:` +
	`AIza[0-9A-Za-z_-]{35}|` +
	`gh[pousr]_[0-9A-Za-z]{36}|github_pat_[0-9A-Za-z_]{24,}|` +
	`npm_[0-9A-Za-z]{36}|` +
	`sk-[0-9A-Za-z_-]{24,}|` +
	`AKIA[0-9A-Z]{16}|` +
	`(?i:bearer) [0-9A-Za-z._~+/-]{23,}[0-9A-Za-z_~+/-]=*` +
	`)([^0-9A-Za-z_-]|$)`)

// Clean folds white space, redacts credentials, and cuts the sentence to maxText characters.
// ok is false for noise or text too short to search.
func Clean(text string) (s string, ok bool) {
	text = strings.TrimSpace(pasted.ReplaceAllString(text, ""))
	for _, n := range noise {
		if strings.HasPrefix(text, n) {
			return "", false
		}
	}
	s = strings.Join(strings.Fields(text), " ")
	s = secretToken.ReplaceAllString(s, "[redacted]${1}")
	if utf8.RuneCountInString(s) < minText {
		return "", false
	}
	if r := []rune(s); len(r) > maxText {
		s = string(r[:maxText])
	}
	return s, true
}

// eachLine calls fn with every complete line of the file from byte offset from on (the slice is
// only good during the call) and returns the offset after the last one: a line the writer has not
// finished (no newline yet) is left for next time. Lines reach megabytes: a long one is put together.
func eachLine(path string, from int64, fn func(line []byte)) (int64, error) {
	f, err := os.Open(path)
	if err != nil {
		return from, err
	}
	defer f.Close()
	if _, err := f.Seek(from, io.SeekStart); err != nil {
		return from, err
	}
	r := bufio.NewReaderSize(f, 256<<10)
	var long []byte
	end := from
	for {
		chunk, err := r.ReadSlice('\n')
		switch {
		case err == bufio.ErrBufferFull:
			long = append(long, chunk...)
			continue
		case err != nil: // end of file, or a read error: the unfinished line is not consumed
			return end, ignoreEOF(err)
		}
		line := chunk
		if long != nil {
			line, long = append(long, chunk...), nil
		}
		end += int64(len(line))
		fn(bytes.TrimRight(line, "\r\n"))
	}
}

func ignoreEOF(err error) error {
	if err == io.EOF {
		return nil
	}
	return err
}

// glob is the pattern for the files of a directory: its own characters are not pattern syntax.
func glob(dir string, pattern ...string) ([]string, error) {
	return filepath.Glob(filepath.Join(strings.NewReplacer(`\`, `\\`, "[", `\[`, "*", `\*`, "?", `\?`).Replace(dir), filepath.Join(pattern...)))
}

// stamp reads an RFC 3339 time, zero when it is not one.
func stamp(s string) time.Time {
	t, _ := time.Parse(time.RFC3339Nano, s)
	return t
}
