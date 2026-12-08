import logging
from typing import Optional
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class MongoDBManager:
    """Manages async PyMongo client, database handle, and index creation."""

    def __init__(self) -> None:
        self.client: Optional[AsyncMongoClient] = None
        self.db = None
        self.connected: bool = False
        self.last_error: str = ""

    async def connect(self) -> None:
        settings = get_settings()
        for attempt in range(2):
            try:
                self.client = AsyncMongoClient(
                    settings.mongodb_uri,
                    serverSelectionTimeoutMS=10000,
                    connectTimeoutMS=10000,
                )
                await self.client.admin.command("ping")
                self.db = self.client[settings.mongodb_database]
                await self._ensure_indexes()
                self.connected = True
                self.last_error = ""
                logger.info("Connected to MongoDB database '%s'", settings.mongodb_database)
                return
            except PyMongoError as exc:
                self.connected = False
                self.last_error = str(exc)
                if attempt == 0 and "resolution lifetime" in str(exc).lower():
                    continue
                logger.warning("MongoDB unavailable (%s); running with graceful fallback.", exc)
                return

    async def _ensure_indexes(self) -> None:
        if self.db is None:
            return
        await self.db.executions.create_index("execution_id", unique=True)
        await self.db.executions.create_index("created_at")
        await self.db.executions.create_index("status")
        await self.db.executions.create_index("complexity_level")
        await self.db.executions.create_index("selected_model")
        await self.db.execution_graphs.create_index("execution_id", unique=True)
        await self.db.execution_events.create_index("execution_id")
        await self.db.execution_events.create_index("event_type")
        await self.db.execution_events.create_index("actual_start_time")
        await self.db.routing_decisions.create_index("execution_id", unique=True)
        await self.db.routing_decisions.create_index("selected_model")
        await self.db.model_usage.create_index("execution_id")
        await self.db.model_usage.create_index("model_name")
        await self.db.confidence_evaluations.create_index("execution_id", unique=True)
        await self.db.escalation_events.create_index("execution_id")
        await self.db.computational_budgets.create_index("execution_id", unique=True)
        await self.db.documents.create_index("document_id", unique=True)
        await self.db.document_chunks.create_index("document_id")
        await self.db.benchmarks.create_index("benchmark_id", unique=True)
        await self.db.rag_evaluations.create_index("evaluation_id", unique=True)
        await self.db.recovery_events.create_index("execution_id")
        await self.db.recovery_events.create_index("timestamp")
        await self.db.recovery_events.create_index("event_type")
        await self.db.system_settings.create_index("key", unique=True)

    async def close(self) -> None:
        if self.client is not None:
            await self.client.close()
            self.connected = False


mongo_manager = MongoDBManager()
