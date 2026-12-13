// Package store defines how the service saves and reads test results.
package store

import (
	"context"
	"time"
)

// Run describes one CI run (one attempt of one workflow run).
type Run struct {
	Repo      string    `json:"repo"`
	RunID     string    `json:"run_id"`
	Attempt   int       `json:"attempt"`
	BuildID   string    `json:"build_id,omitempty"`
	SessionID string    `json:"session_id,omitempty"`
	Commit    string    `json:"commit"`
	Branch    string    `json:"branch"`
	StartedAt time.Time `json:"started_at"`
}

// TestResult is the outcome of one test in one run.
type TestResult struct {
	TestID      string  `json:"test_id"`
	Name        string  `json:"name"`
	Suite       string  `json:"suite"`
	Status      string  `json:"status"`
	DurationSec float64 `json:"duration_sec"`
	Message     string  `json:"message,omitempty"`
}

// RunFilter narrows ListRuns. Empty fields match everything.
type RunFilter struct {
	Repo   string
	Branch string
	Limit  int // 0 means the default of 50
}

// HistoryEntry is one result of one test, together with the run it came from.
type HistoryEntry struct {
	Run    Run        `json:"run"`
	Result TestResult `json:"result"`
}

// Store is the storage the HTTP handlers depend on.
type Store interface {
	// SaveRun stores a run and its results. Saving the same (repo, run id,
	// attempt) again replaces the earlier copy, so CI retries are safe.
	SaveRun(ctx context.Context, run Run, results []TestResult) error

	// ListRuns returns runs, newest first.
	ListRuns(ctx context.Context, f RunFilter) ([]Run, error)

	// TestHistory returns the recorded results of one test, newest run first,
	// at most limit entries (0 or less means 100). testID is the stable
	// "suite::name" key. An unknown test gives an empty slice, not an error.
	TestHistory(ctx context.Context, testID string, limit int) ([]HistoryEntry, error)

	Close() error
}
