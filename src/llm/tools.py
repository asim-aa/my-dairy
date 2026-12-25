from database.database import execute_query
from database.embeddings import scored_tasks, select_related

# Tools are the only things an agent may do. The model asks for a tool by name; this code checks the
# arguments and runs it. The model never writes SQL here: the SQL is fixed, and values go in as parameters.


def search_tasks(topic):
    """Find tasks about a subject, such as 'demo'. Returns the related tasks with their similarity score."""
    related = select_related(scored_tasks(topic))
    return [{"id": task_id, "description": description, "score": round(score, 2)} for task_id, description, score in related]


def query_tasks(ids=None, status=None, assignee=None, due_from=None, due_to=None):
    """List tasks. Every argument is optional and narrows the result. Dates are YYYY-MM-DD, both ends included."""
    if status not in (None, "open", "closed"):
        raise ValueError("status must be 'open' or 'closed'")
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
