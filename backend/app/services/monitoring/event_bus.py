import asyncio
import time
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional

from app.database.mongodb import mongo_manager


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ExecutionEventBus:
    """Centralized execution-event tracker with SSE pub/sub and MongoDB persistence."""

    def __init__(self) -> None:
        self._queues: Dict[str, List[asyncio.Queue]] = {}
        self._mem_events: Dict[str, List[Dict[str, Any]]] = {}

    def subscribe(self, execution_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._queues.setdefault(execution_id, []).append(q)
        return q

    def unsubscribe(self, execution_id: str, q: asyncio.Queue) -> None:
        if execution_id in self._queues and q in self._queues[execution_id]:
            self._queues[execution_id].remove(q)

    async def emit(
        self,
        execution_id: str,
        event_type: str,
        source_node: str,
        destination_node: str,
        component_name: str,
        category: str,
        source_file: str,
        function_name: str,
        call_type: str = "internal_python",
        status: str = "completed",
        input_summary: str = "",
        output_summary: str = "",
        duration_ms: float = 0.0,
        api_method: Optional[str] = None,
        api_endpoint: Optional[str] = None,
        model_id: Optional[str] = None,
        token_usage: Optional[Dict[str, int]] = None,
        error: Optional[str] = None,
        parent_event_id: Optional[str] = None,
        condition: str = "",
    ) -> Dict[str, Any]:
        ts = _now_iso()
        event = {
            "execution_id": execution_id,
            "event_id": f"evt_{uuid.uuid4().hex[:10]}",
            "parent_event_id": parent_event_id,
            "event_type": event_type,
            "source_node": source_node,
            "destination_node": destination_node,
            "component_name": component_name,
            "category": category,
            "source_file": source_file,
            "function_name": function_name,
            "call_type": call_type,
            "api_method": api_method,
            "api_endpoint": api_endpoint,
            "status": status,
            "input_summary": str(input_summary)[:300],
            "output_summary": str(output_summary)[:300],
            "actual_start_time": ts,
            "actual_end_time": ts,
            "duration_ms": round(duration_ms, 2),
            "model_id": model_id,
            "token_usage": token_usage,
            "error": error,
            "condition": condition,
            "perf_ts": time.perf_counter(),
        }

        self._mem_events.setdefault(execution_id, []).append(event)
        while len(self._mem_events) > 200:
            oldest_key = next(iter(self._mem_events))
            if oldest_key != execution_id:
                self._mem_events.pop(oldest_key, None)
            else:
                break

        if mongo_manager.connected and mongo_manager.db is not None:
            try:
                await mongo_manager.db.execution_events.insert_one(dict(event))
            except Exception:
                from app.database.repository import repository
                repository.append_mem_event(execution_id, event)
        else:
            from app.database.repository import repository
            repository.append_mem_event(execution_id, event)

        for q in self._queues.get(execution_id, []):
            await q.put(event)

        return event

    async def get_events(self, execution_id: str) -> List[Dict[str, Any]]:
        if mongo_manager.connected and mongo_manager.db is not None:
            try:
                rows = await mongo_manager.db.execution_events.find(
                    {"execution_id": execution_id}, {"_id": 0}
                ).to_list(length=500)
                if rows:
                    return rows
            except Exception:
                pass
        from app.database.repository import repository
        persisted = repository.get_mem_events(execution_id)
        return persisted or self._mem_events.get(execution_id, [])

    async def stream(self, execution_id: str) -> AsyncIterator[Dict[str, Any]]:
        # First yield any already-recorded events so late subscribers don't miss them
        existing = await self.get_events(execution_id)
        seen_ids = set()
        for ev in existing:
            seen_ids.add(ev["event_id"])
            yield ev
            if ev["event_type"] in ("execution_completed", "execution_terminated"):
                return

        q = self.subscribe(execution_id)
        try:
            while True:
                ev = await asyncio.wait_for(q.get(), timeout=30.0)
                if ev["event_id"] in seen_ids:
                    continue
                seen_ids.add(ev["event_id"])
                yield ev
                if ev["event_type"] in ("execution_completed", "execution_terminated"):
                    break
        except asyncio.TimeoutError:
            return
        finally:
            self.unsubscribe(execution_id, q)


event_bus = ExecutionEventBus()
