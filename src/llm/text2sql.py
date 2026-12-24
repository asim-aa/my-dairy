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

llm = ChatOpenAI(model=os.environ["OPENAI_LLM_MODEL"], api_key=os.environ["OPENAI_LLM_API_KEY"], temperature=0)  # same question, same answer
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

#asks the model for the subject of the question, such as "demo", so the search compares only that word
TOPIC_INSTRUCTIONS = (
    "Reply with the word that names the subject of the tasks being asked about, plus its close "
    "synonyms, separated by spaces, such as 'demo presentation' or 'groceries food'. "
    "Reply with nothing if the question names no subject."
)

def topic_of(question):
    return ask(TOPIC_INSTRUCTIONS, question)

#generates query and polishes SQL output before delivering it
@traceable(name="text_to_sql")
def text_to_sql(question):
    # Two model calls: first the topic (for the search), then the SQL.
    similar = similar_tasks(topic_of(question))
    sql = ask(sql_instructions(similar), question)
    return sql.strip("`").removeprefix("sql").strip()

INTRO_INSTRUCTIONS = (
    "Reply with one short line that introduces the answer to the question. "
    "Do not list tasks and do not answer with any names."
)

# one bullet per row, written by code so no row can be left out: description: status, due date
def task_line(row):
    if len(row) != 7:  # SELECT * gives 7 columns; a query that picks some columns gets them joined as-is
        return "- " + ", ".join(str(value) for value in row)
    _id, description, due_date, _created_at, _assignee, _tags, status = row
    due = f"due {due_date}" if due_date else "(no due date)"
    return f"- {description}: {status}, {due}"

# the model writes the opening line; code writes the task lines from the rows
@traceable(name="rows_to_text")
def rows_to_text(question, rows):
    if not rows:
        return "No tasks found."
    intro = ask(INTRO_INSTRUCTIONS, f"Question: {question}")
    return intro + "\n" + "\n".join(task_line(row) for row in rows)
