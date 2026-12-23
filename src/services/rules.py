from datetime import date, timedelta

# Words that mean the whole tasks table, not a keyword to search for.
ALL_TASK_WORDS = ["tasks", "to-dos", "chores", "work", "kaam", "kaams"]

# Words users say that mean the same as a word stored in a task description.
SYNONYMS = {"demo": "presentation"}


def synonym_facts():
    """Synonym pairs for the model, from the rules above."""
    return "; ".join(f'"{word}" means "{other}"' for word, other in SYNONYMS.items())


def day_facts(today=None):
    """Date facts for the model, computed here instead of guessed by the model."""
    today = today or date.today()
    yesterday = today - timedelta(days=1)
    return f'Today is {today.isoformat()}. The word "kal" means {yesterday.isoformat()}.'
