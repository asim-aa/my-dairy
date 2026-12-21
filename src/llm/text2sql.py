import os
from pathlib import Path
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langsmith import traceable
from services.rules import ALL_TASK_WORDS, day_facts
#importing stuff

SRC = Path(__file__).resolve().parents[1]
load_dotenv(SRC / ".env")
#loading up stuff

llm = ChatOpenAI(model=os.environ["OPENAI_LLM_MODEL"], api_key=os.environ["OPENAI_LLM_API_KEY"])
SCHEMA = (SRC / "database" / "schema.sql").read_text()
#model setup

#sends prompt to OpenAi and gives system and user prompt
def ask(system, user):
    resp = llm.invoke([SystemMessage(content=system), HumanMessage(content=user)])
    return (resp.content or "").strip()

#builds the instructions for writing SQL; the rules come from services/rules.py
def sql_instructions():
    return "\n".join([
        "You turn a question about a to-do list into one SQLite SELECT statement.",
        "Reply with the SQL only: no markdown, no explanation.",
        "",
        "Rules:",
        "1. Every row in tasks is a task. These words mean all tasks, so select every row with no filter: "
        f"{', '.join(ALL_TASK_WORDS)}. Never filter description by them.",
        "2. Filter by date only when the question names a day. "
        f"{day_facts()} Write dates as YYYY-MM-DD literals, not date() functions.",
        "3. due_date is the deadline, and NULL means no deadline. created_at is when the task was added, so do not use it for deadlines.",
        "",
        "Schema:",
        SCHEMA,
    ])

#generates query and polishes SQL output before delivering it
@traceable(name="text_to_sql")
def text_to_sql(question):
    sql = ask(sql_instructions(), question)
    return sql.strip("`").removeprefix("sql").strip()

# sends original question and database rows to AI, and returns a plain-English summary
@traceable(name="rows_to_text")
def rows_to_text(question, rows):
    return ask("Answer the question briefly using only the given rows.", f"Question: {question}\nRows: {rows}")
