"""The real google-genai SDK against mocked HTTP, for both backends: catches a wrong request field or response
field that the SimpleNamespace fakes in test_api.py cannot. No network, no credentials, nothing billed."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
import pytest
from google import genai
from google.genai import types
from google.oauth2.credentials import Credentials
from google_video_service import client, config, core

MP4 = b"\x00\x00\x00\x18ftypmp42sdk-video"
PNG = b"\x89PNG\r\n\x1a\nframe"
OP = "projects/p/locations/us-central1/publishers/google/models/veo-3.1-generate-001/operations/op1"


def _video_interaction(status="completed", video: dict | None = None) -> dict:
    steps = []
    if video is not None:
        steps = [{"type": "model_output", "content": [{"type": "video", **video}]}]
    return {"id": "int-9", "status": status, "steps": steps, "usage": {"total_output_tokens": 57920}}


class Server:
    """One httpx transport for both Google endpoints; `routes` maps (method, path suffix) to a reply."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.routes: dict[tuple[str, str], object] = {}

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        for (method, suffix), reply in self.routes.items():
            if req.method == method and req.url.path.endswith(suffix):
                out = reply(req) if callable(reply) else reply
                return out if isinstance(out, httpx.Response) else httpx.Response(200, json=out)
        return httpx.Response(404, json={"error": {"code": 404, "message": f"unrouted {req.url}"}})

    def body(self, suffix: str) -> dict:
        return json.loads(next(r for r in self.requests if r.url.path.endswith(suffix)).content)


def _http(server: Server) -> types.HttpOptions:
    return types.HttpOptions(
        httpx_client=httpx.Client(transport=httpx.MockTransport(server)),
        retry_options=types.HttpRetryOptions(attempts=1),  # the SDK backs off on 429/5xx; not under test
    )


@pytest.fixture
def google(monkeypatch, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "POLL_S", 0)
    server = Server()
    omni = genai.Client(api_key="test-key", http_options=_http(server))
    veo = genai.Client(
        vertexai=True,
        project="p",
        location="us-central1",
        credentials=Credentials(token="t"),
        http_options=_http(server),
    )
    monkeypatch.setattr(client, "_omni_client", lambda: omni)
    monkeypatch.setattr(client, "_veo_client", lambda: veo)
    return server


@pytest.fixture
def frame(tmp_path):
    p = tmp_path / "frame.png"
    p.write_bytes(PNG)
    return p


def _render(**params) -> dict:
    return core.generate(core.plan(**params))


# ---------------------------------------------------------------- omni


def test_omni_inline_video(google):
    inline = {"data": base64.b64encode(MP4).decode(), "mime_type": "video/mp4"}
    google.routes[("POST", "/interactions")] = _video_interaction(video=inline)
    res = _render(prompt="waves at dusk", duration_s=6, output_name="waves")
    assert google.body("/interactions") == {
        "model": "gemini-omni-1.2-flash",
        "input": "waves at dusk",
        "response_format": {"type": "video", "resolution": "720p", "duration": "6s"},
    }
    assert Path(res["path"]).read_bytes() == MP4 and res["name"] == "waves.mp4"
    assert (res["vendor_id"], res["usage"]) == ("int-9", {"total_output_tokens": 57920})


def test_omni_reference_task_and_image_order(google, frame):
    inline = {"data": base64.b64encode(MP4).decode(), "mime_type": "video/mp4"}
    google.routes[("POST", "/interactions")] = _video_interaction(video=inline)
    _render(prompt="the mug on a desk", reference_image_paths=[str(frame)], duration_s=4)
    body = google.body("/interactions")
    assert body["generation_config"] == {"video_config": {"task": "reference_to_video"}}
    # Images before the text, wrapped by the SDK in one user_input step.
    [step] = body["input"]
    assert step["type"] == "user_input"
    assert [c["type"] for c in step["content"]] == ["image", "text"]
    assert step["content"][0] == {"type": "image", "data": base64.b64encode(PNG).decode(), "mime_type": "image/png"}


def test_omni_background_interaction_is_polled(google):
    inline = {"data": base64.b64encode(MP4).decode(), "mime_type": "video/mp4"}
    google.routes[("POST", "/interactions")] = _video_interaction(status="in_progress")
    google.routes[("GET", "/interactions/int-9")] = _video_interaction(video=inline)
    res = _render(prompt="x", duration_s=3)
    assert Path(res["path"]).read_bytes() == MP4
    assert [r.method for r in google.requests] == ["POST", "GET"]


def test_omni_uri_video_waits_for_file_then_downloads(google):
    uri = {"uri": "https://generativelanguage.googleapis.com/v1beta/files/abc123:download?alt=media"}
    google.routes[("POST", "/interactions")] = _video_interaction(video=uri)
    google.routes[("GET", "/files/abc123")] = {"name": "files/abc123", "state": "ACTIVE", "mimeType": "video/mp4"}
    google.routes[("GET", "/files/abc123:download")] = httpx.Response(200, content=MP4)
    res = _render(prompt="x", duration_s=3)
    assert Path(res["path"]).read_bytes() == MP4


def test_omni_failed_interaction_is_422(google):
    google.routes[("POST", "/interactions")] = _video_interaction(status="failed")
    with pytest.raises(core.ServiceError, match="no video") as e:
        _render(prompt="x")
    assert e.value.status == 422


@pytest.mark.parametrize(("http_status", "status"), [(400, 400), (429, 429), (500, 502)])
def test_omni_http_errors_map_to_status(google, http_status, status):
    err = {"error": {"code": http_status, "message": "nope", "status": "X"}}
    google.routes[("POST", "/interactions")] = httpx.Response(http_status, json=err)
    with pytest.raises(core.ServiceError, match="Google API error") as e:
        _render(prompt="x")
    assert e.value.status == status


# ---------------------------------------------------------------- veo (Vertex AI)


def _veo_done(videos: list[dict] | None = None, **extra) -> dict:
    resp = {"@type": "type.googleapis.com/cloud.ai.large_models.vision.GenerateVideoResponse", **extra}
    if videos is not None:
        resp["videos"] = videos
    return {"name": OP, "done": True, "response": resp}


@pytest.mark.filterwarnings("ignore:The generate_videos method with prompt/image/video:DeprecationWarning")
def test_veo_request_parameters_and_polling(google, frame):
    google.routes[("POST", ":predictLongRunning")] = {"name": OP}
    video = {"bytesBase64Encoded": base64.b64encode(MP4).decode(), "mimeType": "video/mp4"}
    google.routes[("POST", ":fetchPredictOperation")] = _veo_done([video])
    res = _render(
        prompt="the statue turns its head",
        backend="veo",
        image_path=str(frame),
        last_frame_path=str(frame),
        duration_s=6,
        negative_prompt="blur",
        seed=7,
        generate_audio=False,
    )
    assert Path(res["path"]).read_bytes() == MP4 and res["vendor_id"] == OP
    body = google.body(":predictLongRunning")
    [instance] = body["instances"]
    assert instance["prompt"] == "the statue turns its head"
    assert instance["image"] == {"bytesBase64Encoded": base64.b64encode(PNG).decode(), "mimeType": "image/png"}
    assert instance["lastFrame"] == instance["image"]
    assert body["parameters"] == {
        "sampleCount": 1,
        "durationSeconds": 6,
        "resolution": "720p",
        "negativePrompt": "blur",
        "seed": 7,
        "generateAudio": False,
    }
    assert google.body(":fetchPredictOperation") == {"operationName": OP}


@pytest.mark.filterwarnings("ignore:The generate_videos method with prompt/image/video:DeprecationWarning")
def test_veo_reference_images(google, frame):
    google.routes[("POST", ":predictLongRunning")] = {"name": OP}
    video = {"bytesBase64Encoded": base64.b64encode(MP4).decode(), "mimeType": "video/mp4"}
    google.routes[("POST", ":fetchPredictOperation")] = _veo_done([video])
    _render(prompt="the mug on a desk", backend="veo", reference_image_paths=[str(frame), str(frame)])
    [instance] = google.body(":predictLongRunning")["instances"]
    refs = instance["referenceImages"]
    assert len(refs) == 2 and {r["referenceType"] for r in refs} == {"ASSET"}
    assert refs[0]["image"]["bytesBase64Encoded"] == base64.b64encode(PNG).decode()


@pytest.mark.filterwarnings("ignore:The generate_videos method with prompt/image/video:DeprecationWarning")
def test_veo_safety_filter_reason_is_422(google):
    google.routes[("POST", ":predictLongRunning")] = {"name": OP}
    google.routes[("POST", ":fetchPredictOperation")] = _veo_done(
        [], raiMediaFilteredCount=1, raiMediaFilteredReasons=["child safety"]
    )
    with pytest.raises(core.ServiceError, match="child safety") as e:
        _render(prompt="x", backend="veo")
    assert e.value.status == 422
