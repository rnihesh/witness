"""Who may call the API, and which repositories a site may name."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from starlette.requests import Request

from witness_api import fit, orchestrator
from witness_api.settings import Settings

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
APP = "ari:cloud:ecosystem::app/jira-app"


class FakeJwks:
    def get_signing_key_from_jwt(self, _token):
        return type("K", (), {"key": KEY.public_key()})


@pytest.fixture(autouse=True)
def deployed(monkeypatch):
    monkeypatch.setattr(fit, "_jwks", FakeJwks())
    s = Settings(forge_app_id="jira-app", forge_bitbucket_app_id="bb-app", dev_skip_fit=False)
    monkeypatch.setattr(fit, "settings", s)
    monkeypatch.setattr(orchestrator, "settings", s)


def request(key=KEY, alg="RS256", **claims) -> Request:
    body = {"iss": "forge/invocation-token", "aud": APP, "exp": time.time() + 60,
            "app": {"installationId": "inst-1", "apiBaseUrl": "https://api.atlassian.com/ex/jira/c1/"},
            "context": {"cloudId": "c1"}, **claims}  # fmt: skip
    token = jwt.encode({k: v for k, v in body.items() if v is not None}, key, algorithm=alg)
    return Request({"type": "http", "headers": [(b"authorization", f"Bearer {token}".encode())]})


def test_valid_token():
    ctx = fit.verify_jira(request())
    assert (ctx.installation_id, ctx.cloud_id) == ("inst-1", "c1")
    assert ctx.api_base_url == "https://api.atlassian.com/ex/jira/c1"


@pytest.mark.parametrize(
    "bad",
    [
        {"aud": "ari:cloud:ecosystem::app/someone-else"},
        {"iss": "someone"},
        {"exp": time.time() - 60},
        {"exp": None},
        {"key": OTHER_KEY},
        {"key": "x" * 32, "alg": "HS256"},
    ],
)
def test_bad_tokens_are_refused(bad):
    with pytest.raises(HTTPException) as e:
        fit.verify_jira(request(**bad))
    assert e.value.status_code == 401


def test_the_two_apps_do_not_accept_each_other():
    with pytest.raises(HTTPException):
        fit.verify_bitbucket(request())


def test_simulator_mode_only_on_localhost():
    with pytest.raises(RuntimeError):
        Settings(dev_skip_fit=True, public_base_url="https://witness.example.com")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("acme/shop", ("acme", "shop")),
        ("https://bitbucket.org/acme/shop.git", ("acme", "shop")),
        ("https://bitbucket.org/acme/my.shop/", ("acme", "my.shop")),
        ("../etc", None),
        ("acme/..", None),
        ("acme/shop/extra", None),
        ("--upload-pack=x/y", None),
    ],
)
def test_bitbucket_names(value, expected):
    ref = orchestrator.parse_bitbucket_repo(value)
    assert (ref and (ref.workspace, ref.slug)) == expected


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        ("https://github.com/pallets/flask", True),
        ("file:///etc", False),
        ("http://169.254.169.254/latest", False),
        ("https://169.254.169.254/latest", False),
        ("https://127.0.0.1/repo.git", False),
        ("https://localhost/repo.git", False),
        ("https://10.0.0.5/repo.git", False),
        ("ext::sh -c id", False),
        ("https://bitbucket.org/acme/shop", False),  # goes through the Bitbucket path, with the token
    ],
)
def test_public_git_addresses(value, ok):
    assert orchestrator.is_git_url(value) is ok
