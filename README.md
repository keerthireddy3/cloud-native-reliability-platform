# Cloud Native Reliability Platform

A personal DevOps and SRE portfolio lab for a Flask application running on a
single-node Docker Desktop Kubernetes cluster. The project demonstrates
container security, GitOps delivery, Prometheus instrumentation, Grafana
dashboards, alert rules, horizontal autoscaling, load testing, and CI/CD
security scanning.

This repository is a local learning and demonstration environment. It does
not represent a production deployment or a cloud high-availability platform.

## Demonstrated results

| Validation | Observed result |
| --- | --- |
| HPA scaling and peak CPU | Peak HPA CPU utilization reached 198% of configured CPU requests. Under load, the HPA scaled from 2 to 3 replicas, then returned to 2. |
| Corrected local load test | Completed in 2m34s; all 16 workers reported zero request failures |
| GitOps | Argo CD Synced and Healthy |
| Alerting | Synthetic alert fired and recovered in Prometheus |
| Automated tests | 3 tests passed in [CI run #34](https://github.com/keerthireddy3/cloud-native-reliability-platform/actions/runs/51508098055) and the [hardened image PR build](https://github.com/keerthireddy3/cloud-native-reliability-platform/actions/runs/51517387623) |
| Dashboard queries | All 8 revised PromQL expressions returned success and data against the live local Prometheus API |
| Container security | Three setuptools vulnerability occurrences removed from the hardened CI image; 53 high OS-package occurrences remain in the verified report |
| Git history scan | Gitleaks scanned 22 commits in the fetched local refs and reported no leaks; re-scan final refs before publication |

See the [validation report](docs/validation.md) for test scope, observed results,
security findings, and limitations, and the [incident runbook](docs/incident-runbook.md)
for operational troubleshooting.

### Observability evidence

![Grafana Reliability API dashboard with three available deployment replicas during a local health-endpoint load test](docs/screenshots/grafana-hpa-scale-up.png)

*Original lab capture: the HPA scaled the application to three available
replicas while synthetic health-endpoint traffic increased. This screenshot
predates the dashboard query and label corrections; it is not a production
throughput benchmark.*

The [alert evaluation and recovery screenshots](docs/validation.md#synthetic-alert-validation)
show the synthetic demo rule firing and subsequently becoming inactive.
The screenshot evidence is historical; the revised queries have separately
passed live Prometheus API validation.

## Objectives

- Run a small Flask service under Gunicorn with two workers.
- Build, scan, and publish commit-tagged container images to GHCR.
- Deploy Kubernetes resources through Argo CD GitOps.
- Observe application and Kubernetes metrics with Prometheus and Grafana.
- Exercise CPU-based horizontal pod autoscaling on a local cluster.
- Validate alert rules and operational recovery procedures.
- Add report-only container vulnerability scanning to CI.

## Technology stack

| Area | Technology |
| --- | --- |
| Application | Python 3.15, Flask |
| Application server | Gunicorn, two workers |
| Metrics | prometheus-client, Prometheus multiprocess aggregation |
| Container | Docker, non-root user UID 10001 |
| Registry | GitHub Container Registry |
| CI/CD | GitHub Actions |
| Kubernetes | Docker Desktop Kubernetes, `docker-desktop` context |
| GitOps | Argo CD |
| Monitoring | kube-prometheus-stack 96.9.5, Prometheus, Grafana, Alertmanager, kube-state-metrics |
| Autoscaling | Kubernetes HPA v2 and Metrics Server v0.8.0 |
| Security scanning | Trivy action, report-only SARIF |

## Architecture

```mermaid
flowchart TB
    subgraph CICD["CI/CD and container registry"]
        direction LR
        Dev["Developer"] -->|Push or pull request| Repo["GitHub repository"]
        Repo -->|Triggers workflow| CI["GitHub Actions: tests, Docker, Trivy"]
        CI -->|Publishes on main only| Image["GHCR image registry"]
    end

    subgraph GITOPS["GitOps"]
        Argo["Argo CD Application"]
    end

    subgraph APP["Docker Desktop Kubernetes: application and autoscaling"]
        direction LR
        LoadJob["Manual load-test Job"] -->|HTTP /health| Service["ClusterIP Service"]
        Service -->|Routes HTTP to pods| Deployment["reliability-api Deployment: Flask / Gunicorn"]
        MetricsServer["Metrics Server"] -->|Pod CPU resource metrics| HPA["HPA: 2-3 replicas, CPU target 50%"]
        HPA -->|Adjusts desired replicas| Deployment
    end

    subgraph OBS["Docker Desktop Kubernetes: observability"]
        direction LR
        ServiceMonitor["ServiceMonitor"] -->|Scrape configuration| Prometheus["Prometheus"]
        KSM["kube-state-metrics"] -->|Kubernetes object metrics| Prometheus
        Rules["PrometheusRule"] -->|Alert rule configuration| Prometheus
        Prometheus -->|PromQL query results| Grafana["Grafana dashboard"]
        Prometheus -->|Alert events| Alertmanager["Alertmanager"]
    end

    Repo -->|Desired manifests from main:k8s| Argo
    Argo -->|Reconciles application manifests| Deployment
    Image -->|Referenced image pulled for pods| Deployment
    Deployment -->|Application /metrics via discovered endpoints| Prometheus
```

**Ownership and data flow:** GitHub Actions tests, builds and scans the
candidate image; only pushes to `main` publish images to GHCR. Kubernetes
pulls the image explicitly referenced in the Deployment manifest. Argo CD
runs in the local cluster and reconciles the resources declared in
`main:k8s`, including the Deployment, Service, HPA, ServiceMonitor,
PrometheusRule and Grafana dashboard ConfigMap. The monitoring stack
itself is installed separately with Helm.

The ServiceMonitor selects the application's labeled Service and configures
Prometheus to scrape the discovered pod endpoints. Prometheus evaluates the
PrometheusRule expressions, serves queries to Grafana and sends alerts to
Alertmanager. The load-test Job is manually run from `tests`, outside the
Argo CD watched path. The HPA manages replica count independently of Argo CD.

## Repository structure

```text
.
├── app.py                     # Flask application and Prometheus instrumentation
├── gunicorn.conf.py           # Gunicorn multiprocess lifecycle hooks
├── Dockerfile                 # Non-root, two-worker container image
├── requirements.txt           # Pinned Python dependencies
├── test_app.py                # unittest entry point
├── .github/workflows/ci.yml   # Test, container validation, Trivy, publish
├── gitops/application.yaml    # Argo CD Application
├── k8s/
│   ├── namespace.yaml
│   ├── deployment.yaml
│   ├── service.yaml
│   ├── hpa.yaml
│   ├── servicemonitor.yaml
│   ├── prometheusrule.yaml
│   └── grafana-dashboard.yaml
├── monitoring/values.yaml     # kube-prometheus-stack Helm values
├── tests/load-test-job.yaml   # Bounded local load generator
└── docs/
    ├── incident-runbook.md
    ├── validation.md
    └── screenshots/          # Original Grafana and Prometheus lab evidence
```

## Application behavior

The Flask service exposes:

- `GET /` - application response
- `GET /health` - Kubernetes health endpoint
- `GET /metrics` - Prometheus text metrics

Application metrics include:

- `http_requests_total{method,endpoint,status}`
- `http_request_duration_seconds` histogram
- `http_errors_total{method,endpoint,status}`

The Gunicorn startup hook cleans the Prometheus multiprocess directory
and its worker-exit hook marks exited workers dead. The Prometheus client
aggregates worker metrics when `/metrics` is scraped. The container runs
as UID/GID 10001 and retains its HTTP health check.

## Local setup

### Prerequisites

- Docker Desktop with Kubernetes enabled
- `kubectl`
- Helm (the lab used Helm 4.3.3)
- Git
- Python 3.15
- Argo CD CLI (optional; the lab used Argo CD v3.6.7)

Confirm the local context:

```bash
kubectl --context docker-desktop cluster-info
```

### Clone and run the application locally

```bash
git clone https://github.com/keerthireddy3/cloud-native-reliability-platform.git
cd cloud-native-reliability-platform

python -m venv .venv
# Git Bash on Windows:
source .venv/Scripts/activate
# macOS/Linux: source .venv/bin/activate
# PowerShell: .\.venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt
python -m unittest -v
python app.py
```

The repository includes three unit tests covering `/`, `/health`, and
`/metrics` (including the 404 error counter). CI run #34 passed all three.
Stop the local Flask process before binding the same port for the container.

Build and run the container:

```bash
docker build -t reliability-api:local .
docker run --rm -d --name reliability-api-local \
  -p 127.0.0.1:5000:5000 reliability-api:local

curl -fsS http://127.0.0.1:5000/health
curl -fsS http://127.0.0.1:5000/metrics
docker rm -f reliability-api-local
```

### Install Metrics Server for HPA

Install Metrics Server v0.8.0 and inspect readiness:

```bash
kubectl --context docker-desktop apply -f https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.8.0/components.yaml
kubectl --context docker-desktop -n kube-system rollout status deployment/metrics-server --timeout=120s
kubectl --context docker-desktop top nodes
```

Only if the rollout fails with the lab's kubelet certificate/IP SAN error,
inspect the logs and existing container args. If the insecure flag is absent,
apply the following **local-only** workaround in Git Bash on Windows (omit
`MSYS_NO_PATHCONV=1` on macOS/Linux):

```bash
kubectl --context docker-desktop -n kube-system logs deployment/metrics-server --tail=30
kubectl --context docker-desktop -n kube-system get deployment metrics-server -o jsonpath='{.spec.template.spec.containers[0].args}'
MSYS_NO_PATHCONV=1 kubectl --context docker-desktop -n kube-system patch deployment metrics-server --type=json \
  -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
kubectl --context docker-desktop -n kube-system rollout status deployment/metrics-server --timeout=120s
kubectl --context docker-desktop top nodes
```

Do not append a duplicate flag or use this workaround outside Docker Desktop.
A production cluster should use trusted kubelet serving certificates.

### Install the monitoring stack

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  --version 96.9.5 \
  --kube-context docker-desktop \
  --namespace monitoring \
  --create-namespace \
  -f monitoring/values.yaml
```

The values file keeps components internal with ClusterIP services, disables
node-exporter and unnecessary control-plane monitoring, disables default alert
rules, and leaves the Grafana admin password chart-generated. Do not hardcode
credentials in repository files.

### Bootstrap the namespace and registry access

```bash
kubectl --context docker-desktop apply -f k8s/namespace.yaml
```

The Deployment references a commit-tagged GHCR image and an existing
`ghcr-pull-secret` in namespace `reliability`. If GHCR access is restricted,
create the secret using a personal read-only package token (classic PAT with
`read:packages`, subject to package access), not a publishing token. For
example, run the following interactively in Git Bash; the token is prompted
without echo and is not stored in the repository or shell history:

```bash
read -r -p "GitHub username: " GHCR_USER
read -r -s -p "GHCR read token: " GHCR_TOKEN
printf '\n'
kubectl --context docker-desktop -n reliability create secret docker-registry ghcr-pull-secret \
  --docker-server=ghcr.io --docker-username="$GHCR_USER" --docker-password="$GHCR_TOKEN"
unset GHCR_TOKEN GHCR_USER
```

Run only if the secret is absent. As with CLI arguments generally, credentials
may be briefly visible to local processes; use a trusted personal machine.
If the package is public, authentication may not be needed. Do not export
secret YAML or paste tokens into GitHub, screenshots, or logs.

### Bootstrap Argo CD and deploy through GitOps (recommended)

If Argo CD is not installed, install the version used in the lab:

```bash
kubectl --context docker-desktop create namespace argocd
kubectl --context docker-desktop apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.7/manifests/install.yaml
kubectl --context docker-desktop -n argocd rollout status deployment/argocd-server --timeout=180s
kubectl --context docker-desktop -n argocd port-forward --address 127.0.0.1 svc/argocd-server 8082:443
```

Open https://127.0.0.1:8082. Log in with the initial admin password obtained
locally using `argocd admin initial-password -n argocd` (with the CLI installed).
Change the initial password and keep credentials private. For a private
repository, connect the repository in Argo CD Settings → Repositories using
read-only repository credentials scoped to this personal repository; do not
commit repository secrets. Stop the port-forward when finished.

In a separate terminal, after the monitoring chart and registry access are
ready:

```bash
kubectl --context docker-desktop apply -f gitops/application.yaml
kubectl --context docker-desktop get application reliability-api -n argocd
kubectl --context docker-desktop -n reliability get deployment,hpa,pods
```

The Application watches `main:k8s` (not feature branches), enables automated
sync and self-healing, and uses `RespectIgnoreDifferences=true` so HPA replica
changes are not reverted. Automatic pruning is disabled. The ignore rule
applies only to the `reliability-api` Deployment `/spec/replicas`. The Helm
monitoring stack is separately managed; the Argo CD Application manifest is
outside its watched directory and must be bootstrapped explicitly.

Alternatively, for a local **non-GitOps** test (without an active Argo CD
Application), run `kubectl --context docker-desktop apply -f k8s/` after
installing the monitoring chart and creating any required registry secret.
Choose one ownership model; avoid manual edits to Argo CD-managed resources.

### View the running system

Run each port-forward in its own terminal. These services are local only:

| Interface | Command | Local URL |
| --- | --- | --- |
| REST API | `kubectl --context docker-desktop -n reliability port-forward --address 127.0.0.1 svc/reliability-api 8081:80` | http://127.0.0.1:8081/health |
| Grafana | `kubectl --context docker-desktop -n monitoring port-forward --address 127.0.0.1 svc/monitoring-grafana 3000:80` | http://127.0.0.1:3000 |
| Prometheus | `kubectl --context docker-desktop -n monitoring port-forward --address 127.0.0.1 svc/monitoring-kube-prometheus-prometheus 9090:9090` | http://127.0.0.1:9090/alerts |
| Argo CD | `kubectl --context docker-desktop -n argocd port-forward --address 127.0.0.1 svc/argocd-server 8082:443` | https://127.0.0.1:8082 |

In Grafana, use the chart-generated admin credentials retrieved locally and
open **Dashboards → Reliability API**. Keep all port-forwards bound to
loopback. Do not expose administration UIs or credentials publicly.

### Run the local load test

The load test is intentionally outside the Argo CD watched directory:

```bash
kubectl --context docker-desktop apply -f tests/load-test-job.yaml
kubectl --context docker-desktop wait --for=condition=complete job/reliability-api-load-test \
  -n reliability --timeout=200s
kubectl --context docker-desktop logs job/reliability-api-load-test -n reliability
kubectl --context docker-desktop delete -f tests/load-test-job.yaml
```

The Job uses 16 concurrent workers, a 150-second generator duration, a
180-second Kubernetes deadline, and a 1 CPU / 128Mi memory limit. It drives
`/health` in the personal cluster only. A completed Job is not proof that every
request succeeded; inspect all 16 worker failure counts.

## GitHub Actions CI/CD

The `test` job installs pinned Python dependencies and invokes unittest
discovery.

The `docker-test` job:

1. Builds `reliability-api:ci`.
2. Starts the container and waits for its health check.
3. Validates `/` and `/health`.
4. Runs a report-only Trivy scan for HIGH and CRITICAL vulnerabilities.
5. Uploads `trivy-results.sarif` as a GitHub Actions artifact (SARIF contains all reported severities).
6. Collects container logs on failure.
7. Removes the container.

Trivy uses the official `aquasecurity/trivy-action` pinned to a verified
commit. Report-only mode does not fail the pipeline for findings, but scanner
execution failures are not suppressed.

The `publish-image` job runs only for pushes to `main`. It builds the image,
logs in to GHCR with the workflow-provided `GITHUB_TOKEN`, and publishes both
the commit-specific `sha-<commit>` tag and the moving `main` tag. SHA tags are
not intrinsically immutable; a registry digest is the immutable identifier.
The publishing job rebuilds the image rather than promoting the exact scanned
CI image. The deployed image is explicitly referenced in the Deployment; a
new CI build does not automatically change that reference.

## Observability

Prometheus discovers the application through `ServiceMonitor`, which selects
the Service label `app: reliability-api`. The scrape endpoint is named port
`http`, path `/metrics`, interval of 15 seconds, and timeout of 5 seconds.

The Grafana dashboard uses datasource UID `prometheus` and includes:

- Healthy Prometheus targets (count, not uptime percentage)
- Requests per second by route, including health probes and metrics scrapes
- HTTP 4xx and 5xx error percentages per route (no value for zero traffic)
- P95 request latency by route (milliseconds)
- Available deployment replicas
- CPU utilization as a percentage of container CPU requests
- Memory working set as a percentage of container memory requests

CPU utilization can exceed 100% of requests, which is expected. The dashboard
and alert queries include health and metrics traffic; they do not measure a
customer-facing availability SLO.

Prometheus rules cover:

- Fewer than two healthy application targets for one minute
- HTTP 5xx error rate above 5% for two minutes
- P95 latency above 500ms for two minutes

The current alert setup is local-only. External alert delivery was not tested.

## HPA behavior

The HPA targets Deployment `reliability-api`:

- Minimum replicas: 2
- Maximum replicas: 3
- CPU target: 50% average utilization relative to requests
- Container CPU request: 100m; limit: 500m
- Scale-down stabilization: 60 seconds

The observed peak of 198% is normalized to configured CPU requests,
equivalent to approximately 198m average CPU usage per pod at the
100m request. It is not host CPU utilization or a percentage of the
container CPU limit.

Argo CD ignores only `/spec/replicas` for this Deployment, allowing the HPA to
manage replica count while preserving self-healing for other fields.

## Security considerations

- Container runs as non-root UID/GID 10001.
- Privilege escalation is disabled and Linux capabilities are dropped.
- Kubernetes resource requests and limits are defined.
- Dependencies and the Trivy action are pinned.
- The hardened CI image checks dependency consistency and removes build-only
  pip after dependency installation; setuptools is pinned to 84.1.0.
- The image scan requests HIGH and CRITICAL findings; the verified SARIF
  report includes all severities.
- The [validation report](docs/validation.md#security-validation) records
  the original vulnerability baseline, verified targeted remediation, and
  residual OS-package findings.
- Trivy currently uses report-only mode; findings do not block publishing.
- Grafana credentials are chart-generated rather than committed.
- Credentials and employer information must not be committed. A redacted
  Gitleaks scan of the local refs reported no leaks across 22 scanned
  commits. This is not a guarantee; repeat the scan of final refs and
  complete a privacy review before changing visibility.
- The local Metrics Server TLS exception is intentionally limited to Docker
  Desktop and must not be used in production.

## Operational limitations

- Single-node Docker Desktop cluster with no cloud HA or disaster recovery.
- No persistent Prometheus storage is configured.
- No external alert delivery or paging integration was tested.
- Default alert rules are disabled to avoid irrelevant local-cluster alerts.
- The test suite covers three API/metrics behaviors; it is not comprehensive.
- Trivy is report-only; vulnerability findings require human review.
- The local image pull secret is expected to exist outside the repository.

## Future enhancements

- Expand Flask unit and container metrics integration tests.
- Build once and promote the exact scanned image digest.
- Add CI manifest validation and Helm template validation.
- Add container image signing and provenance attestations.
- Add vulnerability threshold enforcement after baseline remediation.
- Add persistent monitoring storage and backup/restore procedures.
- Add external alert routing and on-call integration.
- Add policy checks for Kubernetes resources.
- Add multi-node or cloud environments only when production-like requirements
  are intentionally introduced.
