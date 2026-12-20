import sqlite3

from fastapi import FastAPI, HTTPException
from langsmith import traceable
from pydantic import BaseModel

from database.database import execute_query
from llm.text2sql import rows_to_text, text_to_sql

app = FastAPI(title="my-dairy")


def query(sql, params=()):
    """Run a SQL statement through the database layer and return the rows."""
    return execute_query(sql, params)


class UserRequest(BaseModel):
    prompt: str


@app.post("/request")
@traceable(name="my-dairy-request")
def run_user_prompt(request: UserRequest):
    try:
        sql = text_to_sql(request.prompt)
        rows = query(sql)
        answer = rows_to_text(request.prompt, rows)
    except sqlite3.Error as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"answer": answer, "sql": sql, "rows": rows}
