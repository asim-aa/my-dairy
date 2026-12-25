import logging
import sqlite3
import uuid

from fastapi import FastAPI, HTTPException
from langsmith import traceable
from pydantic import BaseModel

from database.database import execute_query
from llm.agent import run_agent
from llm.text2sql import rows_to_text, text_to_sql

logger = logging.getLogger("my-dairy")
app = FastAPI(title="my-dairy")


def query(sql, params=()):
    """Run a SQL statement through the database layer and return the rows."""
    return execute_query(sql, params)


def unlisted_tasks(answer, rows):
    """Task descriptions the answer mentions that were not in the rows. Should be empty."""
    shown = {row[1] if len(row) == 7 else row[0] for row in rows}  # 7 columns = SELECT *; else the description
    return [description for (description,) in query("SELECT description FROM tasks") if description in answer and description not in shown]


class UserRequest(BaseModel):
    prompt: str


@app.post("/chat")
@traceable(name="my-dairy-request")
def run_user_prompt(request: UserRequest):
    try:
        sql = text_to_sql(request.prompt)
        rows = query(sql)
        answer = rows_to_text(request.prompt, rows)
        extra = unlisted_tasks(answer, rows)
        if extra:  # warn only: the answer is still returned
            logger.warning("Answer names tasks that are not in the rows: %s", extra)
    except sqlite3.Error as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"answer": answer, "sql": sql}


class AgentRequest(BaseModel):
    prompt: str
    conversation_id: str | None = None  # send the id from the last answer to continue a conversation


@app.post("/agent")
@traceable(name="my-dairy-agent")
def run_agent_prompt(request: AgentRequest):
    conversation_id = request.conversation_id or uuid.uuid4().hex
    return {**run_agent(request.prompt, conversation_id), "conversation_id": conversation_id}
