# Validation Results

This document records verified behavior from the personal single-node Docker
Desktop Kubernetes lab. It does not represent production deployment or cloud
HA.

## HPA load test

The local load test exercised the `reliability-api` HPA with:

- Minimum replicas: 2
- Maximum replicas: 3
- CPU target: 50% of requests
- Scale-down stabilization: 60 seconds

Verified sequence:

```text
HPA replicas: 2 -> 3 -> 2
```

Peak observed HPA CPU utilization was:

```text
198% of requests
```

The corrected load generator:

- Ran for 150 seconds
- Completed in 2 minutes 34 seconds
- Used 16 concurrent workers
- Reported zero failures from all 16 workers
- Stayed within the 180-second Kubernetes active deadline

The original generator ran indefinitely and was terminated by the Kubernetes
deadline. The corrected generator exits cleanly before the deadline and reports
each worker's failure count.

## Prometheus health

Prometheus reported two healthy `reliability-api` application targets.

The application metrics and labels were inspected directly:

- `http_requests_total`
- `http_request_duration_seconds_bucket`
- `up{job="reliability-api"}`
- `kube_deployment_status_replicas_available`
- Container CPU and memory metrics

The application route label is `exported_endpoint`; Prometheus reserves
`endpoint` for the ServiceMonitor port. Dashboard and alert queries use
`exported_endpoint` where route-level labels are required.

## Synthetic alert validation

The alert expressions were tested against live Prometheus metrics. A synthetic
alert condition was then triggered and verified to:

1. Enter the firing state.
2. Recover when the triggering condition was removed.

This validated alert evaluation and recovery behavior only. External alert
delivery, paging, and notification integrations were not tested.

## Argo CD

The `reliability-api` Argo CD Application was verified as:

```text
Synced
Healthy
```

The Application preserves automated synchronization and self-healing. It
ignores only the `reliability-api` Deployment `/spec/replicas` field and uses
`RespectIgnoreDifferences=true`, allowing HPA replica changes without
self-healing reverting them.

## Manifest validation

Changed Kubernetes manifests were validated with server-side dry-run against
the `docker-desktop` context.

Representative validation:

```bash
kubectl --context docker-desktop apply --dry-run=server \
  -f k8s/hpa.yaml \
  -f tests/load-test-job.yaml
```

The HPA and Job were accepted by the server. The load-test Job was also
validated with a temporary name because Kubernetes rejects updates to an
existing Job's immutable pod template.

YAML parsing and embedded Grafana dashboard JSON parsing were verified.
Prometheus API queries for the dashboard and alert expressions were accepted.

## Security validation

The CI workflow uses the official Trivy action pinned to a verified commit.
It scans the built image for HIGH and CRITICAL vulnerabilities and uploads a
SARIF report as a GitHub Actions artifact.

Trivy is report-only in the current pipeline:

- Vulnerability findings do not fail the pipeline.
- Scanner execution failures are not suppressed.

This is a baseline reporting mode, not a vulnerability-blocking policy.

## Known limitations

- The environment is a personal, single-node Docker Desktop lab.
- No cloud HA, multi-node resilience, or production SLA is claimed.
- Prometheus storage is not persistent.
- External alert delivery was not tested.
- The current worktree's `test_app.py` contains no test cases.
- Trivy findings are report-only until a remediation and enforcement policy is
  established.
