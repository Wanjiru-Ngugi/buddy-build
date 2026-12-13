# results-service

A small Go service that collects test results from CI and stores them in SQLite.
The `flaky-detector` Python tool reads this history to find flaky tests.

## Endpoints

| Endpoint | What it does |
| --- | --- |
| `GET /health` | Liveness check. |
| `GET /version` | Build version (set with `-ldflags "-X main.version=..."`). |
| `POST /results` | Body is JUnit XML. Query parameters: `repo`, `commit`, `run_id` (required); `attempt` (default 1), `branch`, `build_id`, `session_id`, `started_at` (RFC 3339). Posting the same repo, run id and attempt again replaces the earlier copy. |
| `GET /runs` | Stored runs, newest first. Optional `repo`, `branch`, `limit`. |
| `GET /tests/{name}/history` | Results of one test, newest first. Optional `limit` (default 100). Unknown test: 404. Send `/` in a test id as `%2F`. |

A test id is `suite::name`, for example `tests.test_auth.TestLogin::test_login`.

## Run it

```
go run ./cmd/server -addr :8080 -db results.db
curl -X POST --data-binary @report.xml \
  "http://localhost:8080/results?repo=buddy-build&commit=abc123&run_id=1&branch=main"
curl http://localhost:8080/runs
```

## Test it

```
go test ./...
```

## Windows

If `go run` or `go test` fails with "Access is denied" on a `.exe` in a temp folder,
Windows security settings are blocking the programs Go builds. Run the same commands
in WSL instead, with Go installed there (`sudo apt install golang-go`, version 1.22
or newer). Keep the database on the Linux side, for example `-db ~/results.db`,
because SQLite does not work well on files under `/mnt/c`. The server is still
reachable from Windows at `http://localhost:8080`.

## Layout

```
cmd/server/          main: flags, wiring, graceful shutdown
internal/junit/      JUnit XML parsing
internal/store/      Store interface and SQLite implementation
internal/api/        HTTP handlers and routes
```
