package store

import (
	"context"
	"testing"
	"time"
)

func newTestStore(t *testing.T) *SQLite {
	t.Helper()
	s, err := OpenSQLite(":memory:")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { s.Close() })
	return s
}

func seed(t *testing.T, s *SQLite) {
	t.Helper()
	ctx := context.Background()
	base := time.Date(2026, 12, 1, 10, 0, 0, 0, time.UTC)
	runs := []struct {
		id     string
		commit string
		at     time.Time
		status string
	}{
		{"100", "aaa", base, "passed"},
		{"101", "bbb", base.Add(time.Hour), "failed"},
		{"102", "ccc", base.Add(2 * time.Hour), "passed"},
	}
	for _, r := range runs {
		run := Run{Repo: "r", RunID: r.id, Attempt: 1, Commit: r.commit, Branch: "main", StartedAt: r.at}
		results := []TestResult{
			{TestID: "pkg::TestA", Name: "TestA", Suite: "pkg", Status: r.status, DurationSec: 0.2},
			{TestID: "pkg::TestB", Name: "TestB", Suite: "pkg", Status: "passed"},
		}
		if err := s.SaveRun(ctx, run, results); err != nil {
			t.Fatal(err)
		}
	}
}

func TestSaveRunIsIdempotent(t *testing.T) {
	s := newTestStore(t)
	ctx := context.Background()
	run := Run{Repo: "r", RunID: "1", Attempt: 1, Commit: "abc", Branch: "main", StartedAt: time.Now()}
	for i := 0; i < 2; i++ {
		if err := s.SaveRun(ctx, run, []TestResult{{TestID: "s::a", Name: "a", Status: "passed"}}); err != nil {
			t.Fatal(err)
		}
	}
	runs, err := s.ListRuns(ctx, RunFilter{})
	if err != nil || len(runs) != 1 {
		t.Fatalf("want 1 run after saving twice, got %d (%v)", len(runs), err)
	}
	var n int
	if err := s.db.QueryRow(`SELECT COUNT(*) FROM test_results`).Scan(&n); err != nil || n != 1 {
		t.Fatalf("want 1 result row, got %d (%v)", n, err)
	}
}

func TestListRunsNewestFirstAndFilters(t *testing.T) {
	s := newTestStore(t)
	seed(t, s)
	runs, err := s.ListRuns(context.Background(), RunFilter{Repo: "r", Branch: "main"})
	if err != nil {
		t.Fatal(err)
	}
	if len(runs) != 3 || runs[0].RunID != "102" || runs[2].RunID != "100" {
		t.Fatalf("unexpected order: %+v", runs)
	}
	none, _ := s.ListRuns(context.Background(), RunFilter{Repo: "other"})
	if len(none) != 0 {
		t.Fatalf("want no runs for other repo, got %d", len(none))
	}
}

func TestTestHistory(t *testing.T) {
	s := newTestStore(t)
	seed(t, s)
	ctx := context.Background()

	got, err := s.TestHistory(ctx, "pkg::TestA", 10)
	if err != nil {
		t.Fatalf("TestHistory: %v", err)
	}
	if len(got) != 3 {
		t.Fatalf("want 3 entries, got %d", len(got))
	}
	if got[0].Run.RunID != "102" || got[2].Run.RunID != "100" {
		t.Errorf("want newest run first, got %s ... %s", got[0].Run.RunID, got[2].Run.RunID)
	}
	if got[1].Result.Status != "failed" || got[1].Run.Commit != "bbb" {
		t.Errorf("middle entry should be the failed run on commit bbb, got %+v", got[1])
	}

	limited, err := s.TestHistory(ctx, "pkg::TestA", 2)
	if err != nil || len(limited) != 2 {
		t.Errorf("limit 2: got %d entries (%v)", len(limited), err)
	}

	unknown, err := s.TestHistory(ctx, "pkg::Nope", 10)
	if err != nil || len(unknown) != 0 {
		t.Errorf("unknown test: want empty result and no error, got %d (%v)", len(unknown), err)
	}
}
