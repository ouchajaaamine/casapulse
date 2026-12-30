# CasaPulse

Live map of Casablanca's tram and busway network (T1–T4, BW1, BW2), built as a production-style platform on AWS: streaming pipeline, GitOps delivery, observability, and, next, ML predictions and an AI operations agent that proposes fixes a human approves.

> **The vehicle positions are simulated.** Casablanca has no public real-time feed, so a simulator moves vehicles along the real OpenStreetMap routes and stops, with fleet sizes derived from the official winter 2026 headways. Any model trained here learns the simulator, not real traffic.

## What works today

- **Real-time map.** 121 simulated vehicles, one GPS position every 5 s, pushed to the browser over WebSocket and drawn with MapLibre, with the time to the next stop.
- **Streaming pipeline.** Simulator → Redpanda (Kafka API, 3 partitions keyed by `vehicle_id`) → ingestion → PostGIS for the latest position and Parquet batches in S3 for the history. Writes are idempotent and offsets are committed only once the batch is safe in S3 (at-least-once).
- **Infrastructure as code.** Terraform in two stacks: `persistent` (S3, IAM, OIDC, Elastic IP) and `ephemeral` (VPC, security group, EC2 running k3s), destroyed after every work session.
- **CI/CD and GitOps.** GitHub Actions tests, builds and scans every image (Trivy), and Checkov plus `terraform plan` check the infrastructure. A bot commits the new image tag to `deploy/`, and ArgoCD syncs the cluster from Git.
- **Secrets.** No access keys anywhere: AWS access goes through `aws login` locally and OIDC in CI. Passwords live in SSM Parameter Store and reach the cluster through External Secrets.
- **Observability.** Prometheus, Grafana, Alertmanager, Loki and Alloy. Each service exposes its own metrics (message rates, consumer lag per partition, write times, HTTP p95, data age). There is one dashboard per service, each with its logs, and alert rules for the obvious failures.

## Architecture

```mermaid
flowchart LR
    subgraph k3s["k3s on one EC2 instance (eu-west-3)"]
        SIM[Simulator] -->|gps.positions| RP[(Redpanda)]
        RP --> ING[Ingestion]
        ING -->|upsert| PG[(PostGIS)]
        PG --> API[API<br/>FastAPI + WebSocket]
        WEB[Web<br/>Next.js + MapLibre]
        TR[Traefik Ingress] --> API
        TR --> WEB
        PROM[Prometheus] -.scrape.-> SIM & ING & API
        ALLOY[Alloy] -.logs.-> LOKI[(Loki)]
        PROM & LOKI --> GRAF[Grafana]
        ARGO[ArgoCD]
        ESO[External Secrets]
    end
    ING -->|Parquet batches| S3[(S3)]
    ESO --> SSM[(SSM Parameter Store)]
    USER((Browser)) --> TR
    GH[GitHub Actions] -->|images| GHCR[(GHCR)]
    GH -->|new tag| GIT[(Git: deploy/)]
    ARGO -->|pull| GIT
```

Every pod on k3s could borrow the EC2 instance role through the metadata endpoint (169.254.169.254). Network policies block it in the application, ArgoCD and monitoring namespaces. Only the ingestion pod (which writes to S3) and the External Secrets controller keep access, and the block has been tested from a pod. k3s system pods in `kube-system` are not covered yet.

## Measured, not estimated

| What | Value | How |
|---|---|---|
| `git push` → new pod in production | 91 s | CI run + ArgoCD sync |
| Full rebuild: `terraform apply` + `bootstrap.sh` → map online | 7 min 40 s | timed after a `destroy` |
| GPS throughput | 24.2 msg/s (121 vehicles / 5 s) | Prometheus, simulator and ingestion agree |
| Consumer lag | 0 on all 3 partitions | Prometheus |
| Node memory with the full stack | 3.3 GB available of 7.6 GB | `node_memory_MemAvailable_bytes` |

## Tech stack

| Area | Choice |
|---|---|
| Services | Python 3.14, FastAPI, confluent-kafka, psycopg, PyArrow |
| Front end | Next.js (static export), MapLibre GL, nginx (non-root) |
| Messaging | Redpanda, single node |
| Data | PostgreSQL + PostGIS, Parquet on S3 |
| Infrastructure | Terraform, AWS (EC2 `m7i-flex.large`, VPC, S3, IAM, SSM), k3s |
| Delivery | GitHub Actions, GHCR, Trivy, Checkov, ArgoCD (app of apps), Kustomize, Helm |
| Observability | kube-prometheus-stack, Loki, Grafana Alloy |

Every image, chart, provider and action is pinned to a version (actions to a commit SHA).

## Repository layout

```
infra/terraform/persistent   S3 buckets, IAM roles, GitHub OIDC, Elastic IP (never destroyed)
infra/terraform/ephemeral    VPC, security group, EC2 + k3s (destroyed after each session)
services/simulator           vehicles moving along OSM routes, published to Redpanda
services/ingestion           Redpanda → PostGIS (latest position) + S3 Parquet (history)
services/api                 REST + WebSocket API over PostGIS
web/                         Next.js map
deploy/                      ArgoCD applications and the manifests they sync
scripts/                     bootstrap, local development, OSM extraction, dashboard generator
.github/workflows/           image pipeline and Terraform checks
```

## Running it

Requirements: an AWS account, Terraform ≥ 1.10, kubectl, and the AWS CLI signed in with `aws login`.

```bash
# once: buckets, roles, Elastic IP. The state bucket belongs to this stack,
# so on a new account the first apply runs with a local state, which is then
# moved into the bucket with `terraform init -migrate-state`.
terraform -chdir=infra/terraform/persistent apply

# each session: network + EC2 + k3s, then ArgoCD installs everything else from Git
terraform -chdir=infra/terraform/ephemeral apply
bash scripts/bootstrap.sh

# end of session
terraform -chdir=infra/terraform/ephemeral destroy
```

`bootstrap.sh` waits for k3s, stores the passwords in SSM if they are missing, installs ArgoCD and the root application, then waits until every application is synced and the API answers.

For local work: `bash scripts/dev.sh` runs the API and the map on your PC, against the database in k3s (through a port-forward that restarts itself if it drops).

Tests: `pytest` in each `services/*` folder, and `npm test` in `web/`. CI runs them before building the image, on every push that touches a service or the web app.

## Roadmap

- [x] Infrastructure, streaming pipeline, live map
- [x] CI/CD with security scans, GitOps with ArgoCD, secrets in SSM
- [x] Metrics, logs, dashboards and alerts
- [ ] **ETA prediction**: 14-day backfill, LightGBM with a date-based train/test split, compared against a distance ÷ speed baseline, tracked in MLflow. Drift monitoring triggers retraining.
- [ ] **Anomaly detection**: Isolation Forest on the service metrics, as a Kubernetes CronJob.
- [ ] **AI operations agent** (Amazon Bedrock):
  - diagnoses incidents with tool calls (Prometheus, Loki, read-only Kubernetes);
  - proposes one of `restart`, `scale`, `rollback`, `retrain_eta` or `none` as strict JSON;
  - runs nothing until a human approves, with RBAC as a second barrier and logs treated as untrusted input;
  - keeps postmortems as RAG memory (pgvector);
  - is evaluated on a fixed incident set, tracking accuracy, valid JSON, token cost and latency.
- [ ] **Chaos scenarios**: one command per failure, ending with a measured time to recovery and a postmortem.

## Known limits

- **One machine, so no high availability.** A production setup would use EKS across several availability zones, RDS and a managed Kafka.
- **The cluster is destroyed after each work session** to keep costs low. PostGIS, Redpanda, Prometheus and Loki data are lost at each rebuild; only S3, SSM and Git survive.
- **The map is HTTP only** for now. HTTPS with a domain comes with the authenticated Ops page.

## Data and attribution

Routes, stops and landmarks come from [OpenStreetMap](https://www.openstreetmap.org/copyright) © OpenStreetMap contributors, under the ODbL. The base map is from [OpenFreeMap](https://openfreemap.org). Headways come from the operator's public timetables (winter 2026).
