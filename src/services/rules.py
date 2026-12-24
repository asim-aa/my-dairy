from datetime import date, timedelta

# Words that mean the whole tasks table, not a keyword to search for.
ALL_TASK_WORDS = ["tasks", "to-dos", "chores", "work", "kaam", "kaams"]


def day_facts(today=None):
    """Date facts for the model, computed here instead of guessed by the model."""
    today = today or date.today()
    yesterday = today - timedelta(days=1)
    return f'Today is {today.isoformat()}. The word "kal" means {yesterday.isoformat()}.'

# Words that name the list or a filter, not a subject. They are dropped from the search topic in code,
# so "tasks due today" or "done tasks" never pins the SQL to unrelated tasks.
NOT_A_SUBJECT = set(ALL_TASK_WORDS) | {
    "task", "assignments", "assignment", "duties", "jobs", "activities", "errands",
    "deadline", "deadlines", "done", "open", "closed", "overdue", "today", "pending",
}
