from types import SimpleNamespace

from email.message import EmailMessage

from app import gmail_api


def settings():
    return SimpleNamespace(gmail_client_id="client", gmail_client_secret="secret",
                           gmail_refresh_token="refresh", from_address="demo@example.test",
                           smtp_timeout=5)


def test_gmail_api_refreshes_oauth_and_submits_rfc822(monkeypatch):
    calls = []

    class Response:
        status_code = 200
        def __init__(self, body): self.body = body
        def json(self): return self.body

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return Response({"access_token": "access"} if "oauth2" in url else {"id": "gmail-message-1"})

    gmail_api.clear_token(); monkeypatch.setattr(gmail_api.requests, "post", post)
    message = EmailMessage(); message["From"] = "demo@example.test"; message["To"] = "dest@example.test"; message.set_content("test")
    assert gmail_api.send(message, settings()) == "gmail-message-1"
    assert calls[0][0] == gmail_api.TOKEN_URL and calls[1][0] == gmail_api.SEND_URL
    assert calls[1][1]["json"]["raw"]
    assert calls[1][1]["headers"]["Authorization"] == "Bearer access"


def test_gmail_api_does_not_send_without_double_opt_in(monkeypatch):
    monkeypatch.setenv("FRAMATEX_GMAIL_CLIENT_ID", "")
    assert not gmail_api.configured(SimpleNamespace(gmail_client_id="", gmail_client_secret="refresh",
                                                    gmail_refresh_token="token", from_address="a@example.test"))


def test_expired_access_token_is_refreshed(monkeypatch):
    calls = []

    class Response:
        status_code = 200
        def json(self): return {"access_token": "access", "expires_in": 0}

    def post(url, **kwargs):
        calls.append(url)
        return Response()

    gmail_api.clear_token()
    monkeypatch.setattr(gmail_api.requests, "post", post)
    gmail_api._token(settings())
    gmail_api._token(settings())
    assert calls == [gmail_api.TOKEN_URL, gmail_api.TOKEN_URL]


def test_token_cache_is_bound_to_credentials(monkeypatch):
    calls = []

    class Response:
        status_code = 200
        def json(self): return {"access_token": "access", "expires_in": 3600}

    def post(url, **kwargs):
        calls.append(url)
        return Response()

    gmail_api.clear_token()
    monkeypatch.setattr(gmail_api.requests, "post", post)
    first, second = settings(), settings()
    second.gmail_refresh_token = "different"
    gmail_api._token(first)
    gmail_api._token(first)
    gmail_api._token(second)
    assert calls == [gmail_api.TOKEN_URL, gmail_api.TOKEN_URL]


def test_token_endpoint_outage_is_retryable_but_send_outage_is_uncertain(monkeypatch):
    import pytest

    class Response:
        def __init__(self, status): self.status_code = status
        def json(self): return {"access_token": "access"}

    gmail_api.clear_token()
    monkeypatch.setattr(gmail_api.requests, "post", lambda *a, **k: Response(503))
    with pytest.raises(gmail_api.GmailApiError) as failure:
        gmail_api._token(settings())
    assert failure.value.code == "gmail_token_network"

    monkeypatch.setattr(gmail_api.requests, "post", lambda url, **k:
                        Response(200 if url == gmail_api.TOKEN_URL else 503))
    message = EmailMessage()
    message["To"] = "dest@example.test"
    message.set_content("test")
    with pytest.raises(gmail_api.GmailApiError) as failure:
        gmail_api.send(message, settings())
    assert failure.value.code == "gmail_network"


def test_repeated_unauthorized_response_is_classified_as_authorization_failure(monkeypatch):
    import pytest

    class Response:
        def __init__(self, status): self.status_code = status
        def json(self): return {"access_token": "access"}

    gmail_api.clear_token()
    monkeypatch.setattr(gmail_api.requests, "post", lambda url, **k:
                        Response(200 if url == gmail_api.TOKEN_URL else 401))
    message = EmailMessage()
    message["To"] = "dest@example.test"
    message.set_content("test")
    with pytest.raises(gmail_api.GmailApiError) as failure:
        gmail_api.send(message, settings())
    assert failure.value.code == "gmail_authorization"
