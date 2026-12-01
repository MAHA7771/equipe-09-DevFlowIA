"""Teste les boutons Slack de review.py avec une fausse app Bolt (aucun réseau)."""
import pytest

from src import pipeline, review
from src.models import AgentResult, AgentTests, DiffReport, SlackInfo, Task


class FakeClient:
    def __init__(self):
        self.updated, self.opened, self.posted = [], [], []

    def chat_update(self, **kw): self.updated.append(kw)
    def views_open(self, **kw): self.opened.append(kw)
    def chat_postMessage(self, **kw): self.posted.append(kw)


class FakeApp:
    def __init__(self):
        self.client = FakeClient()
        self.actions, self.views = {}, {}

    def action(self, action_id):
        return lambda fn: self.actions.setdefault(action_id, fn)

    def view(self, callback_id):
        return lambda fn: self.views.setdefault(callback_id, fn)


@pytest.fixture
def app(monkeypatch):
    calls = []
    monkeypatch.setattr(pipeline, "on_review_decision", calls.append, raising=False)
    fake = FakeApp()
    review.register_handlers(fake)
    fake.decisions = calls
    return fake


class Ack:
    def __init__(self): self.calls = []
    def __call__(self, **kw): self.calls.append(kw)


BODY = {
    "actions": [{"value": "T-0001"}], "user": {"id": "U42"}, "trigger_id": "trig-1",
    "container": {"channel_id": "C1"},
    "message": {"ts": "1.1", "text": "Revue", "blocks": [
        {"type": "section", "text": {"type": "mrkdwn", "text": "x"}},
        {"type": "actions", "elements": []}]},
}


def test_approuver_appelle_le_pipeline_et_retire_les_boutons(app):
    ack = Ack()
    app.actions["approve_task"](ack=ack, body=BODY, client=app.client)
    assert ack.calls == [{}]                                  # ack() appelé
    d = app.decisions[0]
    assert (d.task_id, d.decision, d.feedback, d.reviewer_slack_id) == ("T-0001", "approved", None, "U42")
    blocks = app.client.updated[0]["blocks"]
    assert all(b["type"] != "actions" for b in blocks)        # plus de boutons : pas de double PR
    assert "U42" in str(blocks[-1])


def test_rejeter_ouvre_la_modale(app):
    ack = Ack()
    app.actions["reject_task"](ack=ack, body=BODY, client=app.client)
    view = app.client.opened[0]["view"]
    assert app.client.opened[0]["trigger_id"] == "trig-1"
    assert view["callback_id"] == "reject_feedback_modal" and view["private_metadata"] == "T-0001"
    assert app.decisions == []                                # rien n'est décidé avant l'envoi


def _view(text):
    return {"private_metadata": "T-0001",
            "state": {"values": {"feedback": {"feedback_input": {"value": text}}}}}


def test_feedback_envoye(app):
    ack = Ack()
    app.views["reject_feedback_modal"](ack=ack, body={"user": {"id": "U42"}}, view=_view("  Ajoute stock >= 0  "))
    d = app.decisions[0]
    assert (d.decision, d.feedback, d.task_id) == ("rejected", "Ajoute stock >= 0", "T-0001")
    assert ack.calls == [{}]


@pytest.mark.parametrize("texte", ["", "   ", None])
def test_feedback_vide_refuse(app, texte):
    ack = Ack()
    app.views["reject_feedback_modal"](ack=ack, body={"user": {"id": "U42"}}, view=_view(texte))
    assert app.decisions == []
    assert ack.calls[0]["response_action"] == "errors" and "feedback" in ack.calls[0]["errors"]


def test_post_review_request_poste_dans_le_fil(app):
    task = Task(task_id="T-0001", mode="fix", description="d", repo_path=".",
                slack=SlackInfo(channel_id="C1", thread_ts="1.0", user_id="U1"))
    result = AgentResult(task_id="T-0001", status="success", summary="ok",
                         tests=AgentTests(ran=True, passed=True))
    review.post_review_request(task, result, DiffReport(task_id="T-0001"))
    msg = app.client.posted[0]
    assert msg["channel"] == "C1" and msg["thread_ts"] == "1.0"
    assert any(b["type"] == "actions" for b in msg["blocks"])
