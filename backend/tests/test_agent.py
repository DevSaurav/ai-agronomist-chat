from tests.conftest import BAD, GOOD


def test_rag_answers_from_knowledge_base(make_agent):
    agent, search = make_agent([GOOD])
    out = agent.run("My tomato leaves have brown spots with rings and a yellow halo", "tomato")
    assert out["via"] == "kb"
    assert out["sources"][0]["kind"] == "kb"
    assert out["sources"][0]["ref"] == "tomato-early-blight.md"
    assert search.queries == []  # web search is not used when RAG works


def test_crop_filter_keeps_other_crops_out(settings, kb):
    hits = kb.search("tomato leaves brown spots", crop="pumpkin")
    assert all(h.crop in ("pumpkin", "general") for h in hits)


def test_web_search_runs_when_rag_fails(make_agent):
    agent, search = make_agent([GOOD, BAD])
    out = agent.run("How do I pollinate pumpkin flowers by hand?", "pumpkin")
    assert out["via"] == "web"
    assert search.queries, "the agent should have searched the web"
    refs = [s["ref"] for s in out["sources"]]
    assert refs == [GOOD["url"]]  # the non-allow-listed site is dropped
    assert out["confidence"] <= 0.6


def test_escalates_when_web_finds_nothing_trusted(make_agent):
    agent, _ = make_agent([BAD])
    out = agent.run("How do I pollinate pumpkin flowers by hand?", "pumpkin")
    assert out["via"] == "escalated"
    assert out["draft"] == ""


def test_escalates_when_web_search_disabled(settings, make_agent):
    agent, search = make_agent([GOOD])
    agent.settings.web_search_enabled = False
    out = agent.run("How do I pollinate pumpkin flowers by hand?", "pumpkin")
    assert out["via"] == "escalated"
    assert search.queries == []


def test_chemical_question_is_flagged_and_gets_label_note(make_agent):
    agent, _ = make_agent([GOOD])
    out = agent.run("What fungicide should I spray on my tomato leaves with brown spots?", "tomato")
    assert out["risk"] is True
    assert "APVMA" in out["draft"]
