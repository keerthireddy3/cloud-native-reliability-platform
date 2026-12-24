# Cloud Native Reliability Platform

A personal DevOps and SRE portfolio lab for a Flask application running on a
single-node Docker Desktop Kubernetes cluster. The project demonstrates
container security, GitOps delivery, Prometheus instrumentation, Grafana
dashboards, alert rules, horizontal autoscaling, load testing, and CI/CD
security scanning.

This repository is a local learning and demonstration environment. It does
not represent a production deployment or a cloud high-availability platform.

## Objectives

- Run a small Flask service under Gunicorn with two workers.
- Build and publish immutable container images to GHCR.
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
flowchart LR
    Dev[Developer] --> Repo[GitHub repository]
    Repo --> CI[GitHub Actions]
    CI --> Image[GHCR image]
    Repo --> Argo[Argo CD]
    Argo --> K8s[Docker Desktop Kubernetes]
    Image --> Deployment[reliability-api Deployment]
    K8s --> Deployment
    Deployment --> Service[reliability-api Service]
    HPA[HorizontalPodAutoscaler] --> Deployment
    MetricsServer[Metrics Server] --> HPA
    Service --> Prometheus[Prometheus]
    ServiceMonitor[ServiceMonitor] --> Prometheus
    KSM[kube-state-metrics] --> Prometheus
    Prometheus --> Grafana[Grafana dashboard]
    Prometheus --> Alertmanager[Alertmanager]
    Prometheus --> Rules[PrometheusRule]
    LoadJob[Load-test Job] --> Service
```

The `k8s` directory is the Argo CD watched path. The load-test Job lives in
`tests`, outside that path, so it is not managed by the application
sync.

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
    └── validation.md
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

The Gunicorn configuration cleans and aggregates the Prometheus multiprocess
directory at startup and marks exited workers dead. The container runs as
UID/GID 10001 and preserves the existing health check.

## Local setup

### Prerequisites

- Docker Desktop with Kubernetes enabled
- `kubectl`
- Helm 3
- Git
- Python 3.15
- Argo CD already installed in the cluster for GitOps synchronization

Confirm the local context:

```bash
kubectl config use-context docker-desktop
kubectl cluster-info
```

### Clone and run the application locally

```bash
git clone https://github.com/keerthireddy3/cloud-native-reliability-platform.git
cd cloud-native-reliability-platform

python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

python -m pip install -r requirements.txt
python -m unittest -v
python app.py
```

The current worktree's `test_app.py` contains no test cases, so the unittest
command currently discovers zero tests. Add or restore tests before relying on
it as functional coverage.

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

The local cluster uses Metrics Server v0.8.0. Docker Desktop kubelet certificates
require a local-only TLS exception:

```bash
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.8.0/components.yaml

kubectl patch deployment metrics-server -n kube-system --type=json \
  -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'

kubectl rollout status deployment/metrics-server -n kube-system
kubectl top nodes
kubectl top pods -n reliability
```

Use `--kubelet-insecure-tls` only in this local lab. Do not apply it to a
production cluster.

### Install the monitoring stack

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update

helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  --version 96.9.5 \
  --namespace monitoring \
  --create-namespace \
  -f monitoring/values.yaml
```

The values file keeps components internal with ClusterIP services, disables
node-exporter and unnecessary control-plane monitoring, disables default alert
rules, and leaves the Grafana admin password chart-generated. Do not hardcode
credentials in repository files.

### Deploy the application and HPA

The Deployment references a pinned GHCR image and an existing
`ghcr-pull-secret` image pull secret. Create that secret outside the repository
using your local credential workflow when required.

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/
kubectl get hpa -n reliability
kubectl get pods -n reliability
```

The `k8s` directory includes the Namespace, Deployment, Service, HPA,
ServiceMonitor, PrometheusRule, and Grafana dashboard ConfigMap. Install the
monitoring chart before applying the monitoring CRs.

### Enable Argo CD GitOps

```bash
kubectl apply -f gitops/application.yaml
kubectl get application reliability-api -n argocd
```

The Application watches `k8s`, enables automated sync and self-healing, and
uses `RespectIgnoreDifferences=true` so HPA replica changes are not reverted.
The ignore rule applies only to the `reliability-api` Deployment
`/spec/replicas`.

### Run the local load test

The load test is intentionally outside the Argo CD watched directory:

```bash
kubectl apply -f tests/load-test-job.yaml
kubectl wait --for=condition=complete job/reliability-api-load-test \
  -n reliability --timeout=200s
kubectl logs job/reliability-api-load-test -n reliability
kubectl delete -f tests/load-test-job.yaml
```

The Job uses 16 concurrent workers, a 150-second generator duration, a
180-second Kubernetes deadline, and a 1 CPU / 128Mi memory limit.

## GitHub Actions CI/CD

The `test` job installs pinned Python dependencies and invokes unittest
discovery.

The `docker-test` job:

1. Builds `reliability-api:ci`.
2. Starts the container and waits for its health check.
3. Validates `/` and `/health`.
4. Runs a report-only Trivy scan for HIGH and CRITICAL vulnerabilities.
5. Uploads `trivy-results.sarif` as a GitHub Actions artifact.
6. Collects container logs on failure.
7. Removes the container.

Trivy uses the official `aquasecurity/trivy-action` pinned to a verified
commit. Report-only mode does not fail the pipeline for findings, but scanner
execution failures are not suppressed.

The `publish-image` job runs only for pushes to `main`. It builds the image,
logs in to GHCR with the workflow-provided `GITHUB_TOKEN`, and publishes both
the immutable SHA tag and the mutable `main` tag.

## Observability

Prometheus discovers the application through `ServiceMonitor`, which selects
the Service label `app: reliability-api`. The scrape endpoint is named port
`http`, path `/metrics`, interval 15 seconds, and timeout 5 seconds.

The Grafana dashboard uses datasource UID `prometheus` and includes:

- Application availability
- Requests per second
- HTTP 4xx and 5xx error rates
- P95 request latency
- Available deployment replicas
- Container CPU utilization
- Container memory utilization

Prometheus rules cover:

- Fewer than two healthy application targets for one minute
- HTTP 5xx error rate above 5% for two minutes
- P95 latency above 500ms for two minutes

The current alert setup is local-only. External alert delivery was not tested.

## HPA behavior

The HPA targets Deployment `reliability-api`:

- Minimum replicas: 2
- Maximum replicas: 3
- CPU target: 50% average utilization
- Scale-down stabilization: 60 seconds

Argo CD ignores only `/spec/replicas` for this Deployment, allowing the HPA to
manage replica count while preserving self-healing for other fields.

## Security considerations

- Container runs as non-root UID/GID 10001.
- Privilege escalation is disabled and Linux capabilities are dropped.
- Kubernetes resource requests and limits are defined.
- Dependencies and the Trivy action are pinned.
- Container vulnerabilities are scanned for HIGH and CRITICAL findings.
- Trivy currently uses report-only mode; findings do not block publishing.
- Grafana credentials are chart-generated rather than committed.
- Repository files contain no credentials or employer information.
- The local Metrics Server TLS exception is intentionally limited to Docker
  Desktop and must not be used in production.

## Operational limitations

- Single-node Docker Desktop cluster with no cloud HA or disaster recovery.
- No persistent Prometheus storage is configured.
- No external alert delivery or paging integration was tested.
- Default alert rules are disabled to avoid irrelevant local-cluster alerts.
- The current `test_app.py` has no test cases in the worktree.
- Trivy is report-only; vulnerability findings require human review.
- The local image pull secret is expected to exist outside the repository.

## Future enhancements

- Restore and expand Flask unit and metrics endpoint tests.
- Add CI manifest validation and Helm template validation.
- Add container image signing and provenance attestations.
- Add vulnerability threshold enforcement after baseline remediation.
- Add persistent monitoring storage and backup/restore procedures.
- Add external alert routing and on-call integration.
- Add policy checks for Kubernetes resources.
- Add multi-node or cloud environments only when production-like requirements
  are intentionally introduced.
