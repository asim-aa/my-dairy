from llm.text2sql import rows_to_text, task_line


def test_task_line_shows_description_status_and_due_date():
    assert task_line((1, "Buy milk", "2026-12-23", "2026-12-20", "Sara", "groceries", "open")) == "- Buy milk: open, due 2026-12-23"


def test_task_line_says_when_there_is_no_due_date():
    assert task_line((4, "Write diary entry", None, "2026-12-20", None, None, "open")) == "- Write diary entry: open, (no due date)"


def test_task_line_handles_a_query_with_one_column():
    assert task_line(("Buy milk",)) == "- Buy milk"


def test_no_rows_gives_no_tasks_found_without_calling_the_model():
    assert rows_to_text("anything", []) == "No tasks found."
