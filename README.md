# Webhook Testing Project

A Kubernetes-based webhook receiver for testing Alertmanager integration with alert routing and delivery verification.

## Overview

This project sets up a complete testing environment for validating Alertmanager webhook functionality. It consists of:

- **Alert Receiver Service**: A lightweight Flask application that accepts and logs webhook alerts from Alertmanager
- **Alertmanager**: Prometheus Alertmanager configured to send alerts to the webhook receiver
- **Kubernetes Deployment**: Complete YAML configuration for deploying both services in a Kubernetes cluster

## Project Structure

```
├── app.py                           # Flask webhook receiver application
├── Dockerfile                       # Container image definition for the webhook receiver
├── deployment.yaml                 # Kubernetes deployment for the webhook receiver
├── service.yaml                    # Kubernetes service definition for the webhook receiver
├── alertmanager-deployment.yaml    # Kubernetes deployment for Alertmanager
├── alertmanager-service.yaml       # Kubernetes service definition for Alertmanager
├── alertmanager.yml                # Alertmanager configuration file
└── README.md                        # This file
```

## Components

### 1. Webhook Receiver (`app.py`)

A minimal Flask application that listens for incoming webhook POST requests from Alertmanager.

**Features:**
- Runs on port 5000
- Logs all incoming alert headers and body content
- Returns HTTP 200 OK to acknowledge receipt

**Request Handling:**
- Accepts POST requests to the root path `/`
- Prints headers and payload for debugging
- Useful for testing alert delivery and payload structure

### 2. Docker Container (`Dockerfile`)

Container image based on `python:3.9-slim` that packages the webhook receiver application.

**Base Image Dependencies:**
- Python 3.9 slim
- Flask web framework

### 3. Kubernetes Deployment

#### Webhook Receiver Deployment (`deployment.yaml`)
- **Namespace**: `monitoring`
- **Replicas**: 1
- **Image**: `dorymon/webhook-receiver:latest`
- **Port**: 5000
- **Labels**: `app: webhook-receiver`

#### Webhook Service (`service.yaml`)
- **Type**: ClusterIP (default)
- **Namespace**: `monitoring`
- **Port Mapping**: 5000 → 5000
- **Selector**: Routes to `webhook-receiver` pods

#### Alertmanager Deployment (`alertmanager-deployment.yaml`)
- **Namespace**: `monitoring`
- **Replicas**: 1
- **Image**: `prom/alertmanager` (official Prometheus Alertmanager)
- **Port**: 9093
- **Config Source**: ConfigMap `alertmanager-config`
- **Mount Path**: `/etc/alertmanager`

#### Alertmanager Service (`alertmanager-service.yaml`)
- **Type**: ClusterIP (default)
- **Namespace**: `monitoring`
- **Port**: 9093

### 4. Alertmanager Configuration (`alertmanager.yml`)

Routes all alerts to a webhook receiver service within the cluster.

**Configuration Details:**
- **Global Route**: Directs to "webhook" receiver
- **Webhook URL**: `http://webhook-service.monitoring.svc:5000/`
- **Send Resolved**: Enabled (sends notification when alert resolves)

## Prerequisites

- Kubernetes cluster (1.16+)
- `kubectl` CLI configured to access your cluster
- `monitoring` namespace exists (or will be created during deployment)
- Docker (for building custom images)

## Setup & Deployment

### 1. Create the Monitoring Namespace

```bash
kubectl create namespace monitoring
```

### 2. Create Alertmanager ConfigMap

```bash
kubectl create configmap alertmanager-config \
  --from-file=alertmanager.yml \
  -n monitoring
```

### 3. Deploy Alertmanager

```bash
kubectl apply -f alertmanager-deployment.yaml
kubectl apply -f alertmanager-service.yaml
```

### 4. Deploy Webhook Receiver

```bash
kubectl apply -f deployment.yaml
kubectl apply -f service.yaml
```

### 5. Verify Deployment

```bash
# Check if pods are running
kubectl get pods -n monitoring

# Check services
kubectl get svc -n monitoring

# View pod logs
kubectl logs -f deployment/webhook-receiver -n monitoring
kubectl logs -f deployment/alertmanager -n monitoring
```

## Testing the Webhook

### 1. Port Forward to Alertmanager

```bash
kubectl port-forward -n monitoring svc/alertmanager 9093:9093
```

Then access the Alertmanager UI at `http://localhost:9093`

### 2. Send Test Alert via API

```bash
curl -X POST http://localhost:9093/api/v2/alerts \
  -H "Content-Type: application/json" \
  -d '[{
    "labels": {
      "alertname": "TestAlert",
      "severity": "critical"
    },
    "annotations": {
      "summary": "This is a test alert"
    }
  }]'
```

### 3. Check Webhook Receiver Logs

```bash
kubectl logs -f deployment/webhook-receiver -n monitoring
```

You should see the alert details printed in the logs, confirming the webhook was received.

## Usage Workflow

1. **Send alerts** to Alertmanager via its API or through connected monitoring systems
2. **Alertmanager evaluates** the alerts according to its routing rules
3. **Alert is forwarded** to the webhook receiver with full payload
4. **Webhook receiver logs** the alert headers and body for inspection
5. **Logs are viewable** via kubectl for verification and debugging

## ⚠️ Gotchas & Common Issues

### Alerts Not Appearing in Webhook Logs

**Issue**: After sending an alert to Alertmanager, the webhook receiver logs don't show the alert details.

**Root Cause**: Alertmanager implements alert grouping, flapping prevention, and wait timers by default. These settings introduce delays (typically 10-30 seconds) before alerts are sent to webhooks.

**Solution 1: Update Alertmanager Configuration (For Testing)**

Modify your `alertmanager.yml` to disable grouping delays for faster testing:

```yaml
global:
  resolve_timeout: 5m

route:
  receiver: "webhook"
  group_by: []
  group_wait: 0s
  group_interval: 10s
  repeat_interval: 12h

receivers:
  - name: "webhook"
    webhook_configs:
      - url: "http://webhook-service.monitoring.svc:5000/"
        send_resolved: true
```

**Key changes:**
- `group_by: []` - Don't group alerts
- `group_wait: 0s` - Send immediately instead of waiting 10s for more alerts
- `group_interval: 10s` - Re-evaluate grouping every 10s

Then update the ConfigMap:
```bash
kubectl create configmap alertmanager-config \
  --from-file=alertmanager.yml \
  -n monitoring \
  --dry-run=client -o yaml | kubectl apply -f -

# Restart Alertmanager pod to load new config
kubectl rollout restart deployment/alertmanager -n monitoring
```

**Solution 2: Check Webhook Connectivity**

Verify the webhook receiver is actually reachable from Alertmanager:

```bash
# From inside Alertmanager pod
kubectl exec -it deployment/alertmanager -n monitoring -- sh

# Test webhook connectivity
wget -O- http://webhook-service.monitoring.svc:5000/
# Should return: OK

# Or with curl
apt-get update && apt-get install -y curl
curl -X POST http://webhook-service.monitoring.svc:5000/ \
  -H "Content-Type: application/json" \
  -d '{}'
```

**Solution 3: Check Alertmanager Internal Logs**

```bash
# View Alertmanager's own logs for routing/sending issues
kubectl logs -f deployment/alertmanager -n monitoring | grep -i webhook
```

**Solution 4: Test with External Alert Source**

Instead of sending to the API, create a file-based alert source that Alertmanager can pick up immediately:

```bash
# Create a simple JSON alert file
cat > /tmp/alert.json << 'EOF'
[{"status":"firing","labels":{"alertname":"TestAlert","severity":"critical"},"annotations":{"summary":"Test alert"}}]
EOF

# Mount it and use file_sd_configs in Alertmanager (advanced usage)
```

### Verifying the Setup Works

1. **Tail both logs simultaneously**:
   ```bash
   # Terminal 1: Watch Alertmanager
   kubectl logs -f deployment/alertmanager -n monitoring
   
   # Terminal 2: Watch Webhook Receiver
   kubectl logs -f deployment/webhook-receiver -n monitoring
   ```

2. **Send test alert with verbose output**:
   ```bash
   curl -v -X POST http://localhost:9093/api/v2/alerts \
     -H "Content-Type: application/json" \
     -d '[{"labels":{"alertname":"TestAlert","severity":"critical"},"annotations":{"summary":"Test"}}]'
   
   # Wait 10-30 seconds (or faster if group_wait: 0s is set)
   # You should see the alert in the webhook receiver logs
   ```

3. **Check service connectivity** (optional):
   ```bash
   # From webhook receiver pod, verify it can reach itself
   kubectl exec -it deployment/webhook-receiver -n monitoring -- ping webhook-service.monitoring.svc
   ```

## Architecture Diagram

```
┌─────────────────────────┐
│  Alert Source           │
│  (Prometheus/etc)       │
└────────────┬────────────┘
             │
             ↓
┌─────────────────────────────────┐
│  Alertmanager Service (9093)    │
│  ┌───────────────────────────┐  │
│  │ AlertManager Container   │  │
│  │ Config: alertmanager.yml │  │
│  └───────────────────────────┘  │
└────────────┬────────────────────┘
             │
             ↓
┌─────────────────────────────────┐
│  Webhook Service (5000)         │
│  ┌───────────────────────────┐  │
│  │ Flask Receiver (app.py)  │  │
│  │ Logs: Headers + Body     │  │
│  └───────────────────────────┘  │
└─────────────────────────────────┘
```

## Cleaning Up

To remove all resources:

```bash
kubectl delete -f deployment.yaml -n monitoring
kubectl delete -f service.yaml -n monitoring
kubectl delete -f alertmanager-deployment.yaml -n monitoring
kubectl delete -f alertmanager-service.yaml -n monitoring
kubectl delete configmap alertmanager-config -n monitoring
kubectl delete namespace monitoring
```

## Troubleshooting

### Pods not starting?
- Check pod status: `kubectl describe pod <pod-name> -n monitoring`
- Check events: `kubectl get events -n monitoring`
- Verify image availability: `kubectl describe pod <pod-name> -n monitoring`

### Webhook not receiving alerts?
- **Main Issue**: By default, Alertmanager waits ~10s before sending alerts (grouping delay). See the **Gotchas & Common Issues** section above for solutions.
- Verify service DNS: `kubectl exec -it <pod-name> -n monitoring -- nslookup webhook-service.monitoring.svc`
- Check Alertmanager config is loaded: `kubectl logs deployment/alertmanager -n monitoring | grep -i route`
- Check webhook URL reachability from Alertmanager pod (see Gotchas section: "Solution 2")
- Verify webhook receiver is actually running: `kubectl get pods -n monitoring`
- Try waiting 30+ seconds after sending alert, then check logs
- Enable verbose logging in Alertmanager by checking logs: `kubectl logs deployment/alertmanager -n monitoring | grep -i webhook`

### Can't access Alertmanager UI?
- Use port-forward: `kubectl port-forward svc/alertmanager 9093:9093 -n monitoring`
- Check service exists: `kubectl get svc -n monitoring`

## Notes

- The webhook receiver is intentionally minimal for testing purposes
- Both services use ClusterIP (internal only) - expose with Ingress or port-forward for external access
- Alertmanager is configured to send both active alerts and resolved notifications
- Logs rotate based on container runtime - check persistent storage requirements for production use

## Files Reference

| File | Purpose |
|------|---------|
| `app.py` | Python Flask webhook receiver |
| `Dockerfile` | Container image definition |
| `deployment.yaml` | Webhook receiver K8s deployment |
| `service.yaml` | Webhook receiver K8s service |
| `alertmanager-deployment.yaml` | Alertmanager K8s deployment |
| `alertmanager-service.yaml` | Alertmanager K8s service |
| `alertmanager.yml` | Alertmanager routing configuration |
