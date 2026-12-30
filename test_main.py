from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_FILE", tmp_path / "test.db")
    main.create_tables()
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
    new_list = client.post("/lists", json={"name": "Things to buy"}).json()
    client.post("/tasks", json={"title": "Buy milk", "list_id": new_list["id"]})
    client.post("/tasks", json={"title": "Call the bank"})

    # The chosen list is saved; without one, the task goes to General
    tasks = client.get("/tasks").json()
    assert tasks[0]["list_name"] == "Things to buy"
    assert tasks[1]["list_name"] == "General"


def test_finish_missing_task(client):
    response = client.patch("/tasks/999", json={"done": True})
    assert response.status_code == 404


def test_task_in_missing_list(client):
    response = client.post("/tasks", json={"title": "Buy milk", "list_id": 999})
    assert response.status_code == 404
    assert client.get("/tasks").json() == []


def test_task_title_of_only_spaces(client):
    response = client.post("/tasks", json={"title": "   "})
    assert response.status_code == 422


def test_lists_show_open_tasks(client):
    buy = client.post(
        "/lists", json={"name": "Things to buy", "description": "Anything I need to buy"}
    ).json()
    client.post("/tasks", json={"title": "Buy milk", "list_id": buy["id"]})
    client.post("/tasks", json={"title": "Buy bread", "list_id": buy["id"]})
    client.patch("/tasks/1", json={"done": True})

    # Finished tasks are not counted, and an empty list shows 0
    lists = client.get("/lists").json()
    assert [(item["name"], item["open_tasks"]) for item in lists] == [
        ("General", 0),
        ("Things to buy", 1),
    ]
    assert lists[1]["description"] == "Anything I need to buy"


def test_two_lists_with_the_same_name(client):
    client.post("/lists", json={"name": "Things to buy"})
    response = client.post("/lists", json={"name": "Things to buy"})
    assert response.status_code == 409


def test_today_shows_due_and_overdue(client):
    today = date.today()

    def add(title, days, time=None):
        due = (today + timedelta(days=days)).isoformat()
        client.post("/tasks", json={"title": title, "due_date": due, "due_time": time})

    add("Tomorrow", 1)
    add("Today, no hour", 0)
    add("Today at 18:00", 0, "18:00")
    add("Today at 09:00", 0, "09:00")
    add("Yesterday", -1)
    add("Finished", 0)
    client.patch("/tasks/6", json={"done": True})
    client.post("/tasks", json={"title": "No date"})

    # Overdue first, then by hour, then tasks without an hour
    titles = [task["title"] for task in client.get("/tasks/today").json()]
    assert titles == ["Yesterday", "Today at 09:00", "Today at 18:00", "Today, no hour"]


def test_hour_without_a_date(client):
    response = client.post("/tasks", json={"title": "Call the bank", "due_time": "10:00"})
    assert response.status_code == 422


def test_midnight_is_a_real_hour(client):
    task = client.post(
        "/tasks",
        json={"title": "Fireworks", "due_date": "2026-12-31", "due_time": "00:00"},
    ).json()
    assert task["due_time"] == "00:00"
