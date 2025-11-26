# Order Matcher

Backend for order ingestion, normalization, matching, and job tracking.

## Setup

1. Create and activate a virtualenv:
   python3 -m venv .venv
   source .venv/bin/activate
  
2. Install dependencies:
    pip install -r requirements.txt
   
3. Copy `.env.example` to `.env`:
    cp .env.example .env
   
4. Run database migrations:
    alembic upgrade head
   
5. Run the app:
    uvicorn app.main:app --reload

## Testing

See [TESTING.md](TESTING.md) for detailed testing instructions.

Quick test:
1. Start server: `uvicorn app.main:app --reload`
2. Open browser to: `http://localhost:8000/docs` (interactive API docs)
3. Upload `catalog.csv` via POST /catalog
4. Submit an order via POST /orders
5. Check job status via GET /jobs/{job_id}
6. Get results via GET /orders/{order_id}
   