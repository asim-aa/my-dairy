from datetime import date

from database.database import execute_query
from database.embeddings import scored_tasks, select_related

# Tools are the only things an agent may do. The model asks for a tool by name; this code checks the
# arguments and runs it. The model never writes SQL here: the SQL is fixed, and values go in as parameters.


PRONOUNS = {"my", "me", "mine", "myself", "i", "mere", "mera"}  # words that stand for the user, not a name in the data


def search_tasks(topic: str):
    """Find tasks about a subject, such as 'demo'. Returns the related tasks with their similarity score."""
    related = select_related(scored_tasks(topic))
    return [{"id": task_id, "description": description, "score": round(score, 2)} for task_id, description, score in related]


def query_tasks(ids: list[int] | None = None, status: str | None = None, assignee: str | None = None,
                due_from: str | None = None, due_to: str | None = None):
    """List tasks. Every argument is optional and narrows the result. Dates are YYYY-MM-DD, both ends included."""
    if status not in (None, "open", "closed"):
        raise ValueError("status must be 'open' or 'closed'")
    if assignee and assignee.lower() in PRONOUNS:  # "my tasks" names nobody, so it is no filter
        assignee = None
    if assignee:
        known = [name for (name,) in execute_query("SELECT DISTINCT assignee FROM tasks WHERE assignee IS NOT NULL")]
        if assignee.lower() not in [name.lower() for name in known]:  # the error goes back to the model, which can try again
            raise ValueError(f"No assignee named '{assignee}'. Assignees are: {', '.join(known)}")
    where, params = [], []
    if ids:
        where.append(f"id IN ({', '.join('?' * len(ids))})")
        params += ids
    if status:
        where.append("status = ?")
        params.append(status)
    if assignee:
        where.append("assignee = ? COLLATE NOCASE")
        params.append(assignee)
    if due_from:
        where.append("due_date >= ?")
        params.append(due_from)
    if due_to:
        where.append("due_date <= ?")
        params.append(due_to)
    sql = "SELECT id, description, due_date, assignee, tags, status FROM tasks"
    if where:
        sql += " WHERE " + " AND ".join(where)
    columns = ("id", "description", "due_date", "assignee", "tags", "status")
    return [dict(zip(columns, row)) for row in execute_query(sql + " ORDER BY id", params)]


def run_select(sql: str):
    """Fallback for a question the other tools cannot answer. Runs one read-only SELECT and returns the rows."""
    # SQLite refuses to run two statements at once, so a SELECT here cannot be followed by a write.
    if not sql.lstrip().lower().startswith("select"):
        raise ValueError("only SELECT is allowed")
    return execute_query(sql)


# Write tools. The agent loop never runs these when the model asks: it stores the request and waits for the
# user to say yes (see agent.py). Only the confirmed request reaches these functions.

def get_task(task_id):
    """The description of a task, or an error if the id does not exist."""
    rows = execute_query("SELECT description FROM tasks WHERE id = ?", (task_id,))
    if not rows:
        raise ValueError(f"No task with id {task_id}")
    return rows[0][0]


def complete_task(task_id: int):
    """Mark a task as done (status closed). The user is asked to confirm first."""
    description = get_task(task_id)
    execute_query("UPDATE tasks SET status = 'closed' WHERE id = ?", (task_id,))
    return f"Marked '{description}' as done"


def reschedule_task(task_id: int, due_date: str):
    """Change a task's deadline to a date written YYYY-MM-DD. The user is asked to confirm first."""
    description = get_task(task_id)
    date.fromisoformat(due_date)  # rejects anything that is not a real date
    execute_query("UPDATE tasks SET due_date = ? WHERE id = ?", (due_date, task_id))
    return f"Moved '{description}' to {due_date}"
