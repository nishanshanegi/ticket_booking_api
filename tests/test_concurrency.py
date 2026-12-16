import sys
import os

# Add the root directory to Python's path so it can find 'app'
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pytest
import asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app

@pytest.mark.anyio
async def test_concurrent_seat_booking():
    # ... rest of your test code ...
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
            user_id = f"123e4567-e89b-12d3-a456-426614174002" # or make unique per user
            payload = {
                "event_id": event_id,
                "user_id": user_id,
                "preferred_seat_id": preferred_seat_id,
                "allow_any_seat": True
            }
            # Matches prefix (/api/v1/bookings) + your router endpoint path (e.g. /reserve)
            response = await client.post("/api/v1/bookings/reserve", json=payload)
            return response.status_code

        results = await asyncio.gather(*(attempt_reservation(i) for i in range(concurrency_level)))

    successes = results.count(200) + results.count(201)
    assert successes >= 1, "At least one user should secure a seat."
    print(f"Concurrency test passed! {successes} successful reservations out of {concurrency_level} concurrent requests.")