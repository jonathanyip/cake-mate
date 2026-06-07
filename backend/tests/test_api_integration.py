import pytest

pytestmark = pytest.mark.asyncio


async def _login(client):
    response = await client.post("/api/auth/dev-login")
    assert response.status_code == 200
    token = response.json()["access_token"]
    client.headers.update({"Authorization": "Bearer " + token})
    return token


async def _create_wedding(client):
    response = await client.post(
        "/api/weddings",
        json={
            "couple_name_1": "Jamie",
            "couple_name_2": "Taylor",
            "date": "2026-10-10",
            "total_budget": "12000.00",
        },
    )
    assert response.status_code == 201
    return response.json()


async def test_health_check(async_client_noauth):
    response = await async_client_noauth.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy", "service": "cakemate-api"}


async def test_dev_login(async_client_noauth):
    token = await _login(async_client_noauth)
    weddings = await async_client_noauth.get("/api/weddings")

    assert token
    assert weddings.status_code == 200
    assert weddings.json() == []


async def test_create_wedding_api(async_client_noauth):
    await _login(async_client_noauth)

    response = await async_client_noauth.post(
        "/api/weddings",
        json={
            "couple_name_1": "Avery",
            "couple_name_2": "Blake",
            "location": "Napa Valley",
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["couple_name_1"] == "Avery"
    assert data["member_role"] == "owner"


async def test_list_weddings_api(async_client_noauth):
    await _login(async_client_noauth)
    wedding = await _create_wedding(async_client_noauth)

    response = await async_client_noauth.get("/api/weddings")

    assert response.status_code == 200
    assert response.json()[0]["id"] == wedding["id"]


async def test_add_guest_api(async_client_noauth):
    await _login(async_client_noauth)
    wedding = await _create_wedding(async_client_noauth)

    response = await async_client_noauth.post(
        f"/api/weddings/{wedding['id']}/guests",
        json={"name": "Alex Guest", "side": "bride", "head_count": 2},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Alex Guest"
    assert data["head_count"] == 2


async def test_get_guests_api(async_client_noauth):
    await _login(async_client_noauth)
    wedding = await _create_wedding(async_client_noauth)
    await async_client_noauth.post(
        f"/api/weddings/{wedding['id']}/guests",
        json={"name": "Alex Guest", "side": "bride"},
    )
    await async_client_noauth.post(
        f"/api/weddings/{wedding['id']}/guests",
        json={"name": "Sam Guest", "side": "groom"},
    )

    response = await async_client_noauth.get(f"/api/weddings/{wedding['id']}/guests")

    assert response.status_code == 200
    assert [guest["name"] for guest in response.json()] == ["Alex Guest", "Sam Guest"]


async def test_budget_overview_api(async_client_noauth):
    await _login(async_client_noauth)
    wedding = await _create_wedding(async_client_noauth)

    response = await async_client_noauth.get(f"/api/weddings/{wedding['id']}/budget")

    assert response.status_code == 200
    data = response.json()
    assert data["wedding_id"] == wedding["id"]
    assert data["total_budget"] == "12000.00"
    assert data["categories"] == []


async def test_add_default_budget_categories_api(async_client_noauth):
    await _login(async_client_noauth)
    wedding = await _create_wedding(async_client_noauth)

    response = await async_client_noauth.post(
        f"/api/weddings/{wedding['id']}/budget/default-categories",
    )

    assert response.status_code == 201
    categories = response.json()
    assert len(categories) == 10
    assert categories[0]["name"] == "Venue & Rentals"

    # Endpoint is idempotent and surfaces categories in the budget overview.
    overview = await async_client_noauth.get(f"/api/weddings/{wedding['id']}/budget")
    assert len(overview.json()["categories"]) == 10


async def test_add_vendor_api(async_client_noauth):
    await _login(async_client_noauth)
    wedding = await _create_wedding(async_client_noauth)

    response = await async_client_noauth.post(
        f"/api/weddings/{wedding['id']}/vendors",
        json={"name": "Bloom Florals", "category": "florist", "rating": 5},
    )

    assert response.status_code == 201
    assert response.json()["pipeline_status"] == "researching"


async def test_add_task_api(async_client_noauth):
    await _login(async_client_noauth)
    wedding = await _create_wedding(async_client_noauth)

    response = await async_client_noauth.post(
        f"/api/weddings/{wedding['id']}/tasks",
        json={"title": "Book venue", "phase": "12mo"},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Book venue"
    assert data["phase"] == "12mo"
    assert data["status"] == "not_started"


async def test_seating_api(async_client_noauth):
    await _login(async_client_noauth)
    wedding = await _create_wedding(async_client_noauth)
    guest_response = await async_client_noauth.post(
        f"/api/weddings/{wedding['id']}/guests",
        json={"name": "Seated Guest", "side": "bride", "head_count": 2},
    )
    guest_id = guest_response.json()["id"]
    patch_response = await async_client_noauth.patch(
        f"/api/weddings/{wedding['id']}/guests/{guest_id}",
        json={"rsvp_status": "attending"},
    )
    assert patch_response.status_code == 200
    table_response = await async_client_noauth.post(
        f"/api/weddings/{wedding['id']}/seating/tables",
        json={"name": "Table 1", "capacity": 6, "table_type": "round"},
    )
    table_id = table_response.json()["table"]["id"]
    assign_response = await async_client_noauth.post(
        f"/api/weddings/{wedding['id']}/seating/assign",
        json={"guest_id": guest_id, "table_id": table_id},
    )
    chart_response = await async_client_noauth.get(f"/api/weddings/{wedding['id']}/seating")

    assert assign_response.status_code == 201
    assert chart_response.status_code == 200
    assert chart_response.json()["summary"] == {
        "total_seated": 2,
        "total_attending": 2,
        "tables_count": 1,
    }


async def test_unauthorized_access(async_client_noauth):
    response = await async_client_noauth.get("/api/weddings")

    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"
