# buddy-build

This is a personal project to learn Build and Deployments tools outside what I use at my job at Microsoft.

## Work tools vs. this project

Tools from my resume, and the closest comparable part of this repo.

| Tool or area at work | Comparable in this project | Notes |
| --- | --- | --- |
| Azure DevOps Pipelines (YAML) | GitHub Actions workflows in `.github/workflows/` | Same YAML pipeline model. Workflows here are not shared templates yet. |
| Azure DevOps repos and PRs | GitHub repos and PRs | Same concepts. Both use pull requests for review and merge. |
| Azure Artifacts (packages and feeds) | GitHub Container Registry (ghcr.io) | Closest match is image storage. No package feeds here. |
| Hosted build agents | `runs-on: ubuntu-latest` (GitHub-hosted runners) | Direct equivalent. |
| MSBuild, .NET, NuGet | Python packaging (`pyproject.toml`, setuptools) and Go modules (`go.mod`, `go.sum`) | Language-native equivalents. No central version management here. |
| Dependency pinning and version updates | `go.sum` and `pyproject.toml` version ranges | No automated update tooling yet. |
| Container builds and image tags | Docker Buildx, `docker/metadata-action` (sha and branch tags) | Closest match to build artifacts. No output comparison. |
| Secure deployment pipelines, per-PR test clusters | Kubernetes manifests in [buddy-build-config](https://github.com/Wanjiru-Ngugi/buddy-build-config), deployed by Argo CD (GitOps) | Argo CD syncs from git with self-heal. No per-PR environments. |
| Flaky-test detection and test telemetry | `flaky-detector` (JUnit XML, three rules) and `results-service` (SQLite history) | Closest match to my job work. Rules: failure rate, same-commit mismatch, retry pass. |
| Test infrastructure (unit, UI, end-to-end) | `pytest`, `go vet`, `go test` in CI | Unit tests only. No UI or end-to-end suites. |
| Pipeline telemetry queries (SQL/KQL) | `GET /runs` and `GET /tests/{name}/history` on `results-service` | Stored in SQLite and read over HTTP, not KQL. |
| Languages: C#, Python, PowerShell, Go | Python (`flaky-detector`), Go (`results-service`) | Python matches my job work. Go is not in my job tools. C# and PowerShell are not used here. |
| YAML, infrastructure as code (IaC) | Workflows, k8s manifests and Argo CD Application in buddy-build-config, `flaky.yaml` config | Same declarative format. Argo CD applies the manifests from git. |
| GitHub Copilot, Claude Code | Claude Code, used for code generation in this repo | Agent-driven dev loops and custom skills are not in this repo yet. |
| Incident alerting and on-call automation | Not used here | |
| Security scanning and compliance reporting | Not used here | No scanners in the workflows. |


