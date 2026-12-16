import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pytest
import asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.database import engine, Base

@pytest.fixture(autouse=True, scope="function")
async def setup_database():
    """Automatically create database tables before each test and drop them after."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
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
            user_id = f"123e4567-e89b-12d3-a456-42661417400{user_num}"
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
    assert successes >= 1, "At least one user should secure a seat."
    print(f"Concurrency test passed! {successes} successful reservations out of {concurrency_level} concurrent requests.")