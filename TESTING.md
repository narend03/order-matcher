# Testing Guide

## Quick Start

1. **Start the server:**
   ```bash
   source .venv/bin/activate
   uvicorn app.main:app --reload
   ```
   
   The server will start at `http://localhost:8000`

2. **Access interactive API docs:**
   Open your browser to: `http://localhost:8000/docs`
   
   This gives you a Swagger UI where you can test all endpoints interactively!

---

## Testing Methods

### Method 1: FastAPI Interactive Docs (Easiest)

1. Start the server (see above)
2. Go to `http://localhost:8000/docs`
3. Click on any endpoint to expand it
4. Click "Try it out"
5. Fill in the request body/parameters
6. Click "Execute"
7. See the response!

### Method 2: Using curl (Command Line)

See examples below.

### Method 3: Using Python requests

See examples below.

---

## Step-by-Step Test Flow

### Step 1: Upload Catalog

**Using curl:**
```bash
curl -X POST "http://localhost:8000/catalog" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@catalog.csv"
```

**Using FastAPI docs:**
- Go to `/docs`
- Click on `POST /catalog`
- Click "Try it out"
- Click "Choose File" and select `catalog.csv`
- Click "Execute"

**Expected response:**
```json
{
  "message": "Catalog uploaded successfully",
  "rows_processed": 3,
  "rows_inserted": 3,
  "rows_skipped": 0
}
```

---

### Step 2: Submit an Order

**Using curl:**
```bash
curl -X POST "http://localhost:8000/orders" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: test-123" \
  -d '{
    "client_order_id": "A-10001",
    "lines": [
      {"sku": "w-001", "qty": 3},
      {"upc": "0003333333333", "qty": 1},
      {"name": "gadget pro", "qty": 2},
      {"name": "widgit smol", "qty": 1}
    ]
  }'
```

**Using FastAPI docs:**
- Go to `/docs`
- Click on `POST /orders`
- Click "Try it out"
- Fill in the request body (see example above)
- Add header: `Idempotency-Key: test-123`
- Click "Execute"

**Expected response:**
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "order_id": 1
}
```

**Save the `job_id` and `order_id` for next steps!**

---

### Step 3: Check Job Status

**Using curl:**
```bash
# Replace JOB_ID with the job_id from Step 2
curl "http://localhost:8000/jobs/JOB_ID"
```

**Using FastAPI docs:**
- Go to `/docs`
- Click on `GET /jobs/{job_id}`
- Enter the `job_id` from Step 2
- Click "Execute"

**Expected response (initially):**
```json
{
  "status": "queued"
}
```

**Wait a few seconds, then check again. Expected (after processing):**
```json
{
  "status": "succeeded",
  "started_at": "2024-01-01T12:00:00",
  "finished_at": "2024-01-01T12:00:05",
  "error": null
}
```

---

### Step 4: Get Order Results

**Using curl:**
```bash
# Replace ORDER_ID with the order_id from Step 2
curl "http://localhost:8000/orders/ORDER_ID"
```

**Using FastAPI docs:**
- Go to `/docs`
- Click on `GET /orders/{order_id}`
- Enter the `order_id` from Step 2
- Click "Execute"

**Expected response:**
```json
{
  "order_id": 1,
  "client_order_id": "A-10001",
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
        "confidence": 1.0,
        "match_strategy": "fuzzy_name"
      }
    },
    {
      "original": {"name": "widgit smol", "qty": 1},
      "matched": {
        "sku": "W-001",
        "name": "Widget Small",
        "upc": "0001111111111",
        "confidence": 0.85,
        "match_strategy": "fuzzy_name"
      }
    }
  ]
}
```

---

### Step 5: Test Idempotency

**Submit the same order again with the same Idempotency-Key:**
```bash
curl -X POST "http://localhost:8000/orders" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: test-123" \
  -d '{
    "client_order_id": "A-10001",
    "lines": [
      {"sku": "w-001", "qty": 3},
      {"upc": "0003333333333", "qty": 1},
      {"name": "gadget pro", "qty": 2},
      {"name": "widgit smol", "qty": 1}
    ]
  }'
```

**Expected:** Should return the **same** `job_id` and `order_id` as Step 2 (no duplicate created!)

---

## Using Python requests (Alternative)

Create a file `test_endpoints.py`:

```python
import requests
import time

BASE_URL = "http://localhost:8000"

# 1. Upload catalog
with open("catalog.csv", "rb") as f:
    response = requests.post(f"{BASE_URL}/catalog", files={"file": f})
    print("Catalog upload:", response.json())

# 2. Submit order
order_data = {
    "client_order_id": "A-10001",
    "lines": [
        {"sku": "w-001", "qty": 3},
        {"upc": "0003333333333", "qty": 1},
        {"name": "gadget pro", "qty": 2},
        {"name": "widgit smol", "qty": 1}
    ]
}
response = requests.post(
    f"{BASE_URL}/orders",
    json=order_data,
    headers={"Idempotency-Key": "test-123"}
)
result = response.json()
print("Order submitted:", result)
job_id = result["job_id"]
order_id = result["order_id"]

# 3. Check job status
time.sleep(2)  # Wait a bit for processing
response = requests.get(f"{BASE_URL}/jobs/{job_id}")
print("Job status:", response.json())

# 4. Get order results
response = requests.get(f"{BASE_URL}/orders/{order_id}")
print("Order results:", response.json())
```

Run it:
```bash
source .venv/bin/activate
python test_endpoints.py
```

---

## Troubleshooting

**Server won't start:**
- Make sure virtualenv is activated
- Check that port 8000 is not in use
- Verify database exists: `ls -la order_matcher.db`

**Import errors:**
- Make sure you're in the project root directory
- Verify all dependencies are installed: `pip install -r requirements.txt`

**Database errors:**
- Run migrations: `alembic upgrade head`
- Check `.env` file exists and has correct `DATABASE_URL`

**Job stuck in "queued":**
- Check server logs for errors
- Verify background worker is running (should be automatic with asyncio)

