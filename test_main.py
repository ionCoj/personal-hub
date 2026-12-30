import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_FILE", tmp_path / "test.db")
    main.create_table()
    return TestClient(main.app)


def test_add_task(client):
    # Act: add one task
    response = client.post("/tasks", json={"title": "Buy milk"})

    # Assert: it was created, and it is in the list
    assert response.status_code == 201
    tasks = client.get("/tasks").json()
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Buy milk"


def test_add_task_without_title(client):
    response = client.post("/tasks", json={})
    assert response.status_code == 422
    tasks = client.get("/tasks").json()
    assert tasks == []


def test_finish_task(client):
    client.post("/tasks", json={"title": "Buy milk"})
    client.post("/tasks", json={"title": "Call the bank"})

    response = client.patch("/tasks/1", json={"done": True})

    # Only task 1 is done; task 2 did not change
    assert response.status_code == 200
    tasks = client.get("/tasks").json()
    assert tasks[0]["done"] == 1
    assert tasks[1]["done"] == 0


def test_delete_task(client):
    client.post("/tasks", json={"title": "Buy milk"})
    client.post("/tasks", json={"title": "Call the bank"})

    response = client.delete("/tasks/1")

    # Only task 1 is gone; task 2 is still there
    assert response.status_code == 204
    tasks = client.get("/tasks").json()
    assert len(tasks) == 1
    assert tasks[0]["title"] == "Call the bank"


def test_delete_missing_task(client):
    response = client.delete("/tasks/999")
    assert response.status_code == 404


def test_task_goes_to_its_list(client):
    client.post("/tasks", json={"title": "Buy milk", "list_name": "Things to buy"})
    client.post("/tasks", json={"title": "Call the bank"})

    # The chosen list is saved; without one, the task goes to General
    tasks = client.get("/tasks").json()
    assert tasks[0]["list_name"] == "Things to buy"
    assert tasks[1]["list_name"] == "General"


def test_finish_missing_task(client):
    response = client.patch("/tasks/999", json={"done": True})
    assert response.status_code == 404
