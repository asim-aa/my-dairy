import os
from datetime import date
from pathlib import Path
from dotenv import load_dotenv
from langsmith import traceable
from langsmith.wrappers import wrap_openai
from openai import OpenAI
#importing stuff 

SRC = Path(__file__).resolve().parents[1]
load_dotenv(SRC / ".env")
#loading up stuff

client = wrap_openai(OpenAI(api_key=os.environ["OPENAI_LLM_API_KEY"]))
MODEL = os.environ["OPENAI_LLM_MODEL"]
SCHEMA = (SRC / "database" / "schema.sql").read_text()
#model setup

#sends prompt to OpenAi and gives system and user prompt 
def ask(system, user):
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    return (resp.choices[0].message.content or "").strip()

#generates query and polishes SQL output before delivering it
@traceable(name="text_to_sql")
def text_to_sql(question):
    sql = ask(f"Write one SQLite statement for this schema. Reply with SQL only, no markdown. Today is {date.today()}; dates are stored as YYYY-MM-DD text. Every row in tasks is a task. If the user says tasks, to-dos, chores, work or a word from another language such as kaam/kaams, they mean the whole table, not a keyword: never filter description by that word. The word kal means yesterday (date('now', '-1 day')).\n{SCHEMA}", question)
    return sql.strip("`").removeprefix("sql").strip()

# sends original question and database rows to AI, and returns a plain-English summary
@traceable(name="rows_to_text")
def rows_to_text(question, rows):
    return ask("Answer the question briefly using only the given rows.", f"Question: {question}\nRows: {rows}")
