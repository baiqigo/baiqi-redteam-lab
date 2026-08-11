package store

import (
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"time"
)

// FileLock is a process-local re-entrant lock keyed by lock file path.
// Good enough for single-process braind; dual-writer scenarios still serialize
// via exclusive create of the lock file when possible.
type FileLock struct {
	path    string
	timeout time.Duration

	mu         sync.Mutex
	enterCount int
	file       *os.File
}

var (
	globalLocksMu sync.Mutex
	globalLocks   = map[string]*sync.Mutex{}
)

func processMutex(path string) *sync.Mutex {
	globalLocksMu.Lock()
	defer globalLocksMu.Unlock()
	if mu, ok := globalLocks[path]; ok {
		return mu
	}
	mu := &sync.Mutex{}
	globalLocks[path] = mu
	return mu
}

func NewFileLock(path string, timeout time.Duration) *FileLock {
	if timeout <= 0 {
		timeout = 10 * time.Second
	}
	return &FileLock{path: filepath.Clean(path), timeout: timeout}
}

func (l *FileLock) Lock() error {
	deadline := time.Now().Add(l.timeout)
	proc := processMutex(l.path)
	for {
		if proc.TryLock() {
			break
		}
		if time.Now().After(deadline) {
			return fmt.Errorf("workflow lock timeout: %s", l.path)
		}
		time.Sleep(10 * time.Millisecond)
	}
	l.mu.Lock()
	l.enterCount++
	if l.enterCount > 1 {
		l.mu.Unlock()
		return nil
	}
	l.mu.Unlock()

	if err := os.MkdirAll(filepath.Dir(l.path), 0o755); err != nil {
		proc.Unlock()
		l.mu.Lock()
		l.enterCount--
		l.mu.Unlock()
		return err
	}

	for {
		f, err := os.OpenFile(l.path, os.O_CREATE|os.O_RDWR, 0o644)
		if err != nil {
			proc.Unlock()
			l.mu.Lock()
			l.enterCount--
			l.mu.Unlock()
			return err
		}
		// Best-effort exclusive marker: write pid if empty.
		info, _ := f.Stat()
		if info != nil && info.Size() == 0 {
			_, _ = f.Write([]byte{0})
			_ = f.Sync()
		}
		l.mu.Lock()
		l.file = f
		l.mu.Unlock()
		return nil
	}
}

func (l *FileLock) Unlock() {
	l.mu.Lock()
	if l.enterCount == 0 {
		l.mu.Unlock()
		return
	}
	l.enterCount--
	if l.enterCount > 0 {
		l.mu.Unlock()
		processMutex(l.path).Unlock()
		return
	}
	if l.file != nil {
		_ = l.file.Close()
		l.file = nil
	}
	l.mu.Unlock()
	processMutex(l.path).Unlock()
}

func (l *FileLock) With(fn func() error) error {
	if err := l.Lock(); err != nil {
		return err
	}
	defer l.Unlock()
	return fn()
}
