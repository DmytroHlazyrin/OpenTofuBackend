# Observability Stack

## Overview

OpenTofu Backend includes a complete observability stack:

- **Prometheus** - Metrics collection and storage
- **Grafana** - Metrics visualization
- **Jaeger** - Distributed tracing
- **OpenTelemetry** - Unified instrumentation standard

## Access

| Service | URL | Credentials | Description |
|---------|-----|-------------|-------------|
| Prometheus | http://localhost:9090 | - | Metrics storage and queries |
| Jaeger UI | http://localhost:16686 | - | Distributed tracing UI |
| Grafana | http://localhost:3000 | `admin` / `admin` | Metrics dashboards |
| Application Metrics | http://localhost:8000/metrics | - | Prometheus metrics endpoint |

## Architecture

```
┌─────────────────┐
│   Application   │
│   (FastAPI)     │
│                 │
│  - Prometheus   │──────▶ Prometheus (metrics)
│    /metrics     │
│                 │
│  - OpenTelemetry│──────▶ Jaeger (traces via OTLP)
│    OTLP Export  │
└─────────────────┘
         │
         ▼
    Grafana (queries Prometheus)
```

## Configuration

### Environment Variables

```bash
# OpenTelemetry
OTEL_SERVICE_NAME=OpenTofu HTTP Backend
OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4317

# Prometheus
PROMETHEUS_PORT=8001

# Jaeger
JAEGER_AGENT_HOST=localhost
JAEGER_AGENT_PORT=6831
```

See `env.example` for complete configuration.

## Metrics

### Automatic HTTP Metrics

Collected via `prometheus-fastapi-instrumentator`:

- `http_requests_total` - Total request counter
- `http_request_duration_seconds` - Request duration histogram
- `http_requests_in_progress` - Current requests gauge

### Custom Metrics Example

```python
from prometheus_client import Counter, Histogram

# Counter
state_ops = Counter(
    'state_operations_total',
    'Total state operations',
    ['operation', 'status']
)

# Histogram
state_size = Histogram(
    'state_size_bytes',
    'State file size',
    buckets=[1024, 10240, 102400, 1048576]
)
```

## Distributed Tracing

### Automatic Instrumentation

OpenTelemetry automatically instruments:

- **FastAPI** - HTTP requests/responses
- **SQLAlchemy** - Database queries (if configured)

### Trace Attributes

- `http.method` - HTTP method
- `http.url` - Request URL
- `http.status_code` - Response status
- `http.route` - FastAPI route pattern
- `service.name` - Service name
- `service.version` - Application version

### Viewing Traces

1. Open http://localhost:16686
2. Select service: `OpenTofu HTTP Backend`
3. Select operation (e.g., `POST /{state_id}`)
4. Click "Find Traces"
5. Click trace for details

## Grafana Dashboards

### OpenTofu HTTP Backend Dashboard

Auto-loaded from `grafana/dashboards/opentofu-backend.json`:

1. **HTTP Request Rate** - RPS per endpoint
2. **Total Requests/sec** - Overall RPS gauge
3. **Request Duration** - p50 & p95 latency
4. **HTTP Status Codes** - 2xx/4xx/5xx distribution
5. **Error Rate** - 5xx error count
6. **Requests per Minute** - RPM metric
7. **Backend Status** - Service health
8. **Avg Response Time** - Mean latency

## Troubleshooting

### Prometheus Target Down

```bash
# Check targets
curl http://localhost:9090/api/v1/targets | jq

# Test metrics endpoint
curl http://localhost:8000/metrics
```

### Jaeger Not Showing Traces

```bash
# Check Jaeger services
curl http://localhost:16686/api/services | jq

# Check application logs
docker compose logs app | grep -i "otlp\|trace"

# Verify environment
docker compose exec app env | grep OTEL
```

### Grafana No Data

1. Check Prometheus datasource:
   - Settings → Data Sources → Prometheus
   - URL: `http://prometheus:9090`

2. Verify Prometheus is scraping:
   ```bash
   curl 'http://localhost:9090/api/v1/query?query=up'
   ```

3. Refresh or reimport dashboard

## Production Configuration

### OpenTelemetry Sampling

Default: 100% sampling (all traces collected)

For production, configure sampling rate:

```python
from opentelemetry.sdk.trace.sampling import TraceIdRatioBased

# Sample 10% of traces
sampler = TraceIdRatioBased(0.1)
tracer_provider = TracerProvider(sampler=sampler, resource=resource)
```

### Prometheus Retention

Default: 15 days

Change in `docker-compose.yml`:

```yaml
prometheus:
  command:
    - '--storage.tsdb.retention.time=30d'  # 30 days
```

## Best Practices

1. **Metrics**:
   - Use labels for categorization (status, endpoint)
   - Avoid high cardinality label combinations
   - Use histograms for latency, counters for events

2. **Traces**:
   - Add custom spans for important operations
   - Include useful attributes (user_id, state_id)
   - Configure sampling for production

3. **Dashboards**:
   - Group related metrics
   - Use variables for filtering
   - Configure auto-refresh (5-30s)

4. **Alerts**:
   - Alert on critical metrics (error rate, latency)
   - Use different severity levels
   - Integrate with notification channels

## Extensions

### Adding Grafana Loki (Logs)

```yaml
# docker-compose.yml
loki:
  image: grafana/loki:latest
  ports:
    - "3100:3100"
```

### Adding Alertmanager

```yaml
alertmanager:
  image: prom/alertmanager:latest
  ports:
    - "9093:9093"
  volumes:
    - ./alertmanager.yml:/etc/alertmanager/alertmanager.yml
```

### Adding Sentry

```bash
# .env
SENTRY_DSN=https://your-dsn@sentry.io/project-id
```

Sentry will automatically capture exceptions and errors.

## References

- [Prometheus Documentation](https://prometheus.io/docs/)
- [Jaeger Documentation](https://www.jaegertracing.io/docs/)
- [OpenTelemetry Python](https://opentelemetry.io/docs/instrumentation/python/)
- [Grafana Documentation](https://grafana.com/docs/)
