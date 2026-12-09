import hashlib
import hmac
import importlib
import json
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _install_stubs(monkeypatch):
    """Stub external integration modules in sys.modules so no real API calls run."""
    notifier_stub = types.ModuleType("whatsapp_notifier")
    notifier_stub.clean_value = lambda val: "" if not val else str(val).strip(' "\'\r\n\t')
    notifier_stub.send_whatsapp_text = MagicMock(return_value={"status": "stubbed"})
    notifier_stub.send_whatsapp_interactive_buttons = MagicMock(return_value={"status": "stubbed"})
    notifier_stub.download_whatsapp_media = MagicMock(return_value=True)

    settings_stub = types.ModuleType("settings_manager")
    settings_stub.set_email_notifications = MagicMock()
    settings_stub.is_email_notification_enabled = MagicMock(return_value=True)

    publish_stub = types.ModuleType("publish_article")
    publish_stub.process_pdf_and_publish = MagicMock(
        return_value={"title": "Stub Article", "url": "https://builder.aws.com/stub"}
    )

    brain_stub = types.ModuleType("bot_brain")
    brain_stub.generate_smart_bot_response = MagicMock(
        return_value={"text": "Stub bot reply", "buttons": []}
    )

    monkeypatch.setitem(sys.modules, "whatsapp_notifier", notifier_stub)
    monkeypatch.setitem(sys.modules, "settings_manager", settings_stub)
    monkeypatch.setitem(sys.modules, "publish_article", publish_stub)
    monkeypatch.setitem(sys.modules, "bot_brain", brain_stub)

    return {
        "whatsapp_notifier": notifier_stub,
        "settings_manager": settings_stub,
        "publish_article": publish_stub,
        "bot_brain": brain_stub,
    }


def _sign_payload(raw_body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _text_webhook_payload(sender: str, body: str = "Hello") -> bytes:
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": sender,
                                    "type": "text",
                                    "text": {"body": body},
                                }
                            ]
                        }
                    }
                ]
            }
        ],
    }
    return json.dumps(payload).encode("utf-8")


@pytest.fixture
def webhook_env(monkeypatch):
    stubs = _install_stubs(monkeypatch)
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "test_verify_token_123")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "test_app_secret_456")
    monkeypatch.setenv("WHATSAPP_RECIPIENT_NUMBER", "15551234567")
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.delitem(sys.modules, "whatsapp_webhook_server", raising=False)

    server = importlib.import_module("whatsapp_webhook_server")
    return server, server.app.test_client(), stubs


def test_raises_runtime_error_when_verify_token_unset(monkeypatch):
    _install_stubs(monkeypatch)
    monkeypatch.delenv("WHATSAPP_VERIFY_TOKEN", raising=False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.delitem(sys.modules, "whatsapp_webhook_server", raising=False)

    with pytest.raises(RuntimeError, match="WHATSAPP_VERIFY_TOKEN"):
        importlib.import_module("whatsapp_webhook_server")


def test_get_webhook_verification(webhook_env):
    _, client, _ = webhook_env

    bad_res = client.get(
        "/webhook?hub.mode=subscribe&hub.verify_token=wrong_token&hub.challenge=challenge_xyz"
    )
    assert bad_res.status_code == 403

    ok_res = client.get(
        "/webhook?hub.mode=subscribe&hub.verify_token=test_verify_token_123&hub.challenge=challenge_xyz"
    )
    assert ok_res.status_code == 200
    assert ok_res.get_data(as_text=True) == "challenge_xyz"


def test_post_webhook_missing_or_wrong_signature_returns_403(webhook_env):
    _, client, stubs = webhook_env
    raw_body = _text_webhook_payload("15551234567", "status?")

    missing_res = client.post("/webhook", data=raw_body, content_type="application/json")
    assert missing_res.status_code == 403

    wrong_res = client.post(
        "/webhook",
        data=raw_body,
        content_type="application/json",
        headers={"X-Hub-Signature-256": "sha256=" + "0" * 64},
    )
    assert wrong_res.status_code == 403
    stubs["whatsapp_notifier"].send_whatsapp_text.assert_not_called()
    stubs["whatsapp_notifier"].send_whatsapp_interactive_buttons.assert_not_called()


def test_post_webhook_non_allowed_sender_ignored(webhook_env):
    _, client, stubs = webhook_env
    raw_body = _text_webhook_payload("19990001111", "Hello bot")
    sig = _sign_payload(raw_body, "test_app_secret_456")

    res = client.post(
        "/webhook",
        data=raw_body,
        content_type="application/json",
        headers={"X-Hub-Signature-256": sig},
    )
    assert res.status_code == 200
    stubs["bot_brain"].generate_smart_bot_response.assert_not_called()
    stubs["whatsapp_notifier"].send_whatsapp_text.assert_not_called()
    stubs["whatsapp_notifier"].send_whatsapp_interactive_buttons.assert_not_called()


def test_post_webhook_allowed_sender_replies(webhook_env):
    _, client, stubs = webhook_env
    raw_body = _text_webhook_payload("15551234567", "Check progress")
    sig = _sign_payload(raw_body, "test_app_secret_456")

    res = client.post(
        "/webhook",
        data=raw_body,
        content_type="application/json",
        headers={"X-Hub-Signature-256": sig},
    )
    assert res.status_code == 200
    stubs["bot_brain"].generate_smart_bot_response.assert_called_once_with("Check progress")
    stubs["whatsapp_notifier"].send_whatsapp_interactive_buttons.assert_called_once_with(
        "15551234567", "Stub bot reply", []
    )


@pytest.mark.parametrize(
    ("raw_name", "expected"),
    [
        ("../../etc/x.pdf", "x.pdf"),
        ("a.exe", None),
        (".pdf", None),
        ("..pdf", None),
        ("my notes.pdf", "my_notes.pdf"),
        ("C:\\w\\evil.pdf", "evil.pdf"),
    ],
)
def test_sanitize_pdf_filename(webhook_env, raw_name, expected):
    server, _, _ = webhook_env
    assert server.sanitize_pdf_filename(raw_name) == expected
