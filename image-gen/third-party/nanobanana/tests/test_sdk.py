"""The real google-genai SDK against mocked HTTP: catches a wrong request field or response field that the
SimpleNamespace fakes in test_api.py cannot. No network, no key, nothing billed."""

from __future__ import annotations

import base64
import json

import httpx
import pytest
from google import genai
from google.genai import types
from nanobanana_service import client, config, core

PNG = b"\x89PNG\r\n\x1a\nsdk-image"


class Gemini:
    """An httpx transport playing the Gemini Interactions endpoint with the wire format the SDK parses."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.reply = self.image_reply

    @staticmethod
    def image_reply(_req):
        return httpx.Response(
            200,
            json={
                "id": "int-42",
                "status": "completed",
                "steps": [
                    {"type": "user_input", "content": [{"type": "text", "text": "ignored"}]},
                    {
                        "type": "model_output",
                        "content": [
                            {"type": "text", "text": "Here is your lighthouse."},
                            {"type": "image", "data": base64.b64encode(PNG).decode(), "mime_type": "image/png"},
                        ],
                    },
                ],
                "usage": {"total_input_tokens": 12, "total_output_tokens": 1290, "total_tokens": 1302},
            },
        )

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        return self.reply(req)

    def body(self, i: int = -1) -> dict:
        return json.loads(self.requests[i].content)


@pytest.fixture
def gemini(monkeypatch, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    server = Gemini()
    sdk = genai.Client(
        api_key="test-key",
        http_options=types.HttpOptions(
            httpx_client=httpx.Client(transport=httpx.MockTransport(server)),
            retry_options=types.HttpRetryOptions(attempts=1),  # the SDK backs off on 429/5xx; not under test
        ),
    )
    monkeypatch.setattr(client, "_client", lambda: sdk)
    return server


def test_text_to_image_request_and_response(gemini):
    res = core.generate("a lighthouse at dusk", aspect_ratio="16:9", output_name="lh")
    req = gemini.requests[0]
    assert req.method == "POST" and req.url.path.endswith("/interactions")
    assert req.headers["x-goog-api-key"] == "test-key"
    assert gemini.body() == {
        "model": "gemini-nano-banana-2.1",
        "input": "a lighthouse at dusk",
        "response_format": {"type": "image", "aspect_ratio": "16:9", "image_size": "1K"},
    }
    assert config.OUTPUT_DIR.joinpath("lh.png").read_bytes() == PNG
    assert (res["mime_type"], res["text"], res["interaction_id"]) == ("image/png", "Here is your lighthouse.", "int-42")
    assert res["usage"]["total_tokens"] == 1302


def test_edit_sends_text_then_inline_images(gemini, tmp_path):
    photo = tmp_path / "mug.jpg"
    photo.write_bytes(b"\xff\xd8fake-jpeg")
    core.generate("make it a watercolor", image_paths=[str(photo)], model="pro", image_size="2K")
    body = gemini.body()
    assert body["model"] == "gemini-3-pro-image"
    # On the wire the SDK wraps a content list in one user_input step.
    assert body["input"] == [
        {
            "type": "user_input",
            "content": [
                {"type": "text", "text": "make it a watercolor"},
                {"type": "image", "data": base64.b64encode(b"\xff\xd8fake-jpeg").decode(), "mime_type": "image/jpeg"},
            ],
        }
    ]
    assert body["response_format"] == {"type": "image", "image_size": "2K"}


def test_text_only_reply_is_422_with_the_models_reason(gemini):
    gemini.reply = lambda _req: httpx.Response(
        200,
        json={
            "id": "int-7",
            "status": "completed",
            "steps": [{"type": "model_output", "content": [{"type": "text", "text": "I can't draw that."}]}],
        },
    )
    with pytest.raises(core.ServiceError, match="can't draw that") as e:
        core.generate("x")
    assert e.value.status == 422
    assert list(config.OUTPUT_DIR.iterdir()) == []


@pytest.mark.parametrize(("http_status", "status"), [(400, 400), (403, 403), (429, 429), (500, 502)])
def test_sdk_http_errors_map_to_status(gemini, http_status, status):
    gemini.reply = lambda _req: httpx.Response(
        http_status, json={"error": {"code": http_status, "message": "nope", "status": "X"}}
    )
    with pytest.raises(core.ServiceError, match="Gemini API error") as e:
        core.generate("x")
    assert e.value.status == status
