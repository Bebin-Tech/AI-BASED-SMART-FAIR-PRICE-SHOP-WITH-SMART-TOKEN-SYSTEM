import asyncio
from contextlib import suppress
from datetime import date
from typing import NamedTuple
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.booking import ShopOperator, own_booking
from app.api.customer import Customer
from app.api.dependencies import DB, check_shop_access, resolve_principal
from app.models.booking import TokenBooking
from app.models.identity import Role
from app.schemas.queue import CustomerQueue, FinishService, OperatorQueue
from app.services import bookings, queues

router = APIRouter(prefix="/api/v1", tags=["live queues"])


@router.get("/shops/{shop_id}/queue")
def operator_queue(shop_id: UUID, operator: ShopOperator, db: DB, response: Response) -> OperatorQueue:
    response.headers["Cache-Control"] = "no-store"
    now = bookings.now_utc()
    return queues.read_snapshot(db, shop_id, bookings.service_today(now), now).operator()


@router.get("/customer/bookings/{token_id}/queue")
def customer_queue(token_id: UUID, customer: Customer, db: DB, response: Response) -> CustomerQueue:
    response.headers["Cache-Control"] = "no-store"
    booking, _, shop = own_booking(db, customer, token_id)
    return queues.read_snapshot(db, shop.id, booking.service_date, bookings.now_utc()).customer(token_id)


@router.post("/shops/{shop_id}/queue/call-next")
def call_next(shop_id: UUID, operator: ShopOperator, db: DB) -> OperatorQueue:
    return queues.call_next(db, shop_id, operator.user.id)


@router.post("/shops/{shop_id}/queue/{entry_id}/finish")
def finish_service(shop_id: UUID, entry_id: UUID, data: FinishService, operator: ShopOperator, db: DB) -> OperatorQueue:
    return queues.finish_service(db, shop_id, entry_id, data, operator.user.id)


class RoomBinding(NamedTuple):
    shop_id: UUID
    day: date


def identify_room(socket: WebSocket, token: str, shop_id: UUID | None, booking_id: UUID | None) -> RoomBinding:
    settings = socket.app.state.settings
    with Session(socket.app.state.engine) as db:
        principal = resolve_principal(db, settings.jwt_secret, token)
        if shop_id is not None:
            check_shop_access(shop_id, principal, db)
            return RoomBinding(shop_id, bookings.service_today(bookings.now_utc()))
        if principal.user.role != Role.CUSTOMER:
            raise HTTPException(403, "Access denied")
        booking = db.execute(select(TokenBooking.shop_id, TokenBooking.service_date).where(
            TokenBooking.id == booking_id, TokenBooking.customer_id == principal.user.id,
        )).one_or_none()
        if booking is None:
            raise HTTPException(404, "Token not found")
        bookings.shop_for_booking(db, booking.shop_id)
        return RoomBinding(booking.shop_id, booking.service_date)


async def stream(socket: WebSocket, *, shop_id: UUID | None = None, booking_id: UUID | None = None) -> None:
    settings = socket.app.state.settings
    origin = socket.headers.get("origin")
    scheme = "https" if socket.url.scheme == "wss" else "http"
    same_origin = f"{scheme}://{socket.url.netloc}"
    if origin and origin != same_origin and origin not in settings.cors_origins:
        await socket.close(code=4403)
        return
    await socket.accept()
    if len(settings.jwt_secret.encode()) < 32:
        await socket.close(code=1011)
        return

    try:
        first_frame = await asyncio.wait_for(socket.receive(), timeout=5)
        if first_frame["type"] == "websocket.disconnect":
            return
        token = first_frame.get("text", "")
        if not token or len(token) > 2048:
            await socket.close(code=4401)
            return
        binding = await asyncio.to_thread(identify_room, socket, token, shop_id, booking_id)
        clock = asyncio.get_running_loop().time
        recheck_at = clock() + 10
        async with socket.app.state.queue_feed.subscribe(*binding) as inbox:
            disconnected = asyncio.create_task(socket.receive())
            try:
                while True:
                    queued = asyncio.create_task(inbox.get())
                    try:
                        finished, _ = await asyncio.wait(
                            {queued, disconnected}, timeout=max(0, recheck_at - clock()),
                            return_when=asyncio.FIRST_COMPLETED,
                        )
                        if disconnected in finished:
                            if disconnected.result()["type"] != "websocket.disconnect":
                                await socket.close(code=4400)
                            return
                        if clock() >= recheck_at:
                            renewed = await asyncio.to_thread(identify_room, socket, token, shop_id, booking_id)
                            if renewed != binding:
                                await socket.close(code=1012)
                                return
                            recheck_at = clock() + 10
                        if not queued.done():
                            await socket.send_json({"type": "heartbeat"})
                            continue
                        snapshot = queued.result()
                        if snapshot is None:
                            raise HTTPException(503, "Queue is unavailable")
                        view = snapshot.operator() if booking_id is None else snapshot.customer(booking_id)
                        await socket.send_json({"type": "snapshot", "queue": view.model_dump(mode="json")})
                    finally:
                        if not queued.done():
                            queued.cancel()
                            with suppress(asyncio.CancelledError):
                                await queued
            finally:
                disconnected.cancel()
                with suppress(asyncio.CancelledError):
                    await disconnected
    except WebSocketDisconnect:
        return
    except TimeoutError:
        await socket.close(code=4401)
    except HTTPException as error:
        await socket.close(code={401: 4401, 403: 4403, 404: 4404}.get(error.status_code, 1011))


@router.websocket("/ws/queues/shops/{shop_id}")
async def operator_stream(socket: WebSocket, shop_id: UUID) -> None:
    await stream(socket, shop_id=shop_id)


@router.websocket("/ws/queues/bookings/{token_id}")
async def customer_stream(socket: WebSocket, token_id: UUID) -> None:
    await stream(socket, booking_id=token_id)
