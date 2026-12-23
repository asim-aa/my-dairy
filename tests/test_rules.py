from datetime import date

from llm import text2sql
from services.rules import ALL_TASK_WORDS, day_facts, synonym_facts


def test_day_facts_gives_today_and_kal_as_yesterday():
    assert day_facts(today=date(2026, 12, 20)) == 'Today is 2026-12-20. The word "kal" means 2026-12-19.'


def test_task_words_include_kaam():
    assert "kaam" in ALL_TASK_WORDS and "kaams" in ALL_TASK_WORDS


def test_text_to_sql_prompt_uses_the_rules(monkeypatch):
    sent = {}

    def fake_ask(system, user):
        sent["system"] = system
        return "SELECT * FROM tasks;"

    monkeypatch.setattr(text2sql, "ask", fake_ask)
    text2sql.text_to_sql("kal ka kaam")
    assert day_facts() in sent["system"]
    assert ", ".join(ALL_TASK_WORDS) in sent["system"]
    assert synonym_facts() in sent["system"]


def test_demo_means_presentation():
    assert synonym_facts() == '"demo" means "presentation"'
