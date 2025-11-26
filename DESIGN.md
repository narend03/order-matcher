# Design Documentation

## Overview

The Order Normalizer & Matcher is a backend service that ingests orders, normalizes order lines, and matches them to a product catalog using multiple matching strategies. This document outlines the key design decisions, architecture, and trade-offs.

## Database Schema

### Core Tables

**`products`**
- `sku` (PK): Product SKU (case-insensitive matching)
- `name`: Product name (for fuzzy matching)
- `upc` (UNIQUE): Universal Product Code

**`orders`**
- `id` (PK): Auto-incrementing order ID
- `client_order_id` (UNIQUE): Client-provided order identifier
- `created_at`: Timestamp

**`order_lines`**
- `id` (PK): Auto-incrementing line ID
- `order_id` (FK): Reference to order
- `original` (JSON): Original input data (sku, upc, name, qty)
- `matched` (JSON): Matched product data (sku, name, upc, confidence, match_strategy) or null

**`jobs`**
- `id` (PK): UUID job identifier
- `order_id` (FK, UNIQUE): One job per order
- `status`: Enum (queued, running, succeeded, failed)
- `started_at`, `finished_at`: Timestamps
- `error`: Error message if failed

**`idempotency_keys`**
- `id` (PK): Auto-incrementing ID
- `idempotency_key`: Client-provided idempotency key
- `request_hash`: SHA-256 hash of request body
- `job_id`, `order_id`: References to created resources
- `created_at`: Timestamp
- Unique constraint on (`idempotency_key`, `request_hash`)

### Design Rationale

- **JSON columns**: Store flexible order line data without schema changes
- **Separate jobs table**: Track async processing independently from orders
- **Idempotency table**: Enable retry-safe operations without duplicating orders
- **Unique constraints**: Prevent data integrity issues (duplicate orders, duplicate UPCs)

## Matching Strategy

### Cascading Priority

1. **SKU Match** (highest priority)
   - Exact match, case-insensitive
   - Fast lookup via primary key
   - Highest confidence (1.0)

2. **UPC Match** (medium priority)
   - Exact match on unique UPC column
   - Fast lookup via unique index
   - High confidence (1.0)

3. **Fuzzy Name Match** (lowest priority)
   - Uses RapidFuzz token sort ratio
   - Scans all products (O(n) complexity)
   - Confidence threshold: ≥ 0.8 (80%)
   - Case-insensitive

### Trade-offs

**Pros:**
- Handles real-world data quality issues (typos, case variations)
- Prioritizes most reliable identifiers (SKU > UPC > name)
- Configurable confidence threshold

**Cons:**
- Fuzzy matching is O(n) - performance degrades with large catalogs
- No partial SKU/UPC matching (e.g., "W-001" won't match "W-001-A")
- Fixed confidence threshold (could be configurable per product category)

**Future Improvements:**
- Add caching for fuzzy matches
- Support partial/prefix matching for SKU/UPC
- Category-specific confidence thresholds
- Machine learning-based matching for complex cases

## Idempotency Strategy

### Implementation

1. **Request Hashing**: SHA-256 hash of request body (JSON, order-independent)
2. **Key + Hash Lookup**: Check if (`idempotency_key`, `request_hash`) exists
3. **Return Existing**: If found, return existing `job_id` and `order_id`
4. **Create New**: If not found, create order/job and store idempotency record

### Design Decisions

**Why request hash?**
- Allows same idempotency key for different requests
- Prevents accidental reuse of keys for different orders
- Order-independent hashing (JSON keys sorted) ensures consistency

**Why unique constraint on (key, hash)?**
- Prevents duplicate idempotency records
- Database-level enforcement of uniqueness
- Fast lookup via composite index

**Trade-offs:**
- **Pros**: Simple, database-enforced, works across restarts
- **Cons**: Idempotency records accumulate (could add TTL/cleanup)
- **Alternative**: Redis-based idempotency (faster, but requires Redis)

## Architecture

### Async Processing

- **FastAPI**: Async web framework for non-blocking I/O
- **Async SQLAlchemy**: Non-blocking database operations
- **Background Jobs**: `asyncio.create_task()` for fire-and-forget processing

**Trade-offs:**
- **Pros**: High concurrency, efficient resource usage
- **Cons**: In-memory task queue (lost on restart), no retry mechanism
- **Production Alternative**: Celery, RQ, or async task queue (e.g., ARQ)

### Database Choice

**Current: SQLite (async)**
- Simple setup, no external dependencies
- Good for development and small-scale production
- File-based, easy backups

**Production Recommendation: PostgreSQL**
- Better concurrency, connection pooling
- ACID guarantees, better for multi-user scenarios
- Supports JSON columns natively

### Error Handling

- **HTTP Status Codes**: 400 (validation), 404 (not found), 409 (conflict), 500 (server error)
- **Correlation IDs**: Every request gets unique ID for tracing
- **Structured Logging**: JSON logs with correlation IDs, event types, error context
- **Job Error Storage**: Failed jobs store error messages for debugging

## Observability

### Logging

- **Format**: Structured JSON
- **Fields**: timestamp, level, logger, message, correlation_id, event, job_id, order_id, error
- **Output**: stdout (for log aggregation services)

### Metrics

- **In-Memory**: Simple dictionary-based metrics
- **Exposed**: `/metrics` endpoint (Prometheus-compatible format)
- **Tracked**: Job counts, match rates, latency percentiles (p50, p95, p99)

**Trade-offs:**
- **Pros**: Simple, no external dependencies
- **Cons**: Metrics lost on restart, not suitable for distributed systems
- **Production Alternative**: Prometheus + Grafana, Datadog, CloudWatch

## Testing Strategy

### Unit Tests
- Matching logic (all strategies, edge cases)
- Idempotency utilities (hash generation, key lookup)

### Integration Tests
- End-to-end workflows (catalog upload → order → job → result)
- Idempotency in full flow
- Error handling scenarios

### Test Database
- In-memory SQLite for fast, isolated tests
- Fixtures for common test data
- Async test support via pytest-asyncio

## Security Considerations

### Current State
- No authentication/authorization (assumes internal service)
- Input validation via Pydantic schemas
- SQL injection protection via SQLAlchemy ORM

### Production Recommendations
- Add API key or OAuth2 authentication
- Rate limiting per client
- Input sanitization for CSV uploads
- HTTPS/TLS for all endpoints
- Secrets management for database credentials

## Scalability Considerations

### Current Limitations
- In-memory job queue (not distributed)
- Single-process background jobs
- SQLite not suitable for high concurrency
- Fuzzy matching O(n) complexity

### Scaling Path
1. **Database**: Migrate to PostgreSQL with connection pooling
2. **Job Queue**: Use distributed queue (Celery, RQ, or async queue)
3. **Caching**: Add Redis for product catalog caching
4. **Load Balancing**: Multiple FastAPI instances behind load balancer
5. **Fuzzy Matching**: Pre-index products, use vector search (e.g., Elasticsearch)

## Performance Characteristics

- **Catalog Upload**: O(n) where n = number of products
- **Order Submission**: O(1) - simple insert
- **SKU/UPC Matching**: O(1) - indexed lookup
- **Fuzzy Name Matching**: O(n) - full catalog scan
- **Job Processing**: O(m × n) where m = order lines, n = products (worst case)

**Typical Performance** (with 1000 products):
- Order submission: < 10ms
- SKU/UPC match: < 1ms
- Fuzzy name match: ~50-100ms (depends on catalog size)
- Full job processing: ~100-500ms (depends on number of lines)

## Future Enhancements

1. **Matching Improvements**
   - Partial SKU/UPC matching
   - Category-specific confidence thresholds
   - Machine learning-based matching

2. **Infrastructure**
   - Distributed job queue
   - Product catalog caching
   - Metrics export to Prometheus

3. **Features**
   - Batch order submission
   - Order history/querying
   - Product catalog versioning
   - Match confidence tuning per client

4. **Operations**
   - Health check improvements (database, job queue status)
   - Graceful shutdown
   - Database connection pooling configuration
   - Log rotation and archival

