# Validation Results

This document records verified behavior from the personal single-node Docker
Desktop Kubernetes lab. It does not represent production deployment or cloud
HA.

## HPA load test

The local load test exercised the `reliability-api` HPA with:

- Minimum replicas: 2
- Maximum replicas: 3
- CPU target: 50% average utilization relative to requests
- Container CPU request: 100m; limit: 500m
- Scale-down stabilization: 60 seconds

The initial load generator was stopped by the Job's active deadline, but
the HPA successfully scaled up and down during this exercise.

**Peak HPA CPU utilization reached 198% of configured CPU requests. Under
load, the HPA scaled from 2 to 3 replicas, then returned to 2.**

With a 100m request per pod, the observed utilization corresponds to
approximately 198m of average CPU usage per pod. It is not a percentage
of host CPU usage or the container CPU limit.

In a separate run, the corrected load generator:

- Ran for 150 seconds
- Completed in 2 minutes 34 seconds
- Used 16 concurrent workers
- Reported zero failures from all 16 workers
- Stayed within the 180-second Kubernetes active deadline

The original generator ran until Kubernetes terminated the Job on deadline.
The corrected generator exits cleanly before the deadline and reports each
worker's failure count. The Job drove the `/health` endpoint, not a
representative production workload. Completion alone is not a request-success
assertion; all 16 worker summaries were inspected in the corrected run.

![Original Grafana dashboard showing three available deployment replicas](screenshots/grafana-hpa-scale-up.png)

*Original Grafana capture: three available replicas under local synthetic
health-endpoint load. The dashboard predates the query/label corrections
and includes health and metrics traffic. No production throughput or SLO
is inferred from this screenshot.*

## Prometheus health

Prometheus reported two healthy `reliability-api` application targets.

The application metrics and labels were inspected directly:

- `http_requests_total`
- `http_request_duration_seconds_bucket`
- `up{job="reliability-api"}`
- `kube_deployment_status_replicas_available`
- Container CPU and memory metrics

The exported application route label `endpoint` collides with the
ServiceMonitor target label `endpoint`. Under the default scrape label
handling, Prometheus renames the exported route label to
`exported_endpoint`. The dashboard uses `exported_endpoint` for
route-level queries; the application alert rules aggregate across routes.

## Synthetic alert validation

The alert expressions were tested against live Prometheus metrics. A synthetic
alert condition was then triggered and verified to:

1. Enter the firing state.
2. Recover when the triggering condition was removed.

**Synthetic alert firing**

![Prometheus demo alert in the firing state](screenshots/prometheus-demo-alert-firing.png)

**Synthetic alert recovery**

![Prometheus demo alert returned to the inactive state](screenshots/prometheus-demo-alert-recovered.png)

The original screenshots show the synthetic demo rule firing and then inactive,
while the three application alert rules remained inactive. This validated
alert evaluation and recovery behavior only. External alert delivery,
paging, and notification integrations were not tested.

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

## Manifest and dashboard query validation

During the original lab, changed Kubernetes manifests were validated with
server-side dry-run against the `docker-desktop` context.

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
On Dec 23, 2026, the eight revised dashboard PromQL expressions were
evaluated directly through the local Prometheus HTTP API against the
existing Docker Desktop deployment. Each returned `success` and at least
one time series:

| Query | Returned series |
| --- | ---: |
| Healthy Prometheus targets | 1 |
| Requests per second by route | 4 |
| HTTP 4xx error rate by route | 2 |
| HTTP 5xx error rate by route | 2 |
| P95 request latency by route | 4 |
| Available deployment replicas | 1 |
| CPU utilization (% of requests) | 1 |
| Memory working set (% of requests) | 1 |

These are **series counts**, not metric values. This verifies query
execution against live lab data; it does not establish behavior under
every failure/no-traffic condition. The revised Grafana ConfigMap was
not deployed in this read-only validation; visual verification after
a separately approved deployment remains pending.

## Automated CI validation

[CI run #34](https://github.com/keerthireddy3/cloud-native-reliability-platform/actions/runs/51508098055)
on main commit `957866aaa2da95f7468d1bd7005242e53855ab0a` passed three
unit tests (`test_home`, `test_health`, `test_metrics`), Docker build and
health/endpoint validation, the Trivy scan/report upload, and GHCR publishing.
The [hardened image PR build](https://github.com/keerthireddy3/cloud-native-reliability-platform/actions/runs/51517387623)
passed the same checks; publishing was skipped as intended. The tests provide
basic API and instrumentation coverage, not a production reliability guarantee.

## Security validation

The CI workflow uses the official Trivy action pinned to a verified commit.
It requests HIGH and CRITICAL vulnerabilities for the built CI image and uploads a
SARIF report as a GitHub Actions artifact. Trivy's SARIF output includes all
severities in the observed run.

Trivy is report-only in the current pipeline:

- Vulnerability findings do not fail the pipeline.
- Scanner execution failures are not suppressed.

This is a baseline reporting mode, not a vulnerability-blocking policy.

### Original scan baseline

The SARIF artifact from CI run #34 contained 217 vulnerability occurrences
(not 217 distinct CVEs):

| Severity | Occurrences |
| --- | ---: |
| Critical | 0 |
| High | 54 |
| Medium | 72 |
| Low | 69 |
| Unknown | 22 |

Of the 54 high occurrences, 53 were OS-package findings for which this report
listed no fixed version. The remaining high finding was setuptools 70.3.0
(CVE-2025-47273; fixed in 78.1.1). The same package had medium and low findings
with fixed versions 83.0.0 and 84.1.0 respectively.

### Verified targeted remediation

An initial setuptools 84.1.0 pin passed CI but did not remove Trivy's
setuptools 70.3.0 findings. Independent local image and final-root-filesystem
scans reproduced the discrepancy. Local package inspection confirmed
setuptools 84.1.0; a search identified the old version in pip's
`_vendor/bom.cdx.json` and `_vendor/vendor.txt`. Rather than deleting
scanner metadata or suppressing findings, the Dockerfile was changed to
install pinned dependencies, check their consistency, and uninstall the
build-only pip package (including its bundled dependencies) from the final
runtime filesystem.

[PR CI run 51517387623](https://github.com/keerthireddy3/cloud-native-reliability-platform/actions/runs/51517387623)
on commit `89a6f3093cc2a75560bf85465b67b8e5d3205226` succeeded. The build
installed setuptools 84.1.0, reported no broken requirements, and uninstalled
pip 26.3. Three unit tests, Docker build, health and API checks, and Trivy
artifact upload all passed. Publishing was skipped because the run was
for a pull request.

| Severity | Original scan | Hardened CI image |
| --- | ---: | ---: |
| Critical | 0 | 0 |
| High | 54 | 53 |
| Medium | 72 | 71 |
| Low | 69 | 68 |
| Unknown | 22 | 22 |
| Total occurrences | 217 | 214 |

The new SARIF contained no setuptools findings and no reported fixed
versions for the remaining findings. This verifies removal of the three
reported setuptools occurrences from the scanned candidate image, not
elimination of all vulnerabilities. The 53 remaining high OS-package
occurrences require ongoing base-image review; "no fixed version" in the
report does not prove the packages are safe or unfixable forever. Application
dependencies must be installed at build time; pip is intentionally unavailable
in the running container.

The scanned CI image is not proof of the vulnerability status of the
older image explicitly referenced by `k8s/deployment.yaml`. The publish job
rebuilds its image; exact digest promotion is a future improvement.

### Before public sharing

On Dec 23, 2026, Gitleaks v8.24.2 ran on the personal clone with
`--log-opts="--all"`, redaction enabled, the repository mounted read-only,
and container network access disabled. The scan reported **22 commits
scanned**, approximately 69.22 KB, and **no leaks found**. This is a
scanner result for the local refs at that time, not a guarantee that
the repository contains no secrets.

Repeat the redacted scan after subsequent commits and before publication.
For a locally installed Gitleaks CLI:

```bash
gitleaks git . --redact --no-banner --log-opts="--all"
```

Review results privately, revoke and rotate any exposed secret, and
remediate history as needed before changing visibility.
Review screenshots for personal details and credentials, and confirm image
package access separately from repository visibility. Keep the repository
private until these checks are complete.

## Known limitations

- The environment is a personal, single-node Docker Desktop lab.
- No cloud HA, multi-node resilience, or production SLA is claimed.
- Prometheus storage is not persistent.
- External alert delivery was not tested.
- Three application tests passed in CI; broader behavior and live dashboard
  query validation remain outside that test suite.
- Trivy findings are report-only until a remediation and enforcement policy is
  established.
