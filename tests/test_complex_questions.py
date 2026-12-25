import os
import sqlite3

import pytest

from test_chat import ALL_TASKS, assert_answer_names

# Questions written by the model (item 6), then adjusted to fit the sample data:
# names not in the data were swapped, status and count questions were dropped.
# Each expected answer is a reference SQL query written by hand, not taken from the model.
COMPLEX_QUESTIONS = [
    ("Show tasks assigned to Sara due in the next 5 days",
     "SELECT description FROM tasks WHERE assignee = 'Sara' "
     "AND due_date BETWEEN date('now','localtime') AND date('now','localtime','+5 day')"),
    ("Kaunse tasks mere hain jinka deadline aaj ke baad hai?",
     "SELECT description FROM tasks WHERE due_date > date('now','localtime')"),
    ("List tasks with no due date and no assignee",
     "SELECT description FROM tasks WHERE due_date IS NULL AND assignee IS NULL"),
    ("Show tasks assigned to Ali that are overdue",
     "SELECT description FROM tasks WHERE assignee = 'Ali' AND due_date < date('now','localtime')"),
    ("Show Maya's tasks due today or earlier",
     "SELECT description FROM tasks WHERE assignee = 'Maya' AND due_date <= date('now','localtime')"),
    ("Which tasks with no assignee have a deadline in the next 10 days?",
     "SELECT description FROM tasks WHERE assignee IS NULL "
     "AND due_date BETWEEN date('now','localtime') AND date('now','localtime','+10 day')"),
    ("Show tasks due from 2 days ago to 5 days from now",
     "SELECT description FROM tasks "
     "WHERE due_date BETWEEN date('now','localtime','-2 day') AND date('now','localtime','+5 day')"),
    ("Which tasks assigned to Sara or Ali have no deadline?",
     "SELECT description FROM tasks WHERE assignee IN ('Sara', 'Ali') AND due_date IS NULL"),
    ("Show tasks due in the last 7 days, including today",
     "SELECT description FROM tasks "
     "WHERE due_date BETWEEN date('now','localtime','-7 day') AND date('now','localtime')"),
    ("Maya ko kaunse tasks assign hue hain?",
     "SELECT description FROM tasks WHERE assignee = 'Maya'"),
]


@pytest.mark.live
@pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to call OpenAI")
@pytest.mark.parametrize("prompt, reference_sql", COMPLEX_QUESTIONS)
def test_live_complex_questions(client, prompt, reference_sql):
    # Descriptions are longer than task names ("Buy milk from the supermarket..."), so map each one back to its name.
    rows = sqlite3.connect(os.environ["MY_DAIRY_DB"]).execute(reference_sql).fetchall()
    expected = {name for name in ALL_TASKS for (description,) in rows if description.startswith(name)}
    resp = client.post("/chat", json={"prompt": prompt})
    assert resp.status_code == 200
    assert_answer_names(resp, expected)
