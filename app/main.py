from fastapi import FastAPI
from app.db import engine
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.exc import SQLAlchemyError
import logging

logger = logging.getLogger("uvicorn")

app = FastAPI(title="Order Normalizer & Matcher")

@app.on_event("startup")
async def startup_event():
    logger.info("App startup...")
    # Here we could check DB connection
    async with engine.begin() as conn:
        await conn.run_sync(lambda _: None)
    logger.info("DB connection successful.")

@app.get("/health")
async def health():
    return {"status": "ok"}
