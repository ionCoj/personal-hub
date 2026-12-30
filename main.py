import sqlite3
from datetime import date, time
from typing import Annotated

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, StringConstraints, model_validator

app = FastAPI()

DB_FILE = "hub.db"
GENERAL_LIST_ID = 1


def connect():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row  # lets us read columns by name
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite ignores foreign keys without this
    return conn


def create_tables():
    conn = connect()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS lists (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            description TEXT NOT NULL DEFAULT ''
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            list_id INTEGER NOT NULL REFERENCES lists (id),
            due_date TEXT,
            due_time TEXT,
            done INTEGER NOT NULL DEFAULT 0
        )
    """)
    # General always exists, so a task without a chosen list has a place to go
    conn.execute(
        "INSERT OR IGNORE INTO lists (id, name, description) VALUES (?, ?, ?)",
        (GENERAL_LIST_ID, "General", "Things to do with no specific subject"),
    )
    conn.commit()
    conn.close()


create_tables()


# Text that can't be empty or only spaces
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ListIn(BaseModel):
    name: Name
    description: str = ""


class TaskIn(BaseModel):
    title: Name
    list_id: int = GENERAL_LIST_ID
    due_date: date | None = None
    due_time: time | None = None

    @model_validator(mode="after")
    def time_needs_a_date(self):
        if self.due_time is not None and self.due_date is None:
            raise ValueError("due_time needs a due_date")
        return self


@app.get("/lists")
def list_lists():
    conn = connect()
    # LEFT JOIN keeps lists that have no open tasks; COUNT gives them 0
    rows = conn.execute("""
        SELECT lists.id, lists.name, lists.description, COUNT(tasks.id) AS open_tasks
        FROM lists
        LEFT JOIN tasks ON tasks.list_id = lists.id AND tasks.done = 0
        GROUP BY lists.id
        ORDER BY lists.id
    """).fetchall()
    conn.close()
    return [dict(row) for row in rows]


@app.post("/lists", status_code=201)
def add_list(new_list: ListIn):
    conn = connect()
    try:
        cursor = conn.execute(
            "INSERT INTO lists (name, description) VALUES (?, ?)",
            (new_list.name, new_list.description),
        )
        conn.commit()
    except sqlite3.IntegrityError:  # the name is UNIQUE
        raise HTTPException(status_code=409, detail="A list with this name already exists")
    finally:
        conn.close()
    return {"id": cursor.lastrowid, "name": new_list.name, "description": new_list.description}


# Every task together with the name of its list
SELECT_TASKS = """
    SELECT tasks.*, lists.name AS list_name
    FROM tasks JOIN lists ON lists.id = tasks.list_id
"""


@app.get("/tasks")
def list_tasks():
    conn = connect()
    rows = conn.execute(SELECT_TASKS + " ORDER BY tasks.id").fetchall()
    conn.close()
    return [dict(row) for row in rows]


@app.get("/tasks/today")
def list_today():
    """Open tasks from every list that are due today or overdue."""
    conn = connect()
    # Dates are saved as 2026-12-30, so comparing them as text gives the right order
    rows = conn.execute(
        SELECT_TASKS
        + """
        WHERE tasks.done = 0 AND tasks.due_date <= ?
        ORDER BY tasks.due_date, tasks.due_time IS NULL, tasks.due_time
        """,
        (date.today().isoformat(),),
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


@app.post("/tasks", status_code=201)
def add_task(task: TaskIn):
    due_date = task.due_date.isoformat() if task.due_date else None
    due_time = task.due_time.strftime("%H:%M") if task.due_time is not None else None
    conn = connect()
    try:
        cursor = conn.execute(
            "INSERT INTO tasks (title, list_id, due_date, due_time) VALUES (?, ?, ?, ?)",
            (task.title, task.list_id, due_date, due_time),
        )
        conn.commit()
        # Read it back, so the answer looks exactly like a task in GET /tasks
        row = conn.execute(
            SELECT_TASKS + " WHERE tasks.id = ?", (cursor.lastrowid,)
        ).fetchone()
    except sqlite3.IntegrityError:  # the foreign key: no list has this id
        raise HTTPException(status_code=404, detail="List not found")
    finally:
        conn.close()
    return dict(row)


class TaskUpdate(BaseModel):
    done: bool


@app.patch("/tasks/{task_id}")
def update_task(task_id: int, update: TaskUpdate):
    conn = connect()
    cursor = conn.execute(
        "UPDATE tasks SET done = ? WHERE id = ?",
        (update.done, task_id),
    )
    conn.commit()
    changed = cursor.rowcount  # how many rows the UPDATE changed
    conn.close()
    if changed == 0:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"id": task_id, "done": update.done}


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int):
    conn = connect()
    cursor = conn.execute(
        "DELETE FROM tasks WHERE id = ?",
        (task_id,),
    )
    conn.commit()
    changed = cursor.rowcount
    conn.close()
    if changed == 0:
        raise HTTPException(status_code=404, detail="Task not found")
