package contracts

import (
	"crypto/sha256"
	"encoding/hex"

	"opentgtylab/braind/internal/store"
)

// CanonicalJSON matches Python json.dumps(..., ensure_ascii=False, sort_keys=True, separators=(",", ":")).
func CanonicalJSON(value any) (string, error) {
	b, err := store.CanonicalJSON(value)
	if err != nil {
		return "", err
	}
	return string(b), nil
}

// SHA256Value matches Python sha256_value.
func SHA256Value(value any) string {
	b, err := store.CanonicalJSON(value)
	if err != nil {
		return ""
	}
	sum := sha256.Sum256(b)
	return hex.EncodeToString(sum[:])
}

// MakeTaskKey matches Python make_task_key.
func MakeTaskKey(workflowID string, round int, capability string, input map[string]any, scopeSnapshotHash string) string {
	return SHA256Value(map[string]any{
		"workflow_id":          workflowID,
		"round":                round,
		"capability":           capability,
		"input":                input,
		"scope_snapshot_hash":  scopeSnapshotHash,
	})
}
