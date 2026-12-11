from __future__ import annotations

import pytest

from creator_os.adapters.postiz import (
    PostizClient,
    build_post_payload,
    build_settings,
)
from creator_os.config import ConfigError, PlatformTarget
from creator_os.errors import PublishError
from creator_os.models import PlatformCopy


def test_client_lists_integrations_and_sends_auth(fake_postiz):
    client = PostizClient(fake_postiz.url, "secret-key", sleep=lambda _: None)
    integrations = client.list_integrations()
    assert integrations[0]["id"] == "i-x"
    assert fake_postiz.requests[-1]["auth"] == "secret-key"


def test_create_post_payload_and_response(fake_postiz):
    client = PostizClient(fake_postiz.url, "secret-key", sleep=lambda _: None)
    response = client.create_post({"type": "draft", "posts": []})
    assert response["id"].startswith("post-")
    body = fake_postiz.requests[-1]["body"]
    assert body["type"] == "draft"


def test_analytics_retries_rate_limit(fake_postiz_retry):
    client = PostizClient(fake_postiz_retry.url, "secret-key", retries=2, sleep=lambda _: None)
    payload = client.analytics("i-x")
    assert payload["impressions"] == 8000
    assert [item["path"] for item in fake_postiz_retry.requests] == ["/analytics/i-x", "/analytics/i-x"]


def test_client_raises_on_4xx(fake_postiz):
    client = PostizClient(fake_postiz.url, "secret-key", sleep=lambda _: None)
    with pytest.raises(PublishError) as exc:
        client.analytics("missing")
    assert "404" in str(exc.value)


def test_youtube_settings_need_a_title():
    with pytest.raises(ConfigError) as exc:
        build_settings("youtube", {}, title="")
    assert "title" in str(exc.value)
    settings = build_settings("youtube", {"type": "public"}, title="My video")
    assert settings["__type"] == "youtube"
    assert settings["title"] == "My video"
    assert settings["selfDeclaredMadeForKids"] == "no"


def test_tiktok_defaults_fill_required_fields():
    settings = build_settings("tiktok")
    assert settings["content_posting_method"] == "DIRECT_POST"
    assert settings["privacy_level"] == "PUBLIC_TO_EVERYONE"


def test_unsupported_platform_lists_choices():
    with pytest.raises(ConfigError) as exc:
        build_settings("myspace")
    assert "unsupported platform" in str(exc.value)


def test_build_payload_groups_each_target():
    targets = [
        PlatformTarget("x", "i-x", {"who_can_reply_post": "everyone"}),
        PlatformTarget("linkedin", "i-li", {}),
    ]
    copies = {
        "x": PlatformCopy("x", "hello x", hook="h"),
        "linkedin": PlatformCopy("linkedin", "hello li"),
    }
    payload = build_post_payload(kind="draft", date=None, targets=targets, copies=copies, tags=["t"])
    assert payload["type"] == "draft"
    assert [post["integration"]["id"] for post in payload["posts"]] == ["i-x", "i-li"]
    assert payload["posts"][0]["settings"]["__type"] == "x"
    assert payload["tags"] == ["t"]


def test_scheduled_payload_requires_a_date():
    with pytest.raises(ConfigError):
        build_post_payload(kind="schedule", date=None, targets=[], copies={})
