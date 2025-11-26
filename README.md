# Order Normalizer & Matcher

A production-ready backend service for ingesting orders, normalizing order lines, and matching them to a product catalog using multiple matching strategies (SKU, UPC, and fuzzy name matching).

## Features

- **Catalog Management**: Upload product catalogs via CSV
- **Order Processing**: Submit orders with async background job processing
- **Smart Matching**: Multi-strategy matching (SKU → UPC → fuzzy name)
- **Idempotency**: Prevent duplicate processing with idempotency keys
- **Observability**: Structured JSON logging and metrics endpoint
- **Error Handling**: Comprehensive error handling with correlation IDs
- **Testing**: Full test coverage (unit + integration tests)

## Architecture

- **Framework**: FastAPI (async Python web framework)
- **Database**: SQLite (async via aiosqlite) - easily switchable to PostgreSQL
- **ORM**: SQLAlchemy 2.0 (async)
- **Migrations**: Alembic
- **Matching**: RapidFuzz for fuzzy string matching
- **Metrics**: In-memory metrics (Prometheus-compatible format)

## Quick Start

### Prerequisites

- Python 3.8+
- pip

### Setup

1. **Clone and navigate to the project:**
   ```bash
   cd order-matcher
   ```

2. **Create and activate virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env if needed (defaults to SQLite)
   ```

5. **Run database migrations:**
   ```bash
   alembic upgrade head
   ```

6. **Start the server:**
   ```bash
   uvicorn app.main:app --reload
   ```

The API will be available at `http://localhost:8000`

- **Interactive API Docs**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/health
- **Metrics**: http://localhost:8000/metrics

## API Endpoints

### 1. Upload Catalog

Upload a CSV file with product catalog.

**Endpoint:** `POST /catalog`

**Request:**
```bash
curl -X POST "http://localhost:8000/catalog" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@catalog.csv"
```

**CSV Format:**
```csv
sku,name,upc
W-001,Widget Small,0001111111111
W-002,Widget Large,0002222222222
G-010,Gadget Pro,0003333333333
```

**Response:**
```json
{
  "message": "Catalog uploaded successfully",
  "rows_processed": 3,
  "rows_inserted": 3,
  "rows_skipped": 0
}
```

### 2. Submit Order

Submit an order for processing. Supports idempotency via `Idempotency-Key` header.

**Endpoint:** `POST /orders`

**Request:**
```bash
curl -X POST "http://localhost:8000/orders" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: my-unique-key-123" \
  -d '{
    "client_order_id": "ORDER-001",
    "lines": [
      {"sku": "w-001", "qty": 3},
      {"upc": "0003333333333", "qty": 1},
      {"name": "gadget pro", "qty": 2}
    ]
  }'
```

**Response:**
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "order_id": 1
}
```

**Note:** If the same request (same idempotency key + request hash) is submitted again, it returns the same `job_id` and `order_id` without creating duplicates.

### 3. Get Job Status

Check the status of a processing job.

**Endpoint:** `GET /jobs/{job_id}`

**Request:**
```bash
curl "http://localhost:8000/jobs/550e8400-e29b-41d4-a716-446655440000"
```

**Response:**
```json
{
  "status": "succeeded",
  "started_at": "2025-11-26T20:00:00",
  "finished_at": "2025-11-26T20:00:01",
  "error": null
}
```

**Status Values:** `queued`, `running`, `succeeded`, `failed`

### 4. Get Order Result

Retrieve the normalized order with matched products.

**Endpoint:** `GET /orders/{order_id}`

**Request:**
```bash
curl "http://localhost:8000/orders/1"
```

**Response:**
```json
{
  "order_id": 1,
  "client_order_id": "ORDER-001",
  "lines": [
    {
      "original": {"sku": "w-001", "qty": 3},
      "matched": {
        "sku": "W-001",
        "name": "Widget Small",
        "upc": "0001111111111",
        "confidence": 1.0,
        "match_strategy": "sku"
      }
    },
    {
      "original": {"upc": "0003333333333", "qty": 1},
      "matched": {
        "sku": "G-010",
        "name": "Gadget Pro",
        "upc": "0003333333333",
        "confidence": 1.0,
        "match_strategy": "upc"
      }
    },
    {
      "original": {"name": "gadget pro", "qty": 2},
      "matched": {
        "sku": "G-010",
        "name": "Gadget Pro",
        "upc": "0003333333333",
        "confidence": 0.95,
        "match_strategy": "fuzzy_name"
      }
    }
  ]
}
```

### 5. Get Metrics

Get application metrics (job counts, match rates, latency).

**Endpoint:** `GET /metrics`

**Response:**
```json
{
  "jobs_processed_total": 100,
  "jobs_by_status": {"succeeded": 95, "failed": 5},
  "matches_total": 250,
  "unmatched_lines": 10,
  "match_rate": 0.96,
  "matches_by_strategy": {
    "sku": 150,
    "upc": 70,
    "fuzzy_name": 30
  },
  "job_latency": {
    "p50_ms": 15.2,
    "p95_ms": 45.8,
    "p99_ms": 120.5,
    "count": 100
  }
}
```

## Matching Strategy

The system uses a **cascading matching strategy** with the following priority:

1. **SKU Match** (exact, case-insensitive)
   - Matches if provided SKU matches a product SKU (case-insensitive)

2. **UPC Match** (exact)
   - Matches if provided UPC matches a product UPC

3. **Fuzzy Name Match** (confidence ≥ 80%)
   - Uses RapidFuzz token sort ratio
   - Only matches if confidence ≥ 0.8 (80%)
   - Case-insensitive

**Example:**
- Input: `{"sku": "w-001", "upc": "0001111111111", "name": "widget"}` 
- Strategy: Matches by SKU (first priority), even though UPC and name also match

## Idempotency

The API supports idempotent requests via the `Idempotency-Key` header:

- **Same key + same request hash** → Returns existing `job_id` and `order_id`
- **Same key + different request hash** → Creates new order (different request)
- **No key** → Always creates new order

**Use Case:** Retry-safe order submission. If a client retries with the same idempotency key and request body, it gets the same response without creating duplicates.

## Testing

### Run All Tests

```bash
python -m pytest tests/ -v
```

### Test Coverage

- **Unit Tests**: Matching logic, idempotency utilities
- **Integration Tests**: End-to-end workflows

See [TESTING.md](TESTING.md) for detailed testing instructions.

## Project Structure

```
order-matcher/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app and endpoints
│   ├── models.py            # SQLAlchemy models
│   ├── schemas.py           # Pydantic schemas
│   ├── db.py                # Database configuration
│   ├── matching.py          # Matching logic
│   ├── worker.py            # Background job processor
│   ├── catalog_service.py   # Catalog upload service
│   ├── utils.py              # Utility functions
│   ├── logger.py            # Structured logging
│   └── metrics.py           # Metrics tracking
├── tests/
│   ├── __init__.py
│   ├── conftest.py          # Pytest fixtures
│   ├── test_matching.py     # Matching unit tests
│   ├── test_idempotency.py  # Idempotency tests
│   └── test_integration.py  # Integration tests
├── alembic/                 # Database migrations
├── .env.example             # Environment template
├── requirements.txt         # Python dependencies
├── pytest.ini              # Pytest configuration
├── README.md               # This file
├── DESIGN.md               # Design documentation
└── TESTING.md              # Testing guide
```

## Design Decisions

See [DESIGN.md](DESIGN.md) for detailed design documentation including:
- Database schema design
- Idempotency strategy
- Matching algorithm trade-offs
- Architecture decisions

## Production Considerations

### Database

The default setup uses SQLite for simplicity. For production:

1. Switch to PostgreSQL:
   ```bash
   DATABASE_URL=postgresql+asyncpg://user:pass@localhost/dbname
   ```

2. Update `app/db.py` if needed for connection pooling

### Logging

Structured JSON logs are output to stdout. In production:
- Use a log aggregation service (e.g., Datadog, ELK)
- Configure log rotation
- Set appropriate log levels

### Metrics

Metrics are currently in-memory. For production:
- Export to Prometheus
- Use a time-series database (e.g., InfluxDB)
- Add alerting thresholds

### Background Jobs

Currently uses `asyncio.create_task()` for background processing. For production:
- Use a proper job queue (e.g., Celery, RQ, or async task queue)
- Add retry logic
- Implement job prioritization

## License

This project is for interview/demonstration purposes.
