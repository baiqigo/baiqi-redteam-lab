package cases

import (
	"fmt"
	"os"
	"path/filepath"
)

// StandardLayout is the on-disk case workspace (CLAUDE.md §G / evidence hygiene).
var StandardDirs = []string{
	"evidence",
	"notes",
	"exports",
	"exports/yara",
	"exports/sigma",
	"exports/iocs",
	"patches",
	"reports",
	"scripts",
}

// EnsureLayout creates the standard case directories under caseDir.
func EnsureLayout(caseDir string) error {
	if err := os.MkdirAll(caseDir, 0o755); err != nil {
		return err
	}
	for _, rel := range StandardDirs {
		if err := os.MkdirAll(filepath.Join(caseDir, rel), 0o755); err != nil {
			return fmt.Errorf("case layout %s: %w", rel, err)
		}
	}
	// Keep a short operator note stub if missing.
	notes := filepath.Join(caseDir, "notes", "README.md")
	if _, err := os.Stat(notes); os.IsNotExist(err) {
		body := "# Case notes\n\nObjective, blockers, and next actions live here. Do not store credentials.\n"
		if err := os.WriteFile(notes, []byte(body), 0o644); err != nil {
			return err
		}
	}
	return nil
}

// LayoutStatus reports which standard dirs exist.
func LayoutStatus(caseDir string) map[string]bool {
	out := map[string]bool{}
	for _, rel := range StandardDirs {
		_, err := os.Stat(filepath.Join(caseDir, rel))
		out[rel] = err == nil
	}
	return out
}
