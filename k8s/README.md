# Kubernetes deployment

Manifests for the triage service. This is a deployment *shape* for the
portfolio project — it has not been applied to a live cluster, and the
customer/data remain synthetic.

```bash
docker build -t telecom-triage:local .
# kind/minikube: load the image, or push to your registry and update
# the image in deployment.yaml.
kubectl apply -k k8s/
kubectl -n telecom-triage rollout status deploy/triage
kubectl -n telecom-triage port-forward svc/triage 8000:80
# console: http://localhost:8000/
python3 scripts/seed_demo.py --count 120   # SYNTHETIC demo load only
```

- `deployment.yaml` — 2 replicas, non-root (uid 10001), read-only root
  FS, dropped capabilities, readiness/liveness probes on `/health`,
  resource requests/limits, Prometheus scrape annotations.
- `service.yaml` / `hpa.yaml` — ClusterIP service; CPU HPA 2–6 replicas.
- `configmap.yaml` — provider/model/confidence-floor config.
- `secret.example.yaml` — template only. Create the real
  `ANTHROPIC_API_KEY` Secret out-of-band; without it the offline
  baseline runs and Claude stays unscored.
- `servicemonitor.yaml` — only for Prometheus Operator clusters;
  annotations cover plain Prometheus otherwise.
- `grafana-dashboard-configmap.yaml` — the same provisioned dashboard
  as the Compose stack, labelled for the Grafana sidecar.
- `ingress.example.yaml` — example only: set host/TLS and put auth in
  front of the console before any real exposure.

Known demo limits: audit/queue storage is `emptyDir` (per-pod, lost on
restart) — production would use Postgres + a PVC; metrics are per-pod
and aggregated by Prometheus, which is the correct pattern.
