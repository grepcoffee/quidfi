#!/usr/bin/env bash
set -euo pipefail

# ── Quidfi Deployment Manager ────────────────────────────────────────────
#
# Usage:
#   ./scripts/manage.sh <command> --target <target> [options]
#
# Commands:  deploy | update | destroy
# Targets:   docker | docker-k8s | kind | minikube
# ─────────────────────────────────────────────────────────────────────────────

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
K8S_DIR="$PROJECT_DIR/k8s"

BACKEND_IMAGE="quidfi-backend:latest"
FRONTEND_IMAGE="quidfi-frontend:latest"
NAMESPACE="quidfi"

# Defaults
COMMAND=""
TARGET=""
CLOUDFLARE=false
TEARDOWN_ALL=false
DELETE_CLUSTER=false
CREDENTIALS_FILE=""  # Set via --creds or auto-detected from ~/.cloudflared/
KIND_CLUSTER="quidfi"
ENV_FILE="$PROJECT_DIR/.env"

# ── Colours ───────────────────────────────────────────────────────────────────
BOLD='\033[1m'; GREEN='\033[0;32m'; BLUE='\033[0;34m'
YELLOW='\033[1;33m'; RED='\033[0;31m'; CYAN='\033[0;36m'; NC='\033[0m'

step() { echo -e "\n${BLUE}▶ $*${NC}"; }
ok()   { echo -e "  ${GREEN}✓ $*${NC}"; }
warn() { echo -e "  ${YELLOW}⚠ $*${NC}"; }
err()  { echo -e "  ${RED}✗ $*${NC}" >&2; }
info() { echo -e "  ${CYAN}→ $*${NC}"; }

# ── Help ──────────────────────────────────────────────────────────────────────
usage() {
  echo -e "${BOLD}Quidfi — Deployment Manager${NC}"
  echo ""
  echo -e "${BOLD}Usage:${NC}"
  echo "  $0 <command> --target <target> [options]"
  echo ""
  echo -e "${BOLD}Commands:${NC}"
  echo "  deploy    Build images and deploy for the first time"
  echo "  update    Rebuild images + apply config changes + rolling restart"
  echo "  destroy   Tear down the deployment"
  echo ""
  echo -e "${BOLD}Targets:${NC}"
  echo "  docker        Docker Desktop — plain containers (docker compose)"
  echo "  docker-k8s    Docker Desktop — built-in Kubernetes"
  echo "  kind          Kind cluster"
  echo "  minikube      Minikube cluster"
  echo ""
  echo -e "${BOLD}Options:${NC}"
  echo "  --cloudflare          Include Cloudflare tunnel (k8s targets only)"
  echo "  --creds PATH          Cloudflare credentials JSON"
  echo "                        (default: auto-detected from ~/.cloudflared/*.json)"
  echo "  --env PATH            .env file for secrets (default: .env)"
  echo "  --cluster NAME        Kind cluster name (default: quidfi)"
  echo "  --all                 With destroy: also delete volumes / PVCs / namespace"
  echo "  --delete-cluster      With destroy (kind/minikube): wipe the entire cluster"
  echo "  -h, --help            Show this help"
  echo ""
  echo -e "${BOLD}Examples:${NC}"
  echo "  $0 deploy  --target docker"
  echo "  $0 deploy  --target docker-k8s --cloudflare"
  echo "  $0 deploy  --target kind --cloudflare --cluster my-cluster"
  echo "  $0 update  --target docker-k8s"
  echo "  $0 update  --target minikube --cloudflare"
  echo "  $0 destroy --target docker-k8s --all"
  echo "  $0 destroy --target kind --delete-cluster"
}

# ── Arg parsing ───────────────────────────────────────────────────────────────
[[ $# -eq 0 ]] && { usage; exit 0; }

COMMAND="$1"; shift

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target|-t)       TARGET="$2";             shift 2 ;;
    --cloudflare|-c)   CLOUDFLARE=true;          shift   ;;
    --creds)           CREDENTIALS_FILE="$2";    shift 2 ;;
    --env)             ENV_FILE="$2";            shift 2 ;;
    --cluster)         KIND_CLUSTER="$2";        shift 2 ;;
    --all)             TEARDOWN_ALL=true;         shift   ;;
    --delete-cluster)  DELETE_CLUSTER=true;       shift   ;;
    -h|--help)         usage; exit 0 ;;
    *) err "Unknown option: $1"; echo ""; usage; exit 1 ;;
  esac
done

# Validate
case "$COMMAND" in
  deploy|update|destroy) ;;
  *) err "Unknown command '$COMMAND'. Must be: deploy | update | destroy"; exit 1 ;;
esac

case "$TARGET" in
  docker|docker-k8s|kind|minikube) ;;
  "") err "--target is required."; echo ""; usage; exit 1 ;;
  *)  err "Unknown target '$TARGET'. Must be: docker | docker-k8s | kind | minikube"; exit 1 ;;
esac

# ── Preflight helpers ─────────────────────────────────────────────────────────
need() {
  if ! command -v "$1" &>/dev/null; then
    err "'$1' not found — install it and retry."
    exit 1
  fi
}

need_kubectl() {
  need kubectl
  if ! kubectl cluster-info &>/dev/null 2>&1; then
    err "Cannot reach a Kubernetes cluster. Check your kubeconfig / cluster status."
    exit 1
  fi
}

# ── Shared: load .env ─────────────────────────────────────────────────────────
load_env() {
  if [[ ! -f "$ENV_FILE" ]]; then
    err ".env file not found at $ENV_FILE"
    info "Copy .env.example → .env and fill in the values."
    exit 1
  fi
  local _tmp
  _tmp=$(mktemp)
  grep -v '^\s*#' "$ENV_FILE" | grep -v '^\s*$' > "$_tmp"
  set -a
  # shellcheck disable=SC1090
  source "$_tmp"
  set +a
  rm -f "$_tmp"
}

# ── Shared: build ─────────────────────────────────────────────────────────────
build_images() {
  step "Building backend image  ($BACKEND_IMAGE)"
  docker build \
    -f "$PROJECT_DIR/docker/Dockerfile.backend" \
    -t "$BACKEND_IMAGE" \
    "$PROJECT_DIR"
  ok "Backend image built"

  step "Building frontend image  ($FRONTEND_IMAGE)"
  docker build \
    -f "$PROJECT_DIR/docker/Dockerfile.frontend" \
    -t "$FRONTEND_IMAGE" \
    "$PROJECT_DIR"
  ok "Frontend image built"
}

# ── Shared: load images into cluster ─────────────────────────────────────────
load_kind() {
  step "Loading images into Kind cluster '$KIND_CLUSTER'"
  kind load docker-image "$BACKEND_IMAGE"  --name "$KIND_CLUSTER"
  kind load docker-image "$FRONTEND_IMAGE" --name "$KIND_CLUSTER"
  ok "Images loaded"
}

load_minikube() {
  step "Loading images into Minikube"
  minikube image load "$BACKEND_IMAGE"
  minikube image load "$FRONTEND_IMAGE"
  ok "Images loaded"
}

# ── Shared: Kubernetes helpers ────────────────────────────────────────────────
k8s_create_secrets() {
  load_env

  local required_vars=("POSTGRES_PASSWORD" "REDIS_PASSWORD" "SECRET_KEY")
  for var in "${required_vars[@]}"; do
    if [[ -z "${!var:-}" ]]; then
      err "Required variable '$var' is not set in $ENV_FILE"
      exit 1
    fi
  done

  step "Creating Kubernetes secrets"
  if kubectl get secret quidfi-secrets -n "$NAMESPACE" &>/dev/null; then
    warn "Secret quidfi-secrets already exists — replacing"
    kubectl delete secret quidfi-secrets -n "$NAMESPACE"
  fi
  kubectl create secret generic quidfi-secrets \
    --from-literal=POSTGRES_PASSWORD="${POSTGRES_PASSWORD}" \
    --from-literal=REDIS_PASSWORD="${REDIS_PASSWORD}" \
    --from-literal=SECRET_KEY="${SECRET_KEY}" \
    -n "$NAMESPACE"
  ok "App secrets created"
}

k8s_create_cf_secret() {
  [[ "$CLOUDFLARE" != true ]] && return

  if [[ -z "$CREDENTIALS_FILE" ]]; then
    local found
    found=$(ls "$HOME/.cloudflared/"*.json 2>/dev/null | head -1 || true)
    if [[ -z "$found" ]]; then
      err "No Cloudflare credentials file found in ~/.cloudflared/"
      info "Create a tunnel first:"
      info "  cloudflared tunnel create quidfi"
      info "  cloudflared tunnel route dns quidfi quidfi.foundryinitiative.com"
      info "Then re-run with: --creds ~/.cloudflared/<TUNNEL_ID>.json"
      exit 1
    fi
    CREDENTIALS_FILE="$found"
    info "Using credentials: $CREDENTIALS_FILE"
  fi

  if [[ ! -f "$CREDENTIALS_FILE" ]]; then
    err "Cloudflare credentials file not found: $CREDENTIALS_FILE"
    exit 1
  fi

  local tunnel_id
  tunnel_id=$(python3 -c "import json,sys; print(json.load(open('$CREDENTIALS_FILE'))['TunnelID'])" 2>/dev/null || true)
  if [[ -n "$tunnel_id" ]]; then
    info "Tunnel ID: $tunnel_id"
    sed -i.bak "s|tunnel: <TUNNEL_ID>|tunnel: $tunnel_id|g" \
      "$K8S_DIR/cloudflared/configmap.yaml"
    rm -f "$K8S_DIR/cloudflared/configmap.yaml.bak"
    ok "Patched configmap with tunnel ID $tunnel_id"
  else
    warn "Could not extract tunnel ID from credentials file — edit k8s/cloudflared/configmap.yaml manually"
  fi

  if kubectl get secret cloudflared-credentials -n "$NAMESPACE" &>/dev/null; then
    warn "Cloudflare secret already exists — replacing"
    kubectl delete secret cloudflared-credentials -n "$NAMESPACE"
  fi
  kubectl create secret generic cloudflared-credentials \
    --from-file=credentials.json="$CREDENTIALS_FILE" \
    -n "$NAMESPACE"
  ok "Cloudflare credentials secret created"
}

k8s_apply_all() {
  step "Applying Kubernetes manifests"
  kubectl apply -f "$K8S_DIR/namespace.yaml"
  kubectl apply -f "$K8S_DIR/metrics-server.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/configmap.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/postgres.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/redis.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/ollama.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/backend.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/worker.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/frontend.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/autoscaling.yaml"
  ok "App manifests applied"

  if [[ "$CLOUDFLARE" == true ]]; then
    k8s_create_cf_secret
    kubectl apply -f "$K8S_DIR/cloudflared/configmap.yaml"
    kubectl apply -f "$K8S_DIR/cloudflared/deployment.yaml"
    ok "Cloudflare tunnel manifests applied"
  fi
}

k8s_apply_runtime_support() {
  step "Applying runtime support"
  kubectl apply -f "$K8S_DIR/metrics-server.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/backend.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/worker.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/frontend.yaml"
  kubectl apply -f "$K8S_DIR/quidfi/autoscaling.yaml"
  ok "Autoscaling support updated"
}

k8s_apply_config() {
  step "Applying updated config"
  kubectl apply -f "$K8S_DIR/quidfi/configmap.yaml"
  if [[ "$CLOUDFLARE" == true ]]; then
    kubectl apply -f "$K8S_DIR/cloudflared/configmap.yaml"
  fi
  ok "ConfigMaps updated"
}

k8s_rolling_restart() {
  step "Rolling restart"
  kubectl rollout restart deployment/quidfi-backend  -n "$NAMESPACE"
  kubectl rollout restart deployment/quidfi-worker   -n "$NAMESPACE"
  kubectl rollout restart deployment/quidfi-frontend -n "$NAMESPACE"
  if [[ "$CLOUDFLARE" == true ]] && kubectl get deployment cloudflared -n "$NAMESPACE" &>/dev/null; then
    kubectl rollout restart deployment/cloudflared -n "$NAMESPACE"
  fi
}

k8s_wait() {
  step "Waiting for rollouts"

  if ! kubectl rollout status statefulset/quidfi-postgres -n "$NAMESPACE" --timeout=120s; then
    err "Postgres did not become ready"; exit 1
  fi
  ok "Postgres ready"

  if ! kubectl rollout status statefulset/quidfi-redis -n "$NAMESPACE" --timeout=60s; then
    err "Redis did not become ready"; exit 1
  fi
  ok "Redis ready"

  if kubectl get deployment metrics-server -n kube-system &>/dev/null; then
    if kubectl rollout status deployment/metrics-server -n kube-system --timeout=120s; then
      ok "Metrics Server ready"
    else
      warn "Metrics Server not ready — autoscaling may not activate yet"
    fi
  fi

  if ! kubectl rollout status deployment/quidfi-backend -n "$NAMESPACE" --timeout=180s; then
    err "Backend did not become ready"
    info "Debug: kubectl describe pod -l app=quidfi-backend -n $NAMESPACE"
    info "Logs:  kubectl logs -l app=quidfi-backend -n $NAMESPACE -c migrate"
    exit 1
  fi
  ok "Backend ready"

  if ! kubectl rollout status deployment/quidfi-worker -n "$NAMESPACE" --timeout=60s; then
    warn "Worker did not become ready — check logs: kubectl logs -l app=quidfi-worker -n $NAMESPACE"
  else
    ok "Worker ready"
  fi

  if ! kubectl rollout status deployment/quidfi-frontend -n "$NAMESPACE" --timeout=60s; then
    err "Frontend did not become ready"; exit 1
  fi
  ok "Frontend ready"

  if [[ "$CLOUDFLARE" == true ]] && kubectl get deployment cloudflared -n "$NAMESPACE" &>/dev/null; then
    if kubectl rollout status deployment/cloudflared -n "$NAMESPACE" --timeout=60s; then
      ok "Cloudflared ready"
    else
      warn "Cloudflared not ready — check: kubectl logs -l app=cloudflared -n $NAMESPACE"
    fi
  fi
}

k8s_destroy() {
  step "Removing Quidfi resources"
  kubectl delete deployment quidfi-backend   -n "$NAMESPACE" --ignore-not-found
  kubectl delete deployment quidfi-worker    -n "$NAMESPACE" --ignore-not-found
  kubectl delete deployment quidfi-frontend  -n "$NAMESPACE" --ignore-not-found
  kubectl delete deployment quidfi-ollama    -n "$NAMESPACE" --ignore-not-found
  kubectl delete deployment cloudflared      -n "$NAMESPACE" --ignore-not-found
  kubectl delete hpa        quidfi-backend   -n "$NAMESPACE" --ignore-not-found
  kubectl delete hpa        quidfi-worker    -n "$NAMESPACE" --ignore-not-found
  kubectl delete hpa        quidfi-frontend  -n "$NAMESPACE" --ignore-not-found
  kubectl delete service   quidfi-backend    -n "$NAMESPACE" --ignore-not-found
  kubectl delete service   quidfi-frontend   -n "$NAMESPACE" --ignore-not-found
  kubectl delete service   quidfi-ollama     -n "$NAMESPACE" --ignore-not-found
  kubectl delete configmap quidfi-config     -n "$NAMESPACE" --ignore-not-found
  kubectl delete configmap cloudflared-config     -n "$NAMESPACE" --ignore-not-found
  kubectl delete secret    quidfi-secrets    -n "$NAMESPACE" --ignore-not-found
  kubectl delete secret    cloudflared-credentials -n "$NAMESPACE" --ignore-not-found
  ok "Deployments, services, and configs removed"

  if [[ "$TEARDOWN_ALL" == true ]]; then
    warn "Deleting StatefulSets and PVCs — all financial data will be permanently lost"
    kubectl delete statefulset quidfi-postgres -n "$NAMESPACE" --ignore-not-found
    kubectl delete statefulset quidfi-redis    -n "$NAMESPACE" --ignore-not-found
    kubectl delete service     quidfi-postgres -n "$NAMESPACE" --ignore-not-found
    kubectl delete service     quidfi-redis    -n "$NAMESPACE" --ignore-not-found
    kubectl delete pvc -l app=quidfi-postgres  -n "$NAMESPACE" --ignore-not-found
    kubectl delete pvc -l app=quidfi-redis     -n "$NAMESPACE" --ignore-not-found
    kubectl delete namespace "$NAMESPACE" --ignore-not-found
    ok "StatefulSets, PVCs, and namespace deleted"
  else
    info "Postgres and Redis StatefulSets + PVCs preserved (data safe)."
    info "Add --all to also delete the database volumes."
  fi
}

k8s_print_urls() {
  local local_url="${1:-http://localhost:30080}"
  echo ""
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  kubectl get pods -n "$NAMESPACE"
  echo ""
  kubectl get svc  -n "$NAMESPACE"
  echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
  echo ""
  echo -e "${GREEN}${BOLD}Quidfi is running.${NC}"
  echo ""
  echo "  Local:   $local_url"
  [[ "$CLOUDFLARE" == true ]] && echo "  Remote:  https://quidfi.foundryinitiative.com"
  echo ""
  echo "Useful commands:"
  echo "  kubectl logs -f deploy/quidfi-backend  -n $NAMESPACE"
  echo "  kubectl logs -f deploy/quidfi-worker   -n $NAMESPACE"
  echo "  kubectl exec  deploy/quidfi-backend    -n $NAMESPACE -- uv run alembic current"
}

# ══════════════════════════════════════════════════════════════════════════════
# TARGET: docker  (plain docker compose)
# ══════════════════════════════════════════════════════════════════════════════

docker_deploy() {
  need docker
  load_env
  step "Starting Quidfi with Docker Compose"
  cd "$PROJECT_DIR"
  docker compose -f docker/docker-compose.yml rm -f -s 2>/dev/null || true
  docker compose -f docker/docker-compose.yml up --build -d --force-recreate --remove-orphans
  ok "Services started"
  echo ""
  echo -e "${GREEN}${BOLD}Quidfi is running.${NC}"
  echo "  http://localhost:5173  (frontend dev)"
  echo "  http://localhost:8000  (backend API)"
  echo "  http://localhost:8000/api/docs  (Swagger)"
  echo ""
  echo "Logs:  docker compose -f docker/docker-compose.yml logs -f"
}

docker_update() {
  need docker
  load_env
  step "Rebuilding and restarting containers"
  cd "$PROJECT_DIR"
  docker compose -f docker/docker-compose.yml up --build -d --force-recreate --remove-orphans
  ok "Containers updated"
}

docker_destroy() {
  need docker
  cd "$PROJECT_DIR"
  if [[ "$TEARDOWN_ALL" == true ]]; then
    step "Stopping containers and removing volumes"
    docker compose -f docker/docker-compose.yml down -v
    ok "Containers and volumes removed"
  else
    step "Stopping containers (volumes preserved)"
    docker compose -f docker/docker-compose.yml down
    ok "Containers stopped"
    info "Add --all to also remove volumes (deletes database data)."
  fi
}

# ══════════════════════════════════════════════════════════════════════════════
# TARGET: docker-k8s  (Docker Desktop built-in Kubernetes)
# ══════════════════════════════════════════════════════════════════════════════

docker_k8s_deploy() {
  need docker; need_kubectl
  build_images
  step "Creating namespace"
  kubectl apply -f "$K8S_DIR/namespace.yaml"
  ok "Namespace ready"
  k8s_create_secrets
  k8s_apply_all
  k8s_wait
  k8s_print_urls "http://localhost:30080"
}

docker_k8s_update() {
  need docker; need_kubectl
  build_images
  k8s_apply_config
  k8s_apply_runtime_support
  k8s_rolling_restart
  k8s_wait
  info "Updated at http://localhost:30080"
}

docker_k8s_destroy() {
  need_kubectl
  k8s_destroy
}

# ══════════════════════════════════════════════════════════════════════════════
# TARGET: kind
# ══════════════════════════════════════════════════════════════════════════════

kind_deploy() {
  need docker; need kind; need_kubectl
  build_images
  if ! kind get clusters 2>/dev/null | grep -qx "$KIND_CLUSTER"; then
    step "Creating Kind cluster '$KIND_CLUSTER'"
    kind create cluster --name "$KIND_CLUSTER"
    ok "Cluster created"
  else
    info "Using existing Kind cluster: $KIND_CLUSTER"
  fi
  load_kind
  step "Creating namespace"
  kubectl apply -f "$K8S_DIR/namespace.yaml"
  ok "Namespace ready"
  k8s_create_secrets
  k8s_apply_all
  k8s_wait
  k8s_print_urls "http://localhost:30080"
}

kind_update() {
  need docker; need kind; need_kubectl
  build_images
  load_kind
  k8s_apply_config
  k8s_apply_runtime_support
  k8s_rolling_restart
  k8s_wait
  info "Updated at http://localhost:30080"
}

kind_destroy() {
  if [[ "$DELETE_CLUSTER" == true ]]; then
    need kind
    step "Deleting Kind cluster '$KIND_CLUSTER'"
    kind delete cluster --name "$KIND_CLUSTER"
    ok "Cluster '$KIND_CLUSTER' deleted"
  else
    need_kubectl
    k8s_destroy
  fi
}

# ══════════════════════════════════════════════════════════════════════════════
# TARGET: minikube
# ══════════════════════════════════════════════════════════════════════════════

minikube_deploy() {
  need docker; need minikube; need_kubectl
  build_images
  if ! minikube status &>/dev/null 2>&1; then
    step "Starting Minikube"
    minikube start
    ok "Minikube started"
  else
    info "Minikube already running"
  fi
  load_minikube
  step "Creating namespace"
  kubectl apply -f "$K8S_DIR/namespace.yaml"
  ok "Namespace ready"
  k8s_create_secrets
  k8s_apply_all
  k8s_wait
  LOCAL_URL=$(minikube service quidfi-frontend -n "$NAMESPACE" --url 2>/dev/null | head -1 \
              || echo "http://$(minikube ip 2>/dev/null):30080")
  k8s_print_urls "$LOCAL_URL"
}

minikube_update() {
  need docker; need minikube; need_kubectl
  build_images
  load_minikube
  k8s_apply_config
  k8s_apply_runtime_support
  k8s_rolling_restart
  k8s_wait
  info "Updated."
}

minikube_destroy() {
  if [[ "$DELETE_CLUSTER" == true ]]; then
    need minikube
    step "Deleting Minikube cluster"
    minikube delete
    ok "Minikube cluster deleted"
  else
    need_kubectl
    k8s_destroy
  fi
}

# ══════════════════════════════════════════════════════════════════════════════
# Dispatch
# ══════════════════════════════════════════════════════════════════════════════

echo ""
echo -e "${BOLD}Quidfi ▸ ${COMMAND} ▸ ${TARGET}${NC}"

case "${TARGET}_${COMMAND}" in
  docker_deploy)         docker_deploy ;;
  docker_update)         docker_update ;;
  docker_destroy)        docker_destroy ;;

  docker-k8s_deploy)     docker_k8s_deploy ;;
  docker-k8s_update)     docker_k8s_update ;;
  docker-k8s_destroy)    docker_k8s_destroy ;;

  kind_deploy)           kind_deploy ;;
  kind_update)           kind_update ;;
  kind_destroy)          kind_destroy ;;

  minikube_deploy)       minikube_deploy ;;
  minikube_update)       minikube_update ;;
  minikube_destroy)      minikube_destroy ;;

  *) err "Unhandled combination: $COMMAND / $TARGET"; exit 1 ;;
esac
