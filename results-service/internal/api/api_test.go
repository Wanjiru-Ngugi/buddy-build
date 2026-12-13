package api

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"

	"github.com/Wanjiru-Ngugi/buddy-build/results-service/internal/store"
)

func junitXML(status string) string {
	problem := ""
	if status == "failed" {
		problem = `<failure message="boom"/>`
	}
	return `<testsuites><testsuite name="s">
  <testcase classname="pkg" name="TestA" time="0.1">` + problem + `</testcase>
  <testcase classname="pkg" name="TestB/sub" time="0.1"/>
</testsuite></testsuites>`
}

func newServer(t *testing.T) http.Handler {
	t.Helper()
	s, err := store.OpenSQLite(":memory:")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { s.Close() })
	return New(s, "test-version")
}

func do(h http.Handler, method, target, body string) *httptest.ResponseRecorder {
	req := httptest.NewRequest(method, target, strings.NewReader(body))
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	return rec
}

func post(t *testing.T, h http.Handler, runID, commit, startedAt, status string) {
	t.Helper()
	q := url.Values{"repo": {"r"}, "commit": {commit}, "run_id": {runID}, "branch": {"main"}, "started_at": {startedAt}}
	rec := do(h, "POST", "/results?"+q.Encode(), junitXML(status))
	if rec.Code != http.StatusCreated {
		t.Fatalf("POST /results: %d %s", rec.Code, rec.Body)
	}
}

func TestHealthAndVersion(t *testing.T) {
	h := newServer(t)
	if rec := do(h, "GET", "/health", ""); rec.Code != 200 || !strings.Contains(rec.Body.String(), "ok") {
		t.Errorf("/health: %d %s", rec.Code, rec.Body)
	}
	if rec := do(h, "GET", "/version", ""); rec.Code != 200 || !strings.Contains(rec.Body.String(), "test-version") {
		t.Errorf("/version: %d %s", rec.Code, rec.Body)
	}
}

func TestPostResultsValidation(t *testing.T) {
	h := newServer(t)
	cases := []struct {
		name, target, body string
		want               int
	}{
		{"missing repo", "/results?commit=a&run_id=1", junitXML("passed"), 400},
		{"bad attempt", "/results?repo=r&commit=a&run_id=1&attempt=zero", junitXML("passed"), 400},
		{"bad started_at", "/results?repo=r&commit=a&run_id=1&started_at=yesterday", junitXML("passed"), 400},
		{"not junit", "/results?repo=r&commit=a&run_id=1", "<html/>", 400},
		{"ok", "/results?repo=r&commit=a&run_id=1", junitXML("passed"), 201},
	}
	for _, c := range cases {
		if rec := do(h, "POST", c.target, c.body); rec.Code != c.want {
			t.Errorf("%s: got %d want %d (%s)", c.name, rec.Code, c.want, rec.Body)
		}
	}
}

func TestPostResultsIsIdempotentAndListRuns(t *testing.T) {
	h := newServer(t)
	post(t, h, "1", "aaa", "2026-12-01T10:00:00Z", "passed")
	post(t, h, "1", "aaa", "2026-12-01T10:00:00Z", "passed") // CI retried the upload
	post(t, h, "2", "bbb", "2026-12-01T11:00:00Z", "failed")

	rec := do(h, "GET", "/runs?repo=r", "")
	var runs []store.Run
	if err := json.Unmarshal(rec.Body.Bytes(), &runs); err != nil {
		t.Fatal(err)
	}
	if len(runs) != 2 || runs[0].RunID != "2" {
		t.Fatalf("want 2 runs, newest first, got %+v", runs)
	}
	if rec := do(h, "GET", "/runs?limit=abc", ""); rec.Code != 400 {
		t.Errorf("bad limit: got %d want 400", rec.Code)
	}
}

func TestTestHistory(t *testing.T) {
	h := newServer(t)
	post(t, h, "1", "aaa", "2026-12-01T10:00:00Z", "passed")
	post(t, h, "2", "bbb", "2026-12-01T11:00:00Z", "failed")

	rec := do(h, "GET", "/tests/"+url.PathEscape("pkg::TestA")+"/history", "")
	if rec.Code != http.StatusOK {
		t.Fatalf("want 200, got %d: %s", rec.Code, rec.Body)
	}
	var got []store.HistoryEntry
	if err := json.Unmarshal(rec.Body.Bytes(), &got); err != nil {
		t.Fatal(err)
	}
	if len(got) != 2 || got[0].Run.RunID != "2" || got[0].Result.Status != "failed" {
		t.Errorf("want 2 entries, newest first, got %+v", got)
	}

	// A test id with a slash must be sent as %2F.
	rec = do(h, "GET", "/tests/pkg::TestB%2Fsub/history", "")
	if rec.Code != http.StatusOK {
		t.Errorf("slash in test id: want 200, got %d: %s", rec.Code, rec.Body)
	}

	if rec := do(h, "GET", "/tests/pkg::Nope/history", ""); rec.Code != http.StatusNotFound {
		t.Errorf("unknown test: want 404, got %d", rec.Code)
	}
	if rec := do(h, "GET", "/tests/pkg::TestA/history?limit=0", ""); rec.Code != http.StatusBadRequest {
		t.Errorf("bad limit: want 400, got %d", rec.Code)
	}
	rec = do(h, "GET", "/tests/pkg::TestA/history?limit=1", "")
	got = nil
	json.Unmarshal(rec.Body.Bytes(), &got)
	if len(got) != 1 {
		t.Errorf("limit=1: want 1 entry, got %d", len(got))
	}
}
