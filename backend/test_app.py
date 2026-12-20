import json
import socket
from types import SimpleNamespace

import mongomock
import pytest

import fetcher
import verifier
from app import create_app

VERDICT = {"verdict": "Contradicted", "trusted_source": "WHO", "reasoning": "Studies found no link.", "score_base": 15}


class FakeGemini:
    """Stands in for Gemini, so tests need no key."""

    def __init__(self):
        self.models = self
        self.verdict, self.hype, self.broken = VERDICT, 5, False

    def generate_content(self, model, contents, config):
        if self.broken:
            raise TimeoutError("secret internal detail")
        answer = self.verdict if config.response_schema is verifier.Verdict else {"sensationalism_score": self.hype}
        return SimpleNamespace(text=json.dumps(answer))


@pytest.fixture
def gemini():
    return FakeGemini()


@pytest.fixture
def app(gemini):
    return create_app(mongomock.MongoClient().medverify, gemini, "test-secret")


def sign_up(app, email="a@example.com"):
    client = app.test_client()
    assert client.post("/signup", json={"username": "Asha", "email": email, "password": "long enough"}).status_code == 201
    return client


def test_accounts(app):
    client = sign_up(app, "A@Example.com")
    assert client.get("/me").json == {"username": "Asha", "email": "a@example.com"}
    client.post("/logout")
    assert client.get("/me").status_code == 401
    assert client.post("/login", json={"email": "a@example.com", "password": "wrong"}).status_code == 401
    assert client.post("/login", json={"email": "a@example.com", "password": "long enough"}).status_code == 200
    assert client.get("/me").status_code == 200


@pytest.mark.parametrize("change, status", [({}, 409), ({"email": "nope"}, 400), ({"email": "b@example.com", "password": "short"}, 400), ({"username": " "}, 400)])
def test_signup_refuses_bad_details(app, change, status):
    sign_up(app)
    details = {"username": "x", "email": "a@example.com", "password": "long enough", **change}
    assert app.test_client().post("/signup", json=details).status_code == status


def test_a_check_is_scored_and_saved_for_its_owner_only(app):
    client = sign_up(app)
    result = client.post("/medverify/check", json={"input": "The MMR vaccine causes autism."})
    assert result.status_code == 200
    assert (result.json["credibility_score"], result.json["llm_judgment"]) == (10, "Contradicted")
    assert "vaccine" in result.json["extracted_terms"]
    saved = client.get("/medverify/history").json
    assert [row["input"] for row in saved] == ["The MMR vaccine causes autism."]
    assert sign_up(app, "b@example.com").get("/medverify/history").json == []


def test_checks_need_a_sign_in_and_input(app):
    assert app.test_client().post("/medverify/check", json={"input": "x"}).status_code == 401
    client = sign_up(app)
    for bad in ({}, {"input": "  "}, {"input": 5}, {"input": "x" * 10_001}):
        assert client.post("/medverify/check", json=bad).status_code == 400
    assert client.post("/medverify/check", data="not json").status_code == 400


def test_an_ai_failure_is_an_error_not_a_score_of_zero(app, gemini):
    client = sign_up(app)
    gemini.broken = True
    response = client.post("/medverify/check", json={"input": "Water is wet"})
    assert response.status_code == 502
    assert "secret" not in response.text
    gemini.broken, gemini.verdict = False, {"verdict": "Maybe"}
    assert client.post("/medverify/check", json={"input": "Water is wet"}).status_code == 502
    assert client.get("/medverify/history").json == []


def test_submissions(app):
    client = sign_up(app)
    assert client.post("/medverify/submissions", json={"claim": "Sugar is healthy"}).status_code == 400
    assert client.post("/medverify/submissions", json={"claim": "Sugar is healthy", "verdict": "incorrect"}).status_code == 201
    assert client.get("/medverify/submissions").json[0]["claim"] == "Sugar is healthy"


@pytest.mark.parametrize("host, trust", [
    ("www.nih.gov", 0.9), ("www.who.int", 0.9), ("m.facebook.com", 0.2), ("example.com", 0.5),
    ("who.int.example.com", 0.5), ("notfacebook.com", 0.5), ("netflix.com", 0.5),
])
def test_source_trust(host, trust):
    assert verifier.source_trust(host) == trust


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://localhost:27017/", "http://169.254.169.254/latest/meta-data", "http://[::1]/",
    "http://[::ffff:10.0.0.1]/", "http://2130706433/",
])
def test_links_to_private_addresses_are_refused(url):
    with pytest.raises(fetcher.FetchError):
        fetcher.fetch_article(url)


def test_a_redirect_to_a_private_address_is_refused(monkeypatch):
    real = socket.getaddrinfo
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [(2, 1, 6, "", ("93.184.216.34", 0))] if host == "public.example" else real(host, *a, **k))

    class Redirect:
        raw, is_redirect, headers = None, True, {"location": "http://127.0.0.1/admin"}
        __enter__ = lambda self: self
        __exit__ = lambda self, *_: None

    monkeypatch.setattr(fetcher.requests.Session, "get", lambda *a, **k: Redirect())
    with pytest.raises(fetcher.FetchError, match="private"):
        fetcher.fetch_article("https://public.example/")
