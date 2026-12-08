# ModelGate final demo

Run from the repository root with Docker running and uv, kubectl, Terraform,
and promtool available. Select the intended lab Kubernetes context. For a
fresh cluster, follow the [Argo CD setup](m5.md), including creation of `app-secret`.
Argo CD follows `main`, so the live image tag updates after the pull request is merged.

| Host port | Service |
| --- | --- |
| 8080 | Monitoring stack's ModelGate API |
| 8081 | Root Compose smoke test |
| 8082 | Terraform-managed ModelGate |
| 8083 | Kubernetes Service port-forward |
| 9090 | Prometheus |
| 3000 | Grafana |

## Start and verify

```bash
./scripts/test.sh
MODEL_GATE_SMOKE_PORT=8081 docker compose up --build --exit-code-from smoke
docker compose down
docker compose -f monitoring/compose.yaml up -d --build
curl -fsS --retry 15 --retry-delay 1 --retry-all-errors http://localhost:8080/healthz
curl -fsS http://localhost:8080/v1/models
curl -fsS http://localhost:8080/v1/chat -H 'Content-Type: application/json' \
  -d '{"model":"GPT-4","prompt":"Hello from the demo"}'
```

## Show metrics and the dashboard

```bash
for i in $(seq 1 20); do curl -fsS http://localhost:8080/healthz >/dev/null; done
curl -fsS http://localhost:8080/metrics | promtool check metrics
curl -fsSG http://localhost:9090/api/v1/query --data-urlencode 'query=up{job="app"}'
```

The query should return `1`. Open the [ModelGate RED dashboard](http://localhost:3000/d/modelgate-red)
and allow at least two 5-second scrapes for the rate panels. On a fresh start,
Grafana needs time to initialize its database before the dashboard is ready.

## Show GitOps self-healing

```bash
kubectl config current-context
kubectl -n argocd get application modelgate
kubectl -n default rollout status deployment/modelgate --timeout=180s
kubectl -n default get deployment modelgate -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
kubectl -n default port-forward service/modelgate 8083:80
```

Leave the forward running. In another terminal, check the Service and watch
Argo CD restore the Deployment to two replicas. Stop the watch with Ctrl+C.

```bash
curl -fsS http://localhost:8083/healthz
kubectl -n default scale deployment/modelgate --replicas=5
kubectl -n default get deployment modelgate --watch
```

## Show Terraform

```bash
terraform -chdir=infra init -lockfile=readonly
terraform -chdir=infra fmt -check
terraform -chdir=infra validate
terraform -chdir=infra plan -var=host_port=8082
terraform -chdir=infra apply -var=host_port=8082
curl -fsS --retry 15 --retry-delay 1 --retry-all-errors "$(terraform -chdir=infra output -raw healthz_url)"
terraform -chdir=infra state list
```

After the demo, stop the port-forward with Ctrl+C and remove the demo stacks.

```bash
terraform -chdir=infra destroy -var=host_port=8082
docker compose -f monitoring/compose.yaml down
```
