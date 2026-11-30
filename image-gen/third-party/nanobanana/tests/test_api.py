"""API, MCP and core tests with a fake google-genai client: no network, no key, nothing billed."""

from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from nanobanana_service import api, client, config, core, mcp_server

PNG = b"\x89PNG\r\n\x1a\nfake-image"


class _FakeInteractions:
    def __init__(self):
        self.calls = []
        self.fail: Exception | None = None
        self.no_image = False

    def create(self, **kw):
        self.calls.append(kw)
        if self.fail:
            raise self.fail
        image = None if self.no_image else SimpleNamespace(data=base64.b64encode(PNG).decode(), mime_type="image/png")
        usage = SimpleNamespace(model_dump=lambda **_: {"total_tokens": 1300})
        return SimpleNamespace(
            id="int-1", status="completed", output_image=image, output_text="Here you go", usage=usage
        )


@pytest.fixture
def fake(monkeypatch, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("NANOBANANA_GEMINI_API_KEY", raising=False)
    interactions = _FakeInteractions()
    monkeypatch.setattr(client, "_client", lambda: SimpleNamespace(interactions=interactions))
    return interactions


@pytest.fixture
def http(fake):
    return TestClient(api.app)


@pytest.fixture
def photo(tmp_path):
    p = tmp_path / "cat.png"
    p.write_bytes(PNG)
    return p


def test_health_is_local_and_reports_key(http, monkeypatch, fake):
    body = http.get("/health").json()
    assert body["key_configured"] is True and body["default_model"] == "gemini-nano-banana-2.1"
    monkeypatch.delenv("GEMINI_API_KEY")
    assert http.get("/health").json()["key_configured"] is False
    assert fake.calls == []  # health never calls Google


def test_text_to_image_writes_file(http, fake):
    r = http.post("/generate", json={"prompt": "a lighthouse at dusk", "aspect_ratio": "16:9", "output_name": "lh"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["name"] == "lh.png" and Path(body["path"]).read_bytes() == PNG
    assert body["url"].endswith("/files/lh.png") and body["estimated_cost_usd"] == 0.0336
    assert (body["mode"], body["text"], body["usage"]) == ("text-to-image", "Here you go", {"total_tokens": 1300})
    call = fake.calls[0]
    assert call["model"] == "gemini-nano-banana-2.1" and call["input"] == "a lighthouse at dusk"
    # The priced default size is sent, so Google cannot render (and bill) a different one.
    assert call["response_format"] == {"type": "image", "aspect_ratio": "16:9", "image_size": "1K"}
    assert http.get("/files/lh.png").content == PNG


def test_edit_with_paths_sends_images_and_alias(http, fake, photo):
    r = http.post(
        "/generate",
        json={"prompt": "make it a watercolor", "image_paths": [str(photo)], "model": "pro", "image_size": "4K"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "edit" and r.json()["estimated_cost_usd"] == 0.24
    call = fake.calls[0]
    assert call["model"] == "gemini-3-pro-image"
    text, image = call["input"]
    assert text == {"type": "text", "text": "make it a watercolor"}
    assert image["mime_type"] == "image/png" and base64.b64decode(image["data"]) == PNG
    assert call["response_format"]["image_size"] == "4K"


def test_edit_upload_cleans_up_inputs(http, fake):
    files = [("images", ("a.png", PNG, "image/png")), ("images", ("b.jpg", PNG, "image/jpeg"))]
    r = http.post("/edit", data={"prompt": "combine them"}, files=files)
    assert r.status_code == 200, r.text
    assert "input_images" not in r.json()
    assert [p["mime_type"] for p in fake.calls[0]["input"][1:]] == ["image/png", "image/jpeg"]
    assert list((config.OUTPUT_DIR / "inputs").iterdir()) == []


def test_dry_run_never_calls_google(http, fake, photo):
    r = http.post("/generate", json={"prompt": "x", "image_paths": [str(photo)], "dry_run": True, "model": "2"})
    body = r.json()
    assert body["dry_run"] is True and body["estimated_cost_usd"] == 0.067 and "path" not in body
    assert fake.calls == []


@pytest.mark.parametrize(
    ("payload", "status", "needle"),
    [
        ({"prompt": "  "}, 400, "prompt is empty"),
        ({"prompt": "x", "model": "dall-e"}, 400, "Unknown model"),
        ({"prompt": "x", "model": "pro", "aspect_ratio": "8:1"}, 400, "aspect_ratio"),
        ({"prompt": "x", "model": "lite", "image_size": "2K"}, 400, "image_size"),
        ({"prompt": "x", "image_paths": ["/nope/missing.png"]}, 404, "not found"),
    ],
)
def test_validation(http, fake, payload, status, needle):
    r = http.post("/generate", json=payload)
    assert r.status_code == status and needle in r.json()["error"]
    assert fake.calls == []


def test_too_many_reference_images(http, fake, photo):
    r = http.post("/generate", json={"prompt": "x", "image_paths": [str(photo)] * 15})
    assert r.status_code == 400 and "at most 14" in r.json()["error"]


def test_unknown_gemini_model_passes_through(http, fake):
    r = http.post("/generate", json={"prompt": "x", "model": "gemini-9-image", "aspect_ratio": "7:3"})
    assert r.status_code == 200 and r.json()["estimated_cost_usd"] is None
    assert fake.calls[0]["model"] == "gemini-9-image"
    assert "image_size" not in fake.calls[0]["response_format"]  # sizes unknown: Google's default


@pytest.mark.parametrize(("vendor_status", "status"), [(429, 429), (403, 403), (500, 502), (None, 502)])
def test_vendor_errors_map_to_status(http, fake, vendor_status, status):
    fake.fail = type("APIStatusError", (Exception,), {"status_code": vendor_status})("quota exceeded")
    r = http.post("/generate", json={"prompt": "x"})
    assert r.status_code == status and "quota exceeded" in r.json()["error"]
    assert list(config.OUTPUT_DIR.glob("*.png")) == []


def test_no_image_in_response_is_422(http, fake):
    fake.no_image = True
    r = http.post("/generate", json={"prompt": "x"})
    assert r.status_code == 422 and "Here you go" in r.json()["error"]


def test_missing_key_is_401(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("NANOBANANA_GEMINI_API_KEY", raising=False)
    r = TestClient(api.app).post("/generate", json={"prompt": "x"})
    assert r.status_code == 401 and "GEMINI_API_KEY" in r.json()["error"]


def test_output_names_never_collide(fake):
    a = core.generate("x", output_name="same")
    b = core.generate("x", output_name="same")
    assert (a["name"], b["name"]) == ("same.png", "same-2.png")


def test_files_rejects_traversal(http):
    assert http.get("/files/..%2F..%2Fetc%2Fpasswd").status_code == 404


def test_bearer_auth(monkeypatch, http):
    monkeypatch.setattr(config, "API_KEY", "s3cret")
    assert http.get("/health").status_code == 401
    assert http.get("/health", headers={"Authorization": "Bearer s3cret"}).status_code == 200


def test_mcp_tools_and_errors(fake):
    async def run():
        names = {t.name for t in await mcp_server.mcp.list_tools()}
        assert names == {"check_health", "list_image_models", "generate_image"}
        res = await mcp_server.mcp.call_tool("generate_image", {"prompt": "a fox", "output_name": "fox"})
        content = res[0] if isinstance(res, tuple) else res
        assert json.loads(content[0].text)["name"] == "fox.png"
        with pytest.raises(Exception, match="prompt is empty"):
            await mcp_server.mcp.call_tool("generate_image", {"prompt": ""})

    asyncio.run(run())


def test_model_table_is_consistent():
    for model_id, spec in core.MODELS.items():
        assert set(spec["price_usd"]) == set(spec["sizes"]), model_id
    assert all(v in core.MODELS for v in core.ALIASES.values())
    json.dumps(core.list_models())
