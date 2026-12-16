import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pytest
import asyncio
from datetime import datetime
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import async_sessionmaker
from app.main import app
from app.core.database import engine, Base
from app.models.domain import Event, Seat, SeatStatus

@pytest.fixture(autouse=True, scope="function")
async def setup_database():
    """Automatically create tables and seed a test event and seat before each test."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    # Create an async session maker specifically for seeding test data
    TestSessionLocal = async_sessionmaker(bind=engine, expire_on_commit=False)

    async with TestSessionLocal() as session:
        event_id = "123e4567-e89b-12d3-a456-426614174000"
        seat_id = "123e4567-e89b-12d3-a456-426614174001"
        
        event = Event(id=event_id, name="Concert Test", date=datetime.utcnow(), total_seats=10)
        seat = Seat(id=seat_id, event_id=event_id, seat_number="A1", status=SeatStatus.AVAILABLE)
        
        session.add(event)
        session.add(seat)
        await session.commit()

    yield

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest.mark.anyio
async def test_concurrent_seat_booking():
    """
    Fires multiple parallel requests to reserve the exact same preferred seat simultaneously.
    Proves that PostgreSQL row-level locking (NOWAIT / SKIP LOCKED) 
    prevents double-bookings and handles race conditions correctly.
    """
    event_id = "123e4567-e89b-12d3-a456-426614174000"
    preferred_seat_id = "123e4567-e89b-12d3-a456-426614174001"
    
    concurrency_level = 10

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        
        async def attempt_reservation(user_num: int):
            user_id = f"123e4567-e89b-12d3-a456-4266141740{user_num:02d}"
            payload = {
                "event_id": event_id,
                "user_id": user_id,
                "preferred_seat_id": preferred_seat_id,
                "allow_any_seat": True
            }
            response = await client.post("/api/v1/bookings/reserve", json=payload)
            return response.status_code

        results = await asyncio.gather(*(attempt_reservation(i) for i in range(concurrency_level)))

    successes = results.count(200) + results.count(201)
    
    # The Ironclad Assertion: Exactly ONE user must succeed, the rest get locked out!
    assert successes == 1, f"CRITICAL: Race condition! Expected exactly 1 successful booking, but got {successes}. Results: {results}"
    print(f"Concurrency test passed! Exactly {successes} successful reservation out of {concurrency_level} concurrent requests.")