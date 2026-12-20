import os
from pathlib import Path
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langsmith import traceable
from services.rules import day_facts, task_words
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

#generates query and polishes SQL output before delivering it
@traceable(name="text_to_sql")
def text_to_sql(question):
    sql = ask(f"Write one SQLite statement for this schema. Reply with SQL only, no markdown. {day_facts()} Use these dates as YYYY-MM-DD literals. Every row in tasks is a task. These words mean the whole table, not a keyword: {task_words()}. Never filter description by them.\n{SCHEMA}", question)
    return sql.strip("`").removeprefix("sql").strip()

# sends original question and database rows to AI, and returns a plain-English summary
@traceable(name="rows_to_text")
def rows_to_text(question, rows):
    return ask("Answer the question briefly using only the given rows.", f"Question: {question}\nRows: {rows}")
