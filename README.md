# ModelGate

## Overview

ModelGate is a small HTTP gateway for mock AI model inference and optional local
Ollama models. Clients can list available models and send a prompt to a selected
model. The mock API runs without a provider account or API key.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)

## Run

See the [final demo runbook](docs/final-demo.md) for the startup and verification sequence.

Start the service on the default port, 8080:

```bash
./scripts/run.sh
```

Set `PORT` to listen on another port:

```bash
PORT=9000 ./scripts/run.sh
```

Check that it is running with `curl http://localhost:8080/healthz` (or use your selected port).

## Test

Run the API and metrics tests:

```bash
./scripts/test.sh
```

The script exits with a failure status if a test fails and prints the actual
`TESTS: n/n` summary from the test report (currently eight tests).

## Endpoints

- `GET /` returns a welcome message.
- `GET /healthz` returns the service health status.
- `GET /v1/models` lists available models, including mock models.
- `POST /v1/chat` accepts JSON such as `{"model":"GPT-4","prompt":"Hello"}` and returns a response from the selected provider.
- `GET /metrics` exposes Prometheus request metrics.

## Docker

Build and start the image with a custom port:

```bash
docker build --platform linux/amd64 -t modelgate:dev .
docker run --rm -d --name modelgate -e PORT=8080 -p 127.0.0.1:8085:8080 modelgate:dev
curl --fail --retry 10 --retry-connrefused http://localhost:8085/healthz
docker stop modelgate
```

The runtime uses a non-root user and contains only Python, installed dependencies,
and the application. `PORT` defaults to `8080`.

Run the Compose health check and smoke test:

```bash
MODEL_GATE_SMOKE_PORT=8081 docker compose up --build --exit-code-from smoke
docker compose down
```

## Container publishing

Pull requests run the API tests. Pushes to `main` also build a Linux amd64 image,
check `/healthz`, and scan for fixable critical vulnerabilities with Trivy. Only
when these checks pass does CI publish the tested image using `GITHUB_TOKEN`:

- `ghcr.io/berikbp/modelgate:<full-commit-sha>`
- `ghcr.io/berikbp/modelgate:latest`

After the first publish, set the GitHub package visibility to Public so anonymous
users and the milestone marker can pull it. The workflow needs permission to
write packages.

Kubernetes and Terraform pin the published image
`ghcr.io/berikbp/modelgate:b48289f6b9ac054084ef292bde4840b73935d4a5`.
The [CI publish](https://github.com/berikbp/modelgate/actions/runs/47350420297)
includes the M6 metrics and JSON request logs.

Run the official marker after publishing:

```bash
curl -fLsS https://raw.githubusercontent.com/inf345/inf345-week6-lab/main/mark_m3.py -o /tmp/mark_m3.py
python3 /tmp/mark_m3.py --repo https://github.com/berikbp/modelgate
```

## Kubernetes (M4)

See [the deployment guide](docs/m4.md) for setup, configuration, and marker commands.
The manifests in `k8s/` deploy two replicas of the pinned image with HTTP
health probes, resource limits, and a non-root, read-only container filesystem.

The Kubernetes pull-request workflow runs the official M4 marker in a temporary
kind cluster, including the frozen-process and random-port checks.

The [drill 4 postmortem](docs/drill-4-postmortem.md) records the lab incident for
Berik Satybaldy, student ID 240107019, Group B.

## GitOps (M5)

Argo CD's `modelgate` Application in `argocd/application.yaml` follows `main`
and deploys `k8s/` into the `default` namespace. Automated sync applies Git
changes, `selfHeal: true` repairs manual changes such as scaling the Deployment
or deleting the Service, and `prune: true` removes managed resources deleted
from Git. The desired replica count is two.

CI tests, builds, scans, and publishes images. To deploy, update the image in
`k8s/deployment.yaml` and `infra/variables.tf` to the full SHA of a successful
publish, then merge the pull request. Argo CD deploys the Kubernetes change.
`app-secret` is created separately
and remains outside Argo CD's managed files.

See [the M5 lab guide](docs/m5.md) for prerequisites, installation, takeover,
self-heal checks, and the official marker. The M5 pull-request workflow runs
the marker with Argo CD in a temporary kind cluster.

## Rollback

Argo CD deploys what is on the `main` branch, from the `k8s` folder.
To roll back, undo the commit that deployed the bad version with a new commit:

```bash
git switch main
git pull --ff-only
git log --oneline -- k8s/deployment.yaml
git revert <image-bump-commit>
git push origin main
```

For a merge commit, use `git revert -m 1 <merge-commit>` instead. For a squash
merge, revert the squashed commit without `-m 1`.

Argo CD deploys the previous version after reconciling Git. Do not use
`kubectl rollout undo`: self-heal would put the bad version back.
To request an immediate refresh and check the result:

```bash
kubectl -n argocd annotate application modelgate argocd.argoproj.io/refresh=normal --overwrite
kubectl -n default rollout status deployment/modelgate --timeout=180s
kubectl -n default get deployment modelgate -o jsonpath='{..image}'; echo
```

## Metrics and infrastructure (M6)

`GET /metrics` exposes `http_requests_total{method,route,code}` and
`http_request_duration_seconds{method,route}`. Requests also produce JSON logs
on stdout. Labels use route templates; unknown paths share `unmatched`.

Start the local app, Prometheus, and provisioned Grafana dashboard:

```bash
docker compose -f monitoring/compose.yaml up -d --build
```

Open [ModelGate metrics](http://localhost:8080/metrics),
[Prometheus](http://localhost:9090), and the
[ModelGate RED dashboard](http://localhost:3000/d/modelgate-red).
All three ports bind to localhost. Grafana's anonymous admin access is for this
local lab stack. Its four-panel dashboard is stored in `dashboards/modelgate.json`.

The standalone server, smoke Compose stack, monitoring app, and Terraform all
default to host port 8080. To run them alongside each other, use `PORT=8084`
for the standalone server, `MODEL_GATE_SMOKE_PORT=8081` for smoke Compose,
`-var=host_port=8082` for Terraform, and `8083:80` for Kubernetes port forwarding.
Leave 8080 for the monitoring app. If a monitoring port is occupied, set
`MODEL_GATE_MONITORING_PORT`, `PROMETHEUS_HOST_PORT`, or `GRAFANA_HOST_PORT`
when starting that stack and use the selected port in the browser or curl.

`infra/` describes the image, Docker network, and container using Terraform.
Its provider lock file is committed; state and provider downloads are ignored.
See [the M6 guide](docs/m6.md) for execution, verification, and cleanup.
