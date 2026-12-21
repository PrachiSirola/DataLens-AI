"""MongoDB connection and index setup via Motor."""

from motor.motor_asyncio import AsyncIOMotorClient
from app.config import settings
import logging

logger = logging.getLogger(__name__)


class Database:
    client: AsyncIOMotorClient = None
    db_name: str = settings.db_name

    async def connect(self):
        self.client = AsyncIOMotorClient(settings.mongodb_url, tz_aware=True)
        database = self.client[self.db_name]

        # Users indexes
        await database["users"].create_index("email", unique=True)
        await database["users"].create_index("role")
        await database["users"].create_index([("role", 1), ("last_active_at", 1)])

        # Sessions indexes
        await database["sessions"].create_index("session_id", unique=True)
        await database["sessions"].create_index("expires_at", expireAfterSeconds=0)

        # OTP verifications indexes
        await database["otp_verifications"].create_index("email", unique=True)
        await database["otp_verifications"].create_index(
            "expires_at", expireAfterSeconds=1800  # 30-min buffer after 5-min expiry
        )

        # Password reset tokens
        await database["password_resets"].create_index("token_hash", unique=True)
        await database["password_resets"].create_index("user_id", unique=True)
        await database["password_resets"].create_index("expires_at", expireAfterSeconds=0)

        logger.info("Database indexes created")

    async def disconnect(self):
        if self.client:
            self.client.close()


db = Database()


def get_db():
    """Return the Motor database instance (used by dataset_service etc.)."""
    return db.client[db.db_name]
