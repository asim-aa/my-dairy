from datetime import date

from llm import text2sql
from services.rules import day_facts, task_words


def test_day_facts_gives_today_and_kal_as_yesterday():
    facts = day_facts(today=date(2026, 12, 20))
    assert "Today is 2026-12-20." in facts
    assert 'The word "kal" means 2026-12-19.' in facts


def test_task_words_are_the_whole_table_words():
    assert "kaam" in task_words() and "kaams" in task_words()


def test_text_to_sql_prompt_uses_the_rules(monkeypatch):
    sent = {}

    def fake_ask(system, user):
        sent["system"] = system
        return "SELECT * FROM tasks;"

    monkeypatch.setattr(text2sql, "ask", fake_ask)
    text2sql.text_to_sql("kal ka kaam")
    assert day_facts() in sent["system"]
    assert task_words() in sent["system"]
