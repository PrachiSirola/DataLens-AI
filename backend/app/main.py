"""FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database import db
from app.routes import auth, dashboard, datasets, query
from app.services.auth_service import cleanup_stale_guests
from app.services.dataset_service import fail_interrupted_uploads

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def _guest_cleanup_loop():
    """Periodically clean up stale guest accounts."""
    while True:
        try:
            await cleanup_stale_guests(max_age_days=7)
        except Exception as e:
            logger.error(f"Guest cleanup error: {e}")
        await asyncio.sleep(6 * 3600)  # Every 6 hours


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown."""
    # Connect to MongoDB
    await db.connect()
    logger.info("MongoDB connected")
    await fail_interrupted_uploads()

    # Start guest cleanup task
    cleanup_task = asyncio.create_task(_guest_cleanup_loop())

    yield

    # Shutdown
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass
    await db.disconnect()
    logger.info("MongoDB disconnected")


app = FastAPI(
    title="DataLens AI",
    description="Your Intelligent Data Analyst",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routes
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(datasets.router)
app.include_router(query.router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
