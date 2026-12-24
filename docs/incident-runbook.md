# Reliability API Incident Runbook

This runbook is for the personal single-node Docker Desktop lab. It uses
targeted commands and does not assume cloud HA or external alert delivery.
Before issuing any mutating command, confirm `kubectl config current-context`
returns `docker-desktop`. Never run the recovery commands against another cluster.

## Pod failure and recovery

### Investigate

```bash
kubectl get pods -n reliability -l app=reliability-api
kubectl describe pod <pod-name> -n reliability
kubectl logs <pod-name> -n reliability --all-containers
kubectl get events -n reliability --sort-by=.lastTimestamp
```

Check readiness and liveness:

```bash
kubectl get deployment reliability-api -n reliability
kubectl rollout status deployment/reliability-api -n reliability
kubectl get endpoints reliability-api -n reliability
```

### Recover

For a failed pod, delete only the affected pod so the Deployment creates a
replacement:

```bash
kubectl delete pod <pod-name> -n reliability
kubectl rollout status deployment/reliability-api -n reliability
```

For a stuck or unhealthy application rollout:

```bash
kubectl rollout restart deployment/reliability-api -n reliability
kubectl rollout status deployment/reliability-api -n reliability
```

If Argo CD manages the application, verify that the restart does not introduce
unexpected drift. Prefer a repository change when recovery requires a
Deployment specification update.

## GitOps drift detection and reconciliation

Inspect the Argo CD Application:

```bash
kubectl get application reliability-api -n argocd -o yaml
argocd app get reliability-api
argocd app diff reliability-api
```

The Application enables automated sync and self-healing. It ignores only the
`reliability-api` Deployment `/spec/replicas` field, allowing HPA changes to
remain. `RespectIgnoreDifferences=true` is required for that ignore rule.

For a safe preview:

```bash
kubectl apply --dry-run=server -f k8s/
argocd app sync reliability-api --dry-run
```

To reconcile the repository state:

```bash
argocd app sync reliability-api --prune=false
argocd app get reliability-api
```

Do not enable pruning unless the intended deletion behavior has been reviewed.

## Metrics Server TLS troubleshooting

The local Docker Desktop cluster requires the Metrics Server
`--kubelet-insecure-tls` exception because its kubelet certificates are not
trusted by the default Metrics Server configuration.

Inspect:

```bash
kubectl get deployment metrics-server -n kube-system -o yaml
kubectl logs deployment/metrics-server -n kube-system
kubectl get apiservice v1beta1.metrics.k8s.io
kubectl top nodes
kubectl top pods -n reliability
```

For the local lab only, if logs confirm the TLS error and the flag is absent,
add it (Git Bash on Windows; omit `MSYS_NO_PATHCONV=1` on macOS/Linux):

```bash
MSYS_NO_PATHCONV=1 kubectl --context docker-desktop patch deployment metrics-server -n kube-system --type=json \
  -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
kubectl rollout status deployment/metrics-server -n kube-system
```

Inspect the existing args before patching; do not append a duplicate flag.
Remove the flag when
moving to a cluster with trusted kubelet certificates. Never use this exception
as a production security workaround.

## High CPU utilization

Check HPA and pod consumption:

```bash
kubectl get hpa reliability-api -n reliability
kubectl describe hpa reliability-api -n reliability
kubectl top pods -n reliability -l app=reliability-api
kubectl get deployment reliability-api -n reliability \
  -o jsonpath='{.spec.replicas}{"\n"}'
```

The HPA target is 50% CPU, with replicas 2-3 and a 60-second scale-down
stabilization window. If utilization is high but replicas do not change:

1. Confirm Metrics Server is healthy and `kubectl top` returns data.
2. Confirm the HPA has current metrics and no condition errors.
3. Check Deployment resource requests; CPU utilization is calculated from
   requests.
4. Inspect pod logs and application latency for a workload-specific cause.

The local load test is a Job:

```bash
kubectl get job reliability-api-load-test -n reliability
kubectl logs job/reliability-api-load-test -n reliability
```

If load testing is complete:

```bash
kubectl delete -f tests/load-test-job.yaml
```

## High HTTP error rate

Check application health and logs:

```bash
kubectl get pods -n reliability -l app=reliability-api
kubectl logs -n reliability -l app=reliability-api --all-containers
kubectl port-forward -n reliability service/reliability-api 8080:80
curl -fsS http://127.0.0.1:8080/health
```

Prometheus query:

```promql
sum(rate(http_requests_total{job="reliability-api",status=~"5.."}[5m]))
/
sum(rate(http_requests_total{job="reliability-api"}[5m]))
* 100
```

The alert fires above 5% for two minutes. Check whether errors are specific to
a status, endpoint, pod, or request method. Stop the load test before applying
recovery changes if it is the only source of synthetic traffic.

## High P95 latency

Prometheus query:

```promql
histogram_quantile(
  0.95,
  sum by (le) (
    rate(http_request_duration_seconds_bucket{job="reliability-api"}[5m])
  )
)
```

The alert fires above 0.5 seconds for two minutes. Check:

- HPA replica count and CPU utilization
- Pod restarts and readiness
- Application logs
- Request rate and endpoint-specific latency
- Resource throttling and memory pressure

## Alert investigation and recovery

Inspect active alerts:

```bash
curl -fsS http://127.0.0.1:9090/api/v1/alerts
kubectl get prometheusrule reliability-api -n reliability -o yaml
kubectl get pods -n monitoring
```

The PrometheusRule contains:

- `ReliabilityAPITargetsUnavailable`
- `ReliabilityAPIHigh5xxErrorRate`
- `ReliabilityAPIHighP95Latency`

Recovery is complete when:

1. The triggering metric is below the threshold.
2. The alert has recovered in Prometheus.
3. Application targets are healthy.
4. HPA and Deployment replica counts are stable.
5. Argo CD reports Synced and Healthy when GitOps is in use.

The local Alertmanager has no external receiver configured. External alert
delivery was not tested.

## Safe cleanup

Remove only the load-test Job:

```bash
kubectl delete -f tests/load-test-job.yaml
```

Remove only the HPA in a non-GitOps test:

```bash
kubectl delete -f k8s/hpa.yaml
```

Argo CD self-healing will recreate a managed HPA while it remains declared
in Git. Permanent removal requires a reviewed Git change and an explicit
review of deletion/pruning behavior.

Remove the monitoring release only when the entire local monitoring stack is
no longer needed:

```bash
helm uninstall monitoring -n monitoring
```

Avoid broad namespace deletion unless all resources in that namespace are
known to be disposable.
