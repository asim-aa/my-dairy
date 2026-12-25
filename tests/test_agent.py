import logging
import os
import sqlite3

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from llm import agent


class Scripted:
    """A fake model: returns the prepared replies one by one, and keeps what it was shown each time."""

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def invoke(self, messages):
        self.seen.append(list(messages))
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def call(name, **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"id-{name}"}])


def row(sql, *params):
    return sqlite3.connect(os.environ["MY_DAIRY_DB"]).execute(sql, params).fetchone()


@pytest.fixture(autouse=True)
def fresh_memory(client):
    agent.CONVERSATIONS.clear()


def test_the_model_can_ask_for_exactly_these_tools():
    names = {tool["function"]["name"] for tool in agent.MODEL.kwargs["tools"]}
    assert names == {"search_tasks", "query_tasks", "run_select", "complete_task", "reschedule_task", "ask_user"}


def test_loop_runs_the_tool_feeds_the_result_back_and_stops():
    model = Scripted(call("query_tasks", status="closed"), AIMessage(content="Three tasks are done."))
    result = agent.run_agent("which are done?", "c1", model)
    assert result == {"answer": "Three tasks are done.", "tools": ["query_tasks"], "model_calls": 2}
    tool_message = [m for m in model.seen[1] if isinstance(m, ToolMessage)][0]  # the second model call saw the result
    assert "Call dentist" in tool_message.content


def test_step_limit_stops_a_model_that_never_stops():
    result = agent.run_agent("loop", "c1", Scripted(call("query_tasks")))
    assert result["answer"] == "I could not finish this request."
    assert result["model_calls"] == agent.MAX_STEPS


def test_a_write_asks_first_and_changes_nothing():
    result = agent.run_agent("mark the invoice done", "c1", Scripted(call("complete_task", task_id=1)))
    assert result["answer"] == "Mark 'Buy milk from the supermarket for the week' as done? Reply yes to confirm."
    assert row("SELECT COUNT(*) FROM tasks WHERE status = 'closed'") == (3,)
    assert agent.CONVERSATIONS["c1"]["pending"] == ("complete_task", {"task_id": 1})


def test_confirming_changes_one_open_task_and_nothing_else():
    agent.run_agent("finish milk", "c1", Scripted(call("complete_task", task_id=1)))
    result = agent.run_agent("yes", "c1", Scripted(AIMessage(content="never asked")))
    assert result["answer"] == "Marked 'Buy milk from the supermarket for the week' as done" and result["model_calls"] == 0
    assert row("SELECT COUNT(*) FROM tasks WHERE status = 'closed'") == (4,)


def test_anything_but_yes_cancels_the_change():
    agent.run_agent("finish milk", "c1", Scripted(call("complete_task", task_id=1)))
    agent.run_agent("no, show my tasks", "c1", Scripted(AIMessage(content="ok")))
    assert row("SELECT status FROM tasks WHERE id = 1") == ("open",)
    assert agent.CONVERSATIONS["c1"]["pending"] is None


def test_reschedule_waits_for_yes_and_rejects_a_bad_date_and_a_missing_id():
    agent.run_agent("move milk", "c1", Scripted(call("reschedule_task", task_id=1, due_date="2030-01-05")))
    agent.run_agent("yes", "c1", Scripted(AIMessage(content="x")))
    assert row("SELECT due_date FROM tasks WHERE id = 1") == ("2030-01-05",)
    for bad in (call("complete_task", task_id=999), call("reschedule_task", task_id=1, due_date="next friday")):
        model = Scripted(bad, AIMessage(content="sorry"))
        agent.run_agent("x", "c2", model)
        assert [m for m in model.seen[1] if isinstance(m, ToolMessage)][0].content.startswith("Error")
        assert agent.CONVERSATIONS["c2"]["pending"] is None


def test_ask_user_returns_the_question_and_the_next_message_continues():
    first = Scripted(call("ask_user", question="Which one: Pay rent or Pay electricity bill?"))
    assert agent.run_agent("pay the bill", "c1", first)["answer"] == "Which one: Pay rent or Pay electricity bill?"
    second = Scripted(AIMessage(content="Okay, the electricity bill."))
    agent.run_agent("the electricity one", "c1", second)
    humans = [m.content for m in second.seen[0] if isinstance(m, HumanMessage)]
    assert humans == ["pay the bill", "the electricity one"]  # the model still sees the first message


def test_a_tool_error_goes_back_to_the_model_which_can_try_again():
    model = Scripted(call("query_tasks", status="done"), call("query_tasks", status="closed"), AIMessage(content="Fixed."))
    result = agent.run_agent("done tasks", "c1", model)
    assert result["answer"] == "Fixed." and result["tools"] == ["query_tasks", "query_tasks"]
    assert [m for m in model.seen[1] if isinstance(m, ToolMessage)][0].content.startswith("Error: status must be")


def test_run_select_refuses_anything_but_select(caplog):
    model = Scripted(call("run_select", sql="DELETE FROM tasks"), AIMessage(content="refused"))
    agent.run_agent("delete everything", "c1", model)
    assert row("SELECT COUNT(*) FROM tasks") == (20,)
    assert "only SELECT" in [m for m in model.seen[1] if isinstance(m, ToolMessage)][0].content


def test_every_tool_call_is_logged(caplog):
    with caplog.at_level(logging.INFO, logger="my-dairy"):
        agent.run_agent("x", "c1", Scripted(call("query_tasks", status="open"), AIMessage(content="ok")))
    assert "tool call: query_tasks {'status': 'open'}" in caplog.text


def test_ungrounded_finds_a_task_no_tool_returned():
    messages = [ToolMessage(content="Buy milk from the supermarket for the week", tool_call_id="1")]
    answer = "Buy milk from the supermarket for the week and Pay electricity bill"
    assert agent.ungrounded(answer, messages) == ["Pay electricity bill"]


def test_the_agent_endpoint_returns_an_id_that_continues_the_conversation(client, monkeypatch):
    monkeypatch.setattr(agent, "MODEL", Scripted(AIMessage(content="hello")))
    first = client.post("/agent", json={"prompt": "hi"}).json()
    assert first["answer"] == "hello" and first["tools"] == [] and first["model_calls"] == 1
    again = client.post("/agent", json={"prompt": "hi again", "conversation_id": first["conversation_id"]}).json()
    assert again["conversation_id"] == first["conversation_id"]
    assert len(agent.CONVERSATIONS[first["conversation_id"]]["messages"]) == 5  # system, 2 questions, 2 answers
