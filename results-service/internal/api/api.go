// Package api holds the HTTP handlers of the results service.
package api

import (
	"encoding/json"
	"errors"
	"net/http"
	"strconv"
	"time"

	"github.com/Wanjiru-Ngugi/buddy-build/results-service/internal/junit"
	"github.com/Wanjiru-Ngugi/buddy-build/results-service/internal/store"
)

// maxBodyBytes caps the size of an uploaded JUnit file.
const maxBodyBytes = 10 << 20

// API wires the store to HTTP routes.
type API struct {
	store   store.Store
	version string
}

// New returns the service's HTTP handler.
func New(s store.Store, version string) http.Handler {
	a := &API{store: s, version: version}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", a.health)
	mux.HandleFunc("GET /version", a.versionInfo)
	mux.HandleFunc("POST /results", a.postResults)
	mux.HandleFunc("GET /runs", a.listRuns)
	mux.HandleFunc("GET /tests/{name}/history", a.testHistory)
	return mux
}

func (a *API) health(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
}

func (a *API) versionInfo(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{"version": a.version})
}

// postResults accepts a JUnit XML body. Run details come from query parameters:
//
//	repo, commit, run_id           required
//	attempt (default 1), branch, build_id, session_id, started_at (RFC 3339, default now)
func (a *API) postResults(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query()
	run := store.Run{
		Repo:      q.Get("repo"),
		Commit:    q.Get("commit"),
		RunID:     q.Get("run_id"),
		Branch:    q.Get("branch"),
		BuildID:   q.Get("build_id"),
		SessionID: q.Get("session_id"),
		Attempt:   1,
		StartedAt: time.Now().UTC(),
	}
	for name, v := range map[string]string{"repo": run.Repo, "commit": run.Commit, "run_id": run.RunID} {
		if v == "" {
			writeError(w, http.StatusBadRequest, "missing query parameter: "+name)
			return
		}
	}
	if s := q.Get("attempt"); s != "" {
		n, err := strconv.Atoi(s)
		if err != nil || n < 1 {
			writeError(w, http.StatusBadRequest, "attempt must be a whole number of 1 or more")
			return
		}
		run.Attempt = n
	}
	if s := q.Get("started_at"); s != "" {
		t, err := time.Parse(time.RFC3339, s)
		if err != nil {
			writeError(w, http.StatusBadRequest, "started_at must be RFC 3339, for example 2026-12-12T10:00:00Z")
			return
		}
		run.StartedAt = t.UTC()
	}

	r.Body = http.MaxBytesReader(w, r.Body, maxBodyBytes)
	cases, err := junit.Parse(r.Body)
	if err != nil {
		var tooBig *http.MaxBytesError
		if errors.As(err, &tooBig) {
			writeError(w, http.StatusRequestEntityTooLarge, "request body too large")
			return
		}
		writeError(w, http.StatusBadRequest, err.Error())
		return
	}

	results := make([]store.TestResult, 0, len(cases))
	for _, c := range cases {
		results = append(results, store.TestResult{
			TestID: c.TestID, Name: c.Name, Suite: c.Suite,
			Status: c.Status, DurationSec: c.DurationSec, Message: c.Message,
		})
	}
	if err := a.store.SaveRun(r.Context(), run, results); err != nil {
		writeError(w, http.StatusInternalServerError, "could not save results")
		return
	}
	writeJSON(w, http.StatusCreated, map[string]any{
		"run_id": run.RunID, "attempt": run.Attempt, "tests": len(results),
	})
}

// listRuns returns stored runs, newest first. Optional query parameters:
// repo, branch, limit.
func (a *API) listRuns(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query()
	f := store.RunFilter{Repo: q.Get("repo"), Branch: q.Get("branch")}
	if s := q.Get("limit"); s != "" {
		n, err := strconv.Atoi(s)
		if err != nil || n < 1 {
			writeError(w, http.StatusBadRequest, "limit must be a whole number of 1 or more")
			return
		}
		f.Limit = n
	}
	runs, err := a.store.ListRuns(r.Context(), f)
	if err != nil {
		writeError(w, http.StatusInternalServerError, "could not list runs")
		return
	}
	writeJSON(w, http.StatusOK, runs)
}

// testHistory returns the recorded results of one test, newest first. The test
// id is the {name} path segment ("pkg::TestLogin/valid" must be sent with %2F for
// the slash). Optional query parameter: limit (default 100). Unknown tests get 404.
func (a *API) testHistory(w http.ResponseWriter, r *http.Request) {
	limit := 100
	if s := r.URL.Query().Get("limit"); s != "" {
		n, err := strconv.Atoi(s)
		if err != nil || n < 1 {
			writeError(w, http.StatusBadRequest, "limit must be a whole number of 1 or more")
			return
		}
		limit = n
	}
	history, err := a.store.TestHistory(r.Context(), r.PathValue("name"), limit)
	if err != nil {
		writeError(w, http.StatusInternalServerError, "could not read test history")
		return
	}
	if len(history) == 0 {
		writeError(w, http.StatusNotFound, "no results recorded for this test")
		return
	}
	writeJSON(w, http.StatusOK, history)
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(v)
}

func writeError(w http.ResponseWriter, status int, msg string) {
	writeJSON(w, status, map[string]string{"error": msg})
}
