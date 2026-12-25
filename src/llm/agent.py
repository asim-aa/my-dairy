import json
import logging
from datetime import date

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from database.database import execute_query
from llm import tools
from llm.text2sql import llm
from services.rules import day_facts

logger = logging.getLogger("my-dairy")

MAX_STEPS = 6  # the most model calls one question may take, so a confused model cannot loop forever
YES = {"yes", "y", "yeah", "yep", "confirm", "ok", "okay", "do it", "haan", "han"}

AGENT_PROMPT = """You manage a task list using tools. {day_facts}
Rules:
1. Every question is about the task list, even when it sounds general (such as where to buy something or how to do something). Always call a tool before you answer. Never guess a task and never answer from memory.
2. For a subject such as demo or finance, call search_tasks first, with the key subject words from the question. Then call query_tasks with those ids plus any other filter (status, assignee, dates). With no subject, call query_tasks alone.
3. status is 'open' or 'closed'. Done, finished and complete mean closed. Not done, pending and remaining mean open. Filter by status only when the question asks.
4. assignee is a person's name. The words my, mine and me are not names: the whole list belongs to the user, so "my tasks" means all tasks. Never leave out a task because of who it is assigned to, unless the question names that person.
5. Answer with the matching tasks only, one per line, copying each description exactly from the tool result. Do not explain or give advice.
6. To change a task, call complete_task or reschedule_task once with the id from a tool result. The user is asked to confirm, so do not ask in text.
7. If more than one task could be meant, or a date is missing, call ask_user.
8. If nothing matches, say: No tasks found."""


def ask_user(question: str):
    """Ask the user a question when the request is unclear, for example which of two tasks they mean."""


READ_TOOLS = {"search_tasks": tools.search_tasks, "query_tasks": tools.query_tasks, "run_select": tools.run_select}
WRITE_TOOLS = {"complete_task": tools.complete_task, "reschedule_task": tools.reschedule_task}
MODEL = llm.bind_tools([*READ_TOOLS.values(), *WRITE_TOOLS.values(), ask_user])  # the model may ask for these, nothing else

# Memory: one entry per conversation id. Lives in this process only, so it is lost on restart.
CONVERSATIONS = {}


def preview(name, args):
    """The question shown to the user before a write. Checks the task and the date, so a bad request fails here."""
    description = tools.get_task(args["task_id"])
    if name == "complete_task":
        return f"Mark '{description}' as done? Reply yes to confirm."
    date.fromisoformat(args["due_date"])
    return f"Move '{description}' to {args['due_date']}? Reply yes to confirm."


def run_tool(call, state):
    """Run one requested tool. Returns (text for the model, True if the loop should stop and answer the user)."""
    name, args = call["name"], call["args"]
    try:
        if name == "ask_user":
            return args["question"], True
        if name in WRITE_TOOLS:
            if state["pending"]:
                return "Error: only one change can be asked at a time", False
            question = preview(name, args)  # nothing is changed here
            state["pending"] = (name, args)
            return question, True
        return json.dumps(READ_TOOLS[name](**args), default=str), False
    except Exception as e:  # the error goes back to the model as text, so it can fix the call and try again
        logger.warning("tool error in %s: %s", name, e)
        return f"Error: {e}", False


def ungrounded(answer, messages):
    """Task descriptions in the answer that no tool returned in this conversation. Should be empty."""
    seen = " ".join(m.content for m in messages if isinstance(m, ToolMessage))
    return [d for (d,) in execute_query("SELECT description FROM tasks") if d in answer and d not in seen]


def run_agent(prompt, conversation_id, model=None):
    """Answer one message. Returns {"answer", "tools" (names called), "model_calls"}."""
    model = model or MODEL
    state = CONVERSATIONS.setdefault(conversation_id, {"messages": [SystemMessage(AGENT_PROMPT.format(day_facts=day_facts()))], "pending": None})
    messages, used, model_calls = state["messages"], [], 0
    messages.append(HumanMessage(prompt))

    if state["pending"]:  # a change is waiting for the user's answer: code decides, the model is not asked
        name, args = state["pending"]
        state["pending"] = None
        if prompt.strip().lower() in YES:
            logger.info("confirmed: %s %s", name, args)
            answer = WRITE_TOOLS[name](**args)
            messages.append(SystemMessage(f"The user confirmed. {answer}."))
            return {"answer": answer, "tools": [name], "model_calls": 0}
        messages.append(SystemMessage("The pending change was cancelled because the user did not confirm."))

    for _ in range(MAX_STEPS):
        reply = model.invoke(messages)
        model_calls += 1
        messages.append(reply)
        if not reply.tool_calls:  # no tool requested: this is the final answer
            extra = ungrounded(reply.content, messages)
            if extra:  # warn only: the answer is still returned
                logger.warning("Answer names tasks no tool returned: %s", extra)
            return {"answer": reply.content, "tools": used, "model_calls": model_calls}
        stop = None
        for call in reply.tool_calls:
            logger.info("tool call: %s %s", call["name"], call["args"])
            used.append(call["name"])
            text, ends = run_tool(call, state)
            messages.append(ToolMessage(content=text, tool_call_id=call["id"]))  # every tool call needs a reply
            stop = stop or (text if ends else None)
        if stop:  # a question or a change waiting for yes: hand it to the user
            return {"answer": stop, "tools": used, "model_calls": model_calls}
    return {"answer": "I could not finish this request.", "tools": used, "model_calls": model_calls}
