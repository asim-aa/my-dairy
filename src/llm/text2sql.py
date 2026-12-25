import logging
import os
from pathlib import Path
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langsmith import traceable
from database.embeddings import similar_tasks
from services.rules import ALL_TASK_WORDS, NOT_A_SUBJECT, day_facts
#importing stuff

logger = logging.getLogger("my-dairy")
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
def sql_instructions():
    return SQL_PROMPT.format(task_words=", ".join(ALL_TASK_WORDS), day_facts=day_facts(), schema=SCHEMA)

#asks the model for the subject of the question, such as "demo", so the search compares only that word
TOPIC_INSTRUCTIONS = (
    "Reply with the word that names the subject of the tasks being asked about, plus its close "
    "synonyms, separated by spaces, such as 'demo presentation' or 'groceries food'. "
    "Words that only name the list or a filter are not a subject: tasks, kaam, kaams, to-dos, chores, "
    "work, jobs, done, open, overdue, today, a person's name, a date. For those, reply with nothing. "
    "Examples with no subject: 'Show tasks due in the last 7 days', 'Which tasks are done?', 'List my tasks'."
)

def topic_of(question):
    # The model names the subject; code drops list and filter words it may still include.
    words = ask(TOPIC_INSTRUCTIONS, question).split()
    return " ".join(word for word in words if word.lower() not in NOT_A_SUBJECT)

#generates query and polishes SQL output before delivering it
@traceable(name="text_to_sql")
def text_to_sql(question):
    # The search finds the subject's tasks. Code writes the id filter, so the model can't pick a subset.
    similar = similar_tasks(topic_of(question))
    if similar:
        logger.info("retrieved (id, score): %s", [(task_id, round(score, 2)) for task_id, _, score in similar])
        ids = ", ".join(str(task_id) for task_id, _, _ in similar)
        return f"SELECT * FROM tasks WHERE id IN ({ids});"
    # No subject found: the model writes the SQL from the rules.
    sql = ask(sql_instructions(), question)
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
