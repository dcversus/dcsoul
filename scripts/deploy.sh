#!/bin/bash

# DCMaidBot Deployment Script
# Comprehensive deployment automation for production environments

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
DEPLOY_ENV=${DEPLOY_ENV:-staging}
DOCKER_REGISTRY=${DOCKER_REGISTRY:-ghcr.io}
IMAGE_NAME=${IMAGE_NAME:-dcmaidbot}
VERSION=${VERSION:-latest}
NAMESPACE=${NAMESPACE:-dcmaidbot}

# Logging function
log() {
    echo -e "${BLUE}[$(date +'%Y-%m-%d %H:%M:%S')]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
    exit 1
}

warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

# Check prerequisites
check_prerequisites() {
    log "Checking prerequisites..."

    # Check if docker is installed
    if ! command -v docker &> /dev/null; then
        error "Docker is not installed"
    fi

    # Check if kubectl is installed (for Kubernetes deployment)
    if [[ "$USE_K8S" == "true" ]] && ! command -v kubectl &> /dev/null; then
        error "kubectl is not installed"
    fi

    # Check if helm is installed (for Helm charts)
    if [[ "$USE_HELM" == "true" ]] && ! command -v helm &> /dev/null; then
        error "Helm is not installed"
    fi

    # Check environment variables
    if [[ -z "$DATABASE_URL" ]]; then
        error "DATABASE_URL environment variable is not set"
    fi

    if [[ -z "$BOT_TOKEN" ]]; then
        warning "BOT_TOKEN is not set - bot features will be disabled"
    fi

    success "Prerequisites check completed"
}

# Build Docker image
build_image() {
    log "Building Docker image..."

    local full_image_name="${DOCKER_REGISTRY}/${IMAGE_NAME}:${VERSION}"

    # Build with build cache
    docker buildx build \
        --platform linux/amd64,linux/arm64 \
        --tag "${full_image_name}" \
        --cache-from type=gha \
        --cache-to type=gha,mode=max \
        --push \
        .

    success "Docker image built and pushed: ${full_image_name}"
}

# Run tests before deployment
run_tests() {
    log "Running pre-deployment tests..."

    # Run unit tests
    ./run.sh test-unit --coverage || error "Unit tests failed"

    # Run E2E tests
    ./run.sh test-e2e || error "E2E tests failed"

    # Run security scans
    if command -v trivy &> /dev/null; then
        log "Running security scan..."
        trivy image --exit-code 0 --severity HIGH,CRITICAL "${DOCKER_REGISTRY}/${IMAGE_NAME}:${VERSION}" || error "Security scan found critical vulnerabilities"
    fi

    success "All tests passed"
}

# Deploy with Docker Compose
deploy_docker_compose() {
    log "Deploying with Docker Compose..."

    # Set environment variables
    export DOCKER_REGISTRY=${DOCKER_REGISTRY}
    export IMAGE_NAME=${IMAGE_NAME}
    export VERSION=${VERSION}
    export DEPLOY_ENV=${DEPLOY_ENV}

    # Copy environment-specific compose file
    local compose_file="docker-compose.${DEPLOY_ENV}.yml"
    if [[ ! -f "$compose_file" ]]; then
        log "Using default monitoring compose file"
        compose_file="docker-compose.monitoring.yml"
    fi

    # Deploy or update
    if docker-compose -f "$compose_file" ps | grep -q "Up"; then
        log "Services already running, updating..."
        docker-compose -f "$compose_file" pull
        docker-compose -f "$compose_file" up -d --no-deps dcmaidbot
    else
        log "Starting services..."
        docker-compose -f "$compose_file" up -d
    fi

    success "Docker Compose deployment completed"
}

# Deploy to Kubernetes
deploy_kubernetes() {
    log "Deploying to Kubernetes..."

    # Create namespace if it doesn't exist
    kubectl create namespace "${NAMESPACE}" --dry-run=client -o yaml | kubectl apply -f -

    # Apply secrets
    kubectl apply -f k8s/secrets/ -n "${NAMESPACE}" || error "Failed to apply secrets"

    # Apply ConfigMaps
    kubectl apply -f k8s/configmaps/ -n "${NAMESPACE}" || error "Failed to apply configmaps"

    # Deploy with Helm if available
    if [[ "$USE_HELM" == "true" ]] && [[ -d "helm/dcmaidbot" ]]; then
        helm upgrade --install dcmaidbot helm/dcmaidbot \
            --namespace "${NAMESPACE}" \
            --set image.tag="${VERSION}" \
            --set environment="${DEPLOY_ENV}" \
            --wait \
            --timeout=10m
    else
        # Apply Kubernetes manifests
        kubectl apply -f k8s/ -n "${NAMESPACE}"

        # Wait for rollout
        kubectl rollout status deployment/dcmaidbot -n "${NAMESPACE}" --timeout=300s
    fi

    success "Kubernetes deployment completed"
}

# Health checks
health_checks() {
    log "Running health checks..."

    local health_url=""
    local max_attempts=30
    local attempt=1

    # Determine health check URL based on deployment method
    if [[ "$USE_K8S" == "true" ]]; then
        # Get service URL from Kubernetes
        health_url=$(kubectl get svc dcmaidbot -n "${NAMESPACE}" -o jsonpath='{.status.loadBalancer.ingress[0].ip}' 2>/dev/null || echo "")
        if [[ -n "$health_url" ]]; then
            health_url="http://${health_url}/health"
        else
            # Use port-forward for local testing
            kubectl port-forward svc/dcmaidbot 8080:8080 -n "${NAMESPACE}" &
            local port_forward_pid=$!
            sleep 5
            health_url="http://localhost:8080/health"
        fi
    else
        health_url="http://localhost:8080/health"
    fi

    # Wait for service to be healthy
    while [[ $attempt -le $max_attempts ]]; do
        if curl -f -s "$health_url" > /dev/null; then
            success "Health check passed"
            break
        fi

        if [[ $attempt -eq $max_attempts ]]; then
            error "Health check failed after $max_attempts attempts"
        fi

        log "Health check attempt $attempt/$max_attempts failed, retrying in 10 seconds..."
        sleep 10
        ((attempt++))
    done

    # Clean up port-forward if used
    if [[ -n "$port_forward_pid" ]]; then
        kill $port_forward_pid 2>/dev/null || true
    fi
}

# Rollback function
rollback() {
    log "Initiating rollback..."

    if [[ "$USE_K8S" == "true" ]]; then
        kubectl rollout undo deployment/dcmaidbot -n "${NAMESPACE}"
        kubectl rollout status deployment/dcmaidbot -n "${NAMESPACE}" --timeout=300s
    else
        # Get previous image tag
        local previous_tag=$(docker images --format "table {{.Repository}}:{{.Tag}}" | grep "${DOCKER_REGISTRY}/${IMAGE_NAME}" | head -2 | tail -1 | cut -d':' -f2)

        if [[ -n "$previous_tag" ]]; then
            export VERSION="$previous_tag"
            docker-compose -f "docker-compose.${DEPLOY_ENV}.yml" up -d --no-deps dcmaidbot
        else
            error "No previous image found for rollback"
        fi
    fi

    success "Rollback completed"
}

# Cleanup function
cleanup() {
    log "Cleaning up..."

    # Remove old Docker images (keep last 5 versions)
    docker images --format "table {{.Repository}}:{{.Tag}}" | grep "${DOCKER_REGISTRY}/${IMAGE_NAME}" | tail -n +6 | awk '{print $1":"$2}' | xargs -r docker rmi -f

    success "Cleanup completed"
}

# Main deployment flow
main() {
    log "Starting DCMaidBot deployment to ${DEPLOY_ENV}..."

    # Handle command line arguments
    case "${1:-deploy}" in
        "build")
            check_prerequisites
            build_image
            ;;
        "test")
            run_tests
            ;;
        "deploy")
            check_prerequisites
            run_tests
            build_image

            if [[ "$USE_K8S" == "true" ]]; then
                deploy_kubernetes
            else
                deploy_docker_compose
            fi

            health_checks
            cleanup
            ;;
        "rollback")
            rollback
            ;;
        "health")
            health_checks
            ;;
        "cleanup")
            cleanup
            ;;
        *)
            echo "Usage: $0 {build|test|deploy|rollback|health|cleanup}"
            echo "Environment variables:"
            echo "  DEPLOY_ENV: deployment environment (staging|production)"
            echo "  DOCKER_REGISTRY: Docker registry URL"
            echo "  IMAGE_NAME: Docker image name"
            echo "  VERSION: Image version/tag"
            echo "  USE_K8S: Use Kubernetes deployment (true|false)"
            echo "  USE_HELM: Use Helm charts (true|false)"
            echo "  NAMESPACE: Kubernetes namespace"
            exit 1
            ;;
    esac

    success "Deployment process completed successfully!"
}

# Trap to handle cleanup on exit
trap 'cleanup' EXIT

# Run main function with all arguments
main "$@"
