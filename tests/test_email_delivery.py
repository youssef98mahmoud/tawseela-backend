import re

import httpx
from pydantic import SecretStr

from app.core.config import Config
from app.mails.send_mail import AccountMail, mail


def test_provider_failure_resend_and_verify(client, monkeypatch):
    monkeypatch.setattr(Config, "BREVO_API_KEY", SecretStr("test-only"))
    monkeypatch.setattr(mail, "send_message", AccountMail().send_message)
    requests = []

    async def post(self, url, *, headers, json):
        assert url == "https://api.brevo.com/v3/smtp/email"
        assert headers["api-key"] == "test-only"
        requests.append(json)
        if len(requests) == 1:
            return httpx.Response(403, json={"message": "private provider error"})
        return httpx.Response(201, json={"messageId": "accepted"})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    data = dict(first_name="New", last_name="User", username="newuser",
                email="new@example.com", mobile_number="+201000000004",
                gender="female", password="test-only-password")
    result = client.post("/api/v1/auth/signup", data=data)
    assert result.status_code == 503
    assert "private provider error" not in result.text
    retry = client.post("/api/v1/auth/request-verification-link", json={"email": data["email"]})
    assert retry.status_code == 200
    assert len(requests) == 2
    for payload in requests:
        assert payload["to"] == [{"email": data["email"]}]
        assert "Tawseela" in payload["htmlContent"]
        assert "test-only" not in payload["htmlContent"]
    link = re.search(r'href="([^"]+/api/v1/auth/verify/[^"]+)"', requests[-1]["htmlContent"])[1]
    assert client.get(link).status_code == 200
    assert "already verified" in client.post(
        "/api/v1/auth/request-verification-link", json={"email": data["email"]}
    ).json()["message"]
