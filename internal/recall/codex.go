package recall

import (
	"cmp"
	"encoding/json"
	"errors"
	"io/fs"
	"path/filepath"
	"strings"
)

// Codex reads rollout files under <dir>/sessions.
type Codex struct{ Dir string }

func (Codex) Name() string { return "codex" }

func (c Codex) Files() ([]string, error) {
	var paths []string
	err := filepath.WalkDir(filepath.Join(c.Dir, "sessions"), func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			if (d != nil && d.IsDir()) || errors.Is(err, fs.ErrNotExist) || errors.Is(err, fs.ErrPermission) {
				return nil
			}
			return err
		}
		if !d.IsDir() && strings.HasPrefix(d.Name(), "rollout-") && strings.HasSuffix(d.Name(), ".jsonl") {
			paths = append(paths, path)
		}
		return nil
	})
	return paths, err
}

func (Codex) Resume(h Head) []string {
	if h.ID == "" {
		return nil
	}
	return []string{"codex", "resume", h.ID}
}

type codexLine struct {
	Type      string `json:"type"`
	Timestamp string `json:"timestamp"`
	Payload   struct {
		ID        string `json:"id"`
		SessionID string `json:"session_id"`
		CWD       string `json:"cwd"`
		Git       struct {
			Branch string `json:"branch"`
		} `json:"git"`
		Type    string `json:"type"`
		Role    string `json:"role"`
		Content []struct {
			Type string `json:"type"`
			Text string `json:"text"`
		} `json:"content"`
	} `json:"payload"`
}

var codexRecords = [][]byte{[]byte(`"session_meta"`), []byte(`"turn_context"`), []byte(`"message"`)}

// Read picks out metadata and user/assistant text. Skip large tool outputs before decoding JSON.
func (Codex) Read(path string, from int64) (Head, []Line, int64, error) {
	h := Head{Path: path}
	var lines []Line
	end, err := eachLine(path, from, func(b []byte) {
		if !containsAny(b, codexRecords) {
			return
		}
		var l codexLine
		if json.Unmarshal(b, &l) != nil {
			return
		}
		p := l.Payload
		switch l.Type {
		case "session_meta":
			// A subagent's session_id can refer to the parent. id belongs to this rollout.
			h = h.Merge(Head{ID: cmp.Or(p.ID, p.SessionID), CWD: p.CWD, Branch: p.Git.Branch})
		case "turn_context":
			h = h.Merge(Head{CWD: p.CWD, FallbackCWD: true})
		case "response_item":
			if p.Type != "message" {
				return
			}
			var role byte
			var blockType string
			switch p.Role {
			case "user":
				role, blockType = '>', "input_text"
			case "assistant":
				role, blockType = '<', "output_text"
			default:
				return
			}
			for _, b := range p.Content {
				if b.Type != blockType || role == '>' && codexInjected(b.Text) {
					continue
				}
				if s, ok := Clean(b.Text); ok {
					if role == '>' && h.Name == "" {
						h.Name, h.defaultName = s, true
					}
					lines = append(lines, Line{Role: role, At: stamp(l.Timestamp), Text: s})
				}
			}
		}
	})
	return h, lines, end, err
}

func codexInjected(text string) bool {
	t := strings.TrimSpace(text)
	return strings.HasPrefix(t, "<environment_context>") || strings.HasPrefix(t, "<user_instructions>") ||
		strings.HasPrefix(t, "# AGENTS.md instructions") || strings.HasPrefix(t, "<turn_aborted>")
}
