package cases

import (
	"fmt"
)

// Summary is a compact operator-facing case view.
type Summary struct {
	CaseID     string         `json:"case_id"`
	Path       string         `json:"path"`
	Revision   int            `json:"revision"`
	Target     any            `json:"target"`
	Objective  map[string]any `json:"objective"`
	Phase      string         `json:"phase"`
	Supervisor map[string]any `json:"supervisor"`
	Completed  []any          `json:"completed_capabilities"`
	Layout     map[string]bool `json:"layout"`
}

// Summarize builds a Summary from a snapshot.
func (r *Repository) Summarize(caseID string) (*Summary, error) {
	snap, err := r.Snapshot(caseID)
	if err != nil {
		return nil, err
	}
	directory, err := r.CaseDirectory(caseID)
	if err != nil {
		return nil, err
	}
	_ = EnsureLayout(directory) // repair missing dirs on read
	state := asMap(snap["state"])
	board := asMap(state["blackboard"])
	sup := asMap(state["supervisor"])
	obj := asMap(state["objective"])
	rev, _ := snap["revision"].(int)
	if rev == 0 {
		switch v := snap["revision"].(type) {
		case float64:
			rev = int(v)
		}
	}
	return &Summary{
		CaseID:     asString(snap["case_id"]),
		Path:       directory,
		Revision:   rev,
		Target:     asMap(state["scope"])["targets"],
		Objective:  obj,
		Phase:      asString(state["phase"]),
		Supervisor: sup,
		Completed:  asSlice(board["completed_capabilities"]),
		Layout:     LayoutStatus(directory),
	}, nil
}

// EnsureOpen loads a case and repairs layout; returns snapshot.
func (r *Repository) EnsureOpen(caseID string) (map[string]any, error) {
	directory, err := r.CaseDirectory(caseID)
	if err != nil {
		return nil, err
	}
	if err := EnsureLayout(directory); err != nil {
		return nil, err
	}
	snap, err := r.Snapshot(caseID)
	if err != nil {
		return nil, fmt.Errorf("case %s: %w", caseID, err)
	}
	snap["path"] = directory
	snap["layout"] = LayoutStatus(directory)
	return snap, nil
}
