from app import db
from app.chat import NOT_COVERED, Chat, is_follow_up, rule_contextualize


class OfflineLLM:
    offline = True


def test_follow_up_detection():
    assert is_follow_up("What happens if they don't answer it?")
    assert is_follow_up("And holidays?")
    assert not is_follow_up("How should callbacks be routed for the billing team?")


def test_rule_contextualize_adds_the_previous_question():
    history = [{"role": "user", "content": "How should callbacks be routed?"}, {"role": "assistant", "content": "..."}]
    q = rule_contextualize("What if they don't answer it?", history, None)
    assert "callbacks" in q


def test_follow_up_is_answered_from_the_right_document(services):
    chat = Chat(services["kb"], OfflineLLM())
    sid = db.create_session("t")["session_id"]
    first = chat.ask(sid, "How should callbacks be routed?")
    assert first["answered_from_documents"] and first["standalone_question"] == "How should callbacks be routed?"
    second = chat.ask(sid, "What happens if the customer doesn't answer it?")
    assert "callbacks" in second["standalone_question"]
    assert any(s["source"].startswith("queue_callback") for s in second["sources"])
    assert "[R1]" in second["answer"]
    assert [m["role"] for m in db.history(sid)] == ["user", "assistant", "user", "assistant"]


def test_question_outside_the_documents(services):
    chat = Chat(services["kb"], OfflineLLM())
    sid = db.create_session("t")["session_id"]
    out = chat.ask(sid, "What is the best pizza topping for a team lunch?")
    assert out["answer"] == NOT_COVERED and out["sources"] == []
