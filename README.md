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
   