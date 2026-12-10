import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from datetime import date
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.services.queues import QueueSnapshot, snapshot_from_engine

RoomKey = tuple[UUID, date]
FeedEvent = QueueSnapshot | None


@dataclass
class Room:
    inboxes: set[asyncio.Queue[FeedEvent]] = field(default_factory=set)
    last: FeedEvent = None
    task: asyncio.Task | None = None


class QueueFeed:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.rooms: dict[RoomKey, Room] = {}

    @asynccontextmanager
    async def subscribe(self, shop_id: UUID, day: date) -> AsyncIterator[asyncio.Queue[FeedEvent]]:
        key = (shop_id, day)
        room = self.rooms.get(key)
        if room is None:
            room = self.rooms[key] = Room()
            room.task = asyncio.create_task(self.poll(room, key))
        inbox = asyncio.Queue[FeedEvent](maxsize=1)
        room.inboxes.add(inbox)
        if room.last is not None:
            inbox.put_nowait(room.last)
        try:
            yield inbox
        finally:
            room.inboxes.remove(inbox)
            if not room.inboxes:
                del self.rooms[key]
                room.task.cancel()
                with suppress(asyncio.CancelledError):
                    await room.task

    async def poll(self, room: Room, key: RoomKey) -> None:
        while True:
            try:
                snapshot = await asyncio.to_thread(snapshot_from_engine, self.engine, *key)
            except (HTTPException, SQLAlchemyError):
                snapshot = None
            if snapshot is None or snapshot != room.last:
                room.last = snapshot
                for inbox in room.inboxes:
                    if inbox.full():
                        inbox.get_nowait()
                    inbox.put_nowait(snapshot)
            await asyncio.sleep(1)
