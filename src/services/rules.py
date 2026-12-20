from datetime import date, timedelta

# Words the user may type for a day, with the offset in days from today.
DAY_WORDS = {"kal": -1}  # kal = yesterday

# Words that mean the whole tasks table, not a keyword to search for.
ALL_TASK_WORDS = ["tasks", "to-dos", "chores", "work", "kaam", "kaams"]


def day_facts(today=None):
    """Return the date facts the model needs, computed here instead of guessed by the model."""
    today = today or date.today()
    facts = [f"Today is {today.isoformat()}."]
    for word, offset in DAY_WORDS.items():
        facts.append(f'The word "{word}" means {(today + timedelta(days=offset)).isoformat()}.')
    return " ".join(facts)


def task_words():
    return ", ".join(ALL_TASK_WORDS)
