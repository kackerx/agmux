package recall

import (
	"encoding/json"
	"time"
)

// Agy reads the user inputs in <dir>/history.jsonl. The conversation databases
// are outside the history reader.
type Agy struct{ Dir string }

func (Agy) Name() string { return "agy" }

func (a Agy) Files() ([]string, error) { return glob(a.Dir, "history.jsonl") }

func (Agy) Resume(h Head) []string { return []string{"agy", "--conversation", h.ID} }

type agyLine struct {
	Display        string `json:"display"`
	Timestamp      int64  `json:"timestamp"` // Unix milliseconds
	Workspace      string `json:"workspace"`
	ConversationID string `json:"conversationId"`
	Type           string `json:"type"`
}

func (Agy) Read(path string) ([]historySession, error) {
	byID := map[string]*historySession{}
	_, err := eachLine(path, 0, func(b []byte) {
		var l agyLine
		if json.Unmarshal(b, &l) != nil || l.ConversationID == "" || l.Type == "slash_command" {
			return
		}
		s := byID[l.ConversationID]
		if s == nil {
			s = &historySession{Head: Head{ID: l.ConversationID, Path: path}}
			byID[l.ConversationID] = s
		}
		if s.CWD == "" {
			s.CWD = l.Workspace
		}
		at := time.UnixMilli(l.Timestamp).UTC()
		if at.After(s.LastInput) {
			s.LastInput = at
		}
		if text, ok := Clean(l.Display); ok {
			if s.Name == "" {
				s.Name = text
			}
			s.Lines = append(s.Lines, Line{Role: '>', At: at, Text: text})
		}
	})
	var sessions []historySession
	for _, s := range byID {
		sessions = append(sessions, *s)
	}
	return sessions, err
}
