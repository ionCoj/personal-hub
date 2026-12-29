import sqlite3

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()

DB_FILE = "hub.db"


def connect():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row  # lets us read columns by name
    return conn


def create_table():
    conn = connect()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            list_name TEXT NOT NULL,
            done INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.close()


create_table()


class TaskIn(BaseModel):
    title: str
    list_name: str = "General"


@app.get("/tasks")
def list_tasks():
    conn = connect()
    rows = conn.execute("SELECT * FROM tasks").fetchall()  # SQL: every column of every task
    conn.close()
    return [dict(row) for row in rows]


@app.post("/tasks", status_code=201)
def add_task(task: TaskIn):
    conn = connect()
    cursor = conn.execute(
        "INSERT INTO tasks (title, list_name) VALUES (?, ?)",
        (task.title, task.list_name),
    )
    conn.commit()
    new_id = cursor.lastrowid  # the id SQLite gave the new row
    conn.close()
    return {"id": new_id, "title": task.title, "list_name": task.list_name, "done": 0}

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