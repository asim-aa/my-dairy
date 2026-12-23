import os
from pathlib import Path
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langsmith import traceable
from database.embeddings import similar_tasks
from services.rules import ALL_TASK_WORDS, day_facts
#importing stuff

SRC = Path(__file__).resolve().parents[1]
load_dotenv(SRC / ".env")
#loading up stuff

llm = ChatOpenAI(model=os.environ["OPENAI_LLM_MODEL"], api_key=os.environ["OPENAI_LLM_API_KEY"])
SCHEMA = (SRC / "database" / "schema.sql").read_text()
SQL_PROMPT = (SRC / "llm" / "sys_prompt.md").read_text()
#model setup

#sends prompt to OpenAi and gives system and user prompt
def ask(system, user):
    resp = llm.invoke([SystemMessage(content=system), HumanMessage(content=user)])
    return (resp.content or "").strip()

#fills the placeholders in sys_prompt.md; the values come from services/rules.py and schema.sql
def sql_instructions(similar):
    listing = ", ".join(f"{task_id} ({description})" for task_id, description in similar) or "none"
    return SQL_PROMPT.format(
        task_words=", ".join(ALL_TASK_WORDS), day_facts=day_facts(), similar=listing, schema=SCHEMA
    )

#generates query and polishes SQL output before delivering it
@traceable(name="text_to_sql")
def text_to_sql(question):
    sql = ask(sql_instructions(similar_tasks(question)), question)
    return sql.strip("`").removeprefix("sql").strip()

ANSWER_INSTRUCTIONS = (
    "Answer the question using only the given rows. "
    "Each row is a task: id, description, due_date, created_at, assignee, status. "
    "Start with one short line. Then give one bullet per row: "
    "- description: status, due YYYY-MM-DD or (no due date) when due_date is null. "
    "If there are no rows, reply exactly: No tasks found."
)

# sends original question and database rows to AI, and returns a formatted summary
@traceable(name="rows_to_text")
def rows_to_text(question, rows):
    return ask(ANSWER_INSTRUCTIONS, f"Question: {question}\nRows: {rows}")
