from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import BAD, GOOD

KEY = {"X-Reviewer-Key": "dev-reviewer"}


def make_client(settings, make_agent, results):
    agent, _ = make_agent(results)
    return TestClient(create_app(settings, agent=agent))


def start(client, crop="tomato"):
    return client.post("/api/conversations", json={"farmer_name": "Asha", "crop": crop}).json()["id"]


def test_farmer_never_sees_a_draft_until_it_is_approved(settings, make_agent):
    with make_client(settings, make_agent, [GOOD]) as client:
        conv = start(client)
        view = client.post(
            f"/api/conversations/{conv}/messages",
            json={"body": "My tomato leaves have brown spots with rings"},
        ).json()
        assert [m["sender"] for m in view["messages"]] == ["farmer"]
        assert view["pending"] == 1

        queue = client.get("/api/reviews", headers=KEY).json()
        assert len(queue) == 1 and queue[0]["via"] == "kb"
        assert queue[0]["question"].startswith("My tomato leaves")

        reply = "Remove the lower leaves and water at the base in the morning."
        ok = client.post(
            f"/api/reviews/{queue[0]['id']}/approve",
            headers=KEY,
            json={"reply": reply, "agronomist": "Dr Rai"},
        )
        assert ok.status_code == 200

        view = client.get(f"/api/conversations/{conv}/messages").json()
        assert view["pending"] == 0
        assert view["messages"][-1]["body"] == reply
        assert view["messages"][-1]["edited"] == 1


def test_reviewer_endpoints_need_the_key(settings, make_agent):
    with make_client(settings, make_agent, [GOOD]) as client:
        assert client.get("/api/reviews").status_code == 401
        assert client.get("/api/reviews", headers={"X-Reviewer-Key": "wrong"}).status_code == 401
        assert client.post("/api/kb/ingest").status_code == 401


def test_escalated_question_goes_to_the_queue_without_a_draft(settings, make_agent):
    with make_client(settings, make_agent, [BAD]) as client:
        conv = start(client, crop="pumpkin")
        client.post(f"/api/conversations/{conv}/messages", json={"body": "How do I pollinate pumpkin flowers by hand?"})
        queue = client.get("/api/reviews", headers=KEY).json()
        assert queue[0]["status"] == "needs_agronomist"
        assert queue[0]["body"] == ""


def test_reject_removes_it_from_the_queue(settings, make_agent):
    with make_client(settings, make_agent, [GOOD]) as client:
        conv = start(client)
        client.post(f"/api/conversations/{conv}/messages", json={"body": "tomato brown spots rings"})
        msg_id = client.get("/api/reviews", headers=KEY).json()[0]["id"]
        assert client.post(f"/api/reviews/{msg_id}/reject", headers=KEY, json={"agronomist": "Dr Rai"}).status_code == 200
        assert client.get("/api/reviews", headers=KEY).json() == []
        assert client.post(f"/api/reviews/{msg_id}/reject", headers=KEY, json={"agronomist": "Dr Rai"}).status_code == 404


def test_input_limits(settings, make_agent):
    with make_client(settings, make_agent, [GOOD]) as client:
        conv = start(client)
        assert client.post(f"/api/conversations/{conv}/messages", json={"body": ""}).status_code == 422
        assert client.post(f"/api/conversations/{conv}/messages", json={"body": "x" * 2001}).status_code == 422
        assert client.get("/api/conversations/999/messages").status_code == 404
