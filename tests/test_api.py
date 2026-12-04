import asyncio

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from database import get_session
from main import app
from models import Base


@pytest.fixture
async def client(tmp_path):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        poolclass=NullPool,
        connect_args={"timeout": 30},
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async def override():
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


async def create_recipe(client):
    response = await client.post(
        "/recipes",
        json={
            "name": "Окрошка",
            "cook_time_minutes": 25,
            "description": "Нарезать и смешать.",
            "ingredients": [{"name": "Квас"}, {"name": "Огурец"}],
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


@pytest.mark.asyncio
async def test_create_list_detail(client):
    rid = await create_recipe(client)
    response = await client.get("/recipes")
    assert response.status_code == 200
    assert any(item["id"] == rid for item in response.json())
    for expected in (1, 2):
        response = await client.get(f"/recipes/{rid}")
        assert response.status_code == 200
        assert response.json()["views"] == expected


@pytest.mark.asyncio
async def test_concurrent_views(client):
    rid = await create_recipe(client)
    responses = await asyncio.gather(
        *(client.get(f"/recipes/{rid}") for _ in range(10))
    )
    assert all(response.status_code == 200 for response in responses)
    assert sorted(response.json()["views"] for response in responses) == list(range(1, 11))
    response = await client.get(f"/recipes/{rid}")
    assert response.json()["views"] == 11


@pytest.mark.asyncio
async def test_pagination_and_missing_recipe(client):
    first = await create_recipe(client)
    second = await create_recipe(client)
    assert (await client.get("/recipes?limit=1")).json()[0]["id"] == first
    assert (await client.get("/recipes?limit=1&offset=1")).json()[0]["id"] == second
    assert (await client.get("/recipes?limit=0")).status_code == 422
    assert (await client.get("/recipes/999999")).status_code == 404
