from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_list_menu():
    response = client.get("/menu/")
    assert response.status_code == 200
    assert len(response.json()) == 3


def test_missing_item_returns_404():
    response = client.get("/menu/99")
    assert response.status_code == 404
    assert response.json() == {"detail": "Menu item not found"}


def test_create_order():
    response = client.post(
        "/orders/",
        json={
            "customer": {"name": "Sam"},
            "items": [{"name": "Croissant", "quantity": 2}],
        },
    )
    assert response.status_code == 201
    assert "order_id" in response.json()


def test_invalid_order_is_rejected():
    response = client.post(
        "/orders/",
        json={
            "customer": {"name": "S"},
            "items": [{"name": "Croissant", "quantity": 0}],
        },
    )
    assert response.status_code == 422
    assert len(response.json()["detail"]) == 2
