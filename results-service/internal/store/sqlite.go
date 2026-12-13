package store

import (
	"context"
	"database/sql"
	"fmt"
	"time"

	_ "modernc.org/sqlite" // pure Go SQLite driver, registers as "sqlite"
)

const schema = `
CREATE TABLE IF NOT EXISTS runs (
	id         INTEGER PRIMARY KEY AUTOINCREMENT,
	repo       TEXT NOT NULL,
	run_id     TEXT NOT NULL,
	attempt    INTEGER NOT NULL,
	build_id   TEXT NOT NULL DEFAULT '',
	session_id TEXT NOT NULL DEFAULT '',
	commit_sha TEXT NOT NULL,
	branch     TEXT NOT NULL DEFAULT '',
	started_at TEXT NOT NULL,
	UNIQUE (repo, run_id, attempt)
);

CREATE TABLE IF NOT EXISTS test_results (
	id           INTEGER PRIMARY KEY AUTOINCREMENT,
	run_pk       INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
	test_id      TEXT NOT NULL,
	name         TEXT NOT NULL,
	suite        TEXT NOT NULL DEFAULT '',
	status       TEXT NOT NULL,
	duration_sec REAL NOT NULL DEFAULT 0,
	message      TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_test_results_test_id ON test_results(test_id);
CREATE INDEX IF NOT EXISTS idx_test_results_run_pk ON test_results(run_pk);
`

// SQLite is a Store backed by a SQLite database.
type SQLite struct {
	db *sql.DB
}

// OpenSQLite opens (and creates, if needed) a database. Use ":memory:" in tests.
func OpenSQLite(path string) (*SQLite, error) {
	dsn := "file::memory:?_pragma=foreign_keys(1)"
	if path != ":memory:" {
		dsn = "file:" + path + "?_pragma=foreign_keys(1)&_pragma=busy_timeout(5000)"
	}
	db, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, fmt.Errorf("store: open: %w", err)
	}
	// One connection keeps ":memory:" databases consistent and avoids lock errors.
	db.SetMaxOpenConns(1)
	if _, err := db.Exec(schema); err != nil {
		db.Close()
		return nil, fmt.Errorf("store: create schema: %w", err)
	}
	return &SQLite{db: db}, nil
}

// Close closes the database.
func (s *SQLite) Close() error { return s.db.Close() }

// SaveRun stores a run and its results in one transaction.
func (s *SQLite) SaveRun(ctx context.Context, run Run, results []TestResult) (err error) {
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer func() {
		if err != nil {
			tx.Rollback()
		}
	}()

	// Replace any earlier copy of this run attempt. Results go with it (ON DELETE CASCADE).
	if _, err = tx.ExecContext(ctx,
		`DELETE FROM runs WHERE repo = ? AND run_id = ? AND attempt = ?`,
		run.Repo, run.RunID, run.Attempt); err != nil {
		return err
	}
	res, err := tx.ExecContext(ctx,
		`INSERT INTO runs (repo, run_id, attempt, build_id, session_id, commit_sha, branch, started_at)
		 VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
		run.Repo, run.RunID, run.Attempt, run.BuildID, run.SessionID, run.Commit, run.Branch,
		run.StartedAt.UTC().Format(time.RFC3339Nano))
	if err != nil {
		return err
	}
	runPK, err := res.LastInsertId()
	if err != nil {
		return err
	}
	for _, r := range results {
		if _, err = tx.ExecContext(ctx,
			`INSERT INTO test_results (run_pk, test_id, name, suite, status, duration_sec, message)
			 VALUES (?, ?, ?, ?, ?, ?, ?)`,
			runPK, r.TestID, r.Name, r.Suite, r.Status, r.DurationSec, r.Message); err != nil {
			return err
		}
	}
	return tx.Commit()
}

// ListRuns returns runs, newest first.
func (s *SQLite) ListRuns(ctx context.Context, f RunFilter) ([]Run, error) {
	limit := f.Limit
	if limit <= 0 {
		limit = 50
	}
	rows, err := s.db.QueryContext(ctx,
		`SELECT repo, run_id, attempt, build_id, session_id, commit_sha, branch, started_at
		 FROM runs
		 WHERE (? = '' OR repo = ?) AND (? = '' OR branch = ?)
		 ORDER BY started_at DESC, id DESC
		 LIMIT ?`,
		f.Repo, f.Repo, f.Branch, f.Branch, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	runs := []Run{}
	for rows.Next() {
		var r Run
		var started string
		if err := rows.Scan(&r.Repo, &r.RunID, &r.Attempt, &r.BuildID, &r.SessionID, &r.Commit, &r.Branch, &started); err != nil {
			return nil, err
		}
		if r.StartedAt, err = time.Parse(time.RFC3339Nano, started); err != nil {
			return nil, fmt.Errorf("store: bad started_at %q: %w", started, err)
		}
		runs = append(runs, r)
	}
	return runs, rows.Err()
}

// TestHistory returns the recorded results of one test, newest run first.
func (s *SQLite) TestHistory(ctx context.Context, testID string, limit int) ([]HistoryEntry, error) {
	if limit <= 0 {
		limit = 100
	}
	rows, err := s.db.QueryContext(ctx,
		`SELECT r.repo, r.run_id, r.attempt, r.build_id, r.session_id, r.commit_sha, r.branch, r.started_at,
		        t.test_id, t.name, t.suite, t.status, t.duration_sec, t.message
		 FROM test_results t
		 JOIN runs r ON r.id = t.run_pk
		 WHERE t.test_id = ?
		 ORDER BY r.started_at DESC, r.id DESC, t.id DESC
		 LIMIT ?`,
		testID, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	history := []HistoryEntry{}
	for rows.Next() {
		var e HistoryEntry
		var started string
		if err := rows.Scan(
			&e.Run.Repo, &e.Run.RunID, &e.Run.Attempt, &e.Run.BuildID, &e.Run.SessionID,
			&e.Run.Commit, &e.Run.Branch, &started,
			&e.Result.TestID, &e.Result.Name, &e.Result.Suite, &e.Result.Status,
			&e.Result.DurationSec, &e.Result.Message,
		); err != nil {
			return nil, err
		}
		if e.Run.StartedAt, err = time.Parse(time.RFC3339Nano, started); err != nil {
			return nil, fmt.Errorf("store: bad started_at %q: %w", started, err)
		}
		history = append(history, e)
	}
	return history, rows.Err()
}
