from llm import text2sql
from llm.text2sql import rows_to_text, task_line
from server.sever import unlisted_tasks


def test_task_line_shows_description_status_and_due_date():
    assert task_line((1, "Buy milk", "2026-12-23", "2026-12-20", "Sara", "groceries", "open")) == "- Buy milk: open, due 2026-12-23"


def test_task_line_says_when_there_is_no_due_date():
    assert task_line((4, "Write diary entry", None, "2026-12-20", None, None, "open")) == "- Write diary entry: open, (no due date)"


def test_task_line_handles_a_query_with_one_column():
    assert task_line(("Buy milk",)) == "- Buy milk"


def test_no_rows_gives_no_tasks_found_without_calling_the_model():
    assert rows_to_text("anything", []) == "No tasks found."


def test_subject_found_pins_the_sql_to_the_ids(monkeypatch):
    monkeypatch.setattr(text2sql, "topic_of", lambda question: "demo")
    monkeypatch.setattr(text2sql, "similar_tasks", lambda topic: [(8, "Prepare presentation slides", 0.5), (15, "Draft newsletter content", 0.4)])
    monkeypatch.setattr(text2sql, "ask", lambda system, user: (_ for _ in ()).throw(AssertionError("model should not be called")))
    assert text2sql.text_to_sql("are there any Demo task") == "SELECT * FROM tasks WHERE id IN (8, 15);"


def test_no_subject_lets_the_model_write_the_sql(monkeypatch):
    monkeypatch.setattr(text2sql, "topic_of", lambda question: "")
    monkeypatch.setattr(text2sql, "ask", lambda system, user: "```sql\nSELECT * FROM tasks;\n```")
    assert text2sql.text_to_sql("List my kaams") == "SELECT * FROM tasks;"


def test_unlisted_tasks_finds_a_task_the_answer_names_but_the_rows_lack(client):
    rows = [(5, "Pay rent", None, "2026-12-20", None, None, "open")]
    answer = "Pay rent: open\nBuy milk from the supermarket for the week: open"
    assert unlisted_tasks(answer, rows) == ["Buy milk from the supermarket for the week"]


def test_unlisted_tasks_is_empty_when_the_answer_only_names_rows(client):
    rows = [(5, "Pay rent", None, "2026-12-20", None, None, "open")]
    assert unlisted_tasks("Pay rent: open", rows) == []


def test_topic_drops_list_and_filter_words(monkeypatch):
    monkeypatch.setattr(text2sql, "ask", lambda system, user: "tasks assignments jobs duties")
    assert text2sql.topic_of("Show tasks assigned to Ali that are overdue") == ""


def test_topic_keeps_the_subject_words(monkeypatch):
    monkeypatch.setattr(text2sql, "ask", lambda system, user: "tasks demo presentation")
    assert text2sql.topic_of("are there any Demo task") == "demo presentation"


def test_rows_to_text_has_one_line_per_row_and_nothing_else(monkeypatch):
    monkeypatch.setattr(text2sql, "ask", lambda system, user: "Here you go.")
    rows = [
        (8, "Prepare presentation slides", "2026-12-28", "2026-12-20", "Sara", "presentation", "open"),
        (15, "Draft newsletter content", None, "2026-12-20", "Maya", None, "closed"),
    ]
    assert rows_to_text("demo tasks", rows).split("\n") == [
        "Here you go.",
        "- Prepare presentation slides: open, due 2026-12-28",
        "- Draft newsletter content: closed, (no due date)",
    ]
