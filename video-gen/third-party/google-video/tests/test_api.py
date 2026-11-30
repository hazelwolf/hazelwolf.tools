"""API, MCP, job and client tests with fake google-genai clients: no network, no key, nothing billed."""

from __future__ import annotations

import asyncio
import base64
import json
import threading
from pathlib import Path
from types import SimpleNamespace

import google.auth
import pytest
from fastapi.testclient import TestClient
from google_video_service import api, client, config, core, mcp_server

MP4 = b"\x00\x00\x00\x18ftypmp42fake-video"
PNG = b"\x89PNG\r\n\x1a\nfake"
_REAL_OMNI_CLIENT = client._omni_client


class _FakeOmni:
    """client.interactions + client.files for the Gemini API backend."""

    def __init__(self):
        self.calls, self.gets, self.downloads = [], [], []
        self.gate = threading.Event()
        self.gate.set()
        self.fail: Exception | None = None
        self.mode = "inline"  # inline | uri | background | empty
        self.interactions = SimpleNamespace(create=self._create, get=self._get)
        self.files = SimpleNamespace(
            get=lambda name: SimpleNamespace(state=SimpleNamespace(name="ACTIVE")),
            download=lambda file: self.downloads.append(file) or MP4,
        )

    def _done(self):
        if self.mode == "empty":
            video = None
        elif self.mode == "uri":
            video = SimpleNamespace(data=None, uri="https://g.example/v1beta/files/abc123:download", mime_type=None)
        else:
            video = SimpleNamespace(data=base64.b64encode(MP4).decode(), uri=None, mime_type="video/mp4")
        usage = SimpleNamespace(model_dump=lambda **_: {"total_output_tokens": 57920})
        return SimpleNamespace(id="int-9", status="completed", output_video=video, output_text="", usage=usage)

    def _create(self, **kw):
        self.calls.append(kw)
        self.gate.wait(5)
        if self.fail:
            raise self.fail
        if self.mode == "background":
            return SimpleNamespace(id="int-9", status="in_progress")
        return self._done()

    def _get(self, interaction_id, timeout=None):
        self.gets.append(interaction_id)
        return self._done()


class _FakeVeo:
    """client.models.generate_videos + client.operations.get for the Vertex backend."""

    def __init__(self):
        self.calls, self.polls = [], 0
        self.filtered = False

    def _op(self, done):
        videos = (
            []
            if self.filtered
            else [SimpleNamespace(video=SimpleNamespace(video_bytes=MP4, uri=None, mime_type="video/mp4"))]
        )
        resp = SimpleNamespace(generated_videos=videos, rai_media_filtered_reasons=["child safety"])
        return SimpleNamespace(name="projects/p/operations/op1", done=done, error=None, response=resp if done else None)

    @property
    def models(self):
        return SimpleNamespace(generate_videos=lambda **kw: self.calls.append(kw) or self._op(False))

    @property
    def operations(self):
        def get(op):
            self.polls += 1
            return self._op(True)

        return SimpleNamespace(get=get)


@pytest.fixture
def fakes(monkeypatch, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "POLL_S", 0)
    monkeypatch.setattr(config, "DEFAULT_BACKEND", "omni")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GOOGLE_VIDEO_GCP_PROJECT", "test-project")
    monkeypatch.delenv("GOOGLE_VIDEO_GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(google.auth, "default", lambda **_: (object(), "test-project"))
    omni, veo = _FakeOmni(), _FakeVeo()
    monkeypatch.setattr(client, "_omni_client", lambda: omni)
    monkeypatch.setattr(client, "_veo_client", lambda: veo)
    core._jobs.clear()
    return SimpleNamespace(omni=omni, veo=veo)


@pytest.fixture
def http(fakes):
    return TestClient(api.app)


@pytest.fixture
def frame(tmp_path):
    p = tmp_path / "frame.png"
    p.write_bytes(PNG)
    return p


def _run(http, payload, wait=10):
    r = http.post("/generate", json=payload)
    assert r.status_code == 202, r.text
    return http.get(f"/jobs/{r.json()['job_id']}", params={"wait_s": wait}).json()


def test_health_reports_each_backend(http, monkeypatch, fakes):
    body = http.get("/health").json()
    assert body["default_backend"] == "omni"
    assert body["backends"]["omni"]["ready"] and body["backends"]["veo"]["ready"]
    monkeypatch.delenv("GEMINI_API_KEY")

    def no_adc(**_):
        raise google.auth.exceptions.DefaultCredentialsError("none")

    monkeypatch.setattr(google.auth, "default", no_adc)
    b = http.get("/health").json()["backends"]
    assert (b["omni"]["ready"], b["veo"]["ready"]) == (False, False)
    assert "GEMINI_API_KEY" in b["omni"]["detail"] and "application-default login" in b["veo"]["detail"]
    assert fakes.omni.calls == [] and fakes.veo.calls == []


def test_omni_text_to_video_job(http, fakes):
    job = _run(
        http, {"prompt": "waves at dusk, gulls calling", "duration_s": 6, "resolution": "1080p", "output_name": "waves"}
    )
    assert job["status"] == "done", job
    res = job["result"]
    assert (res["backend"], res["model"], res["mode"], res["audio"]) == (
        "omni",
        "gemini-omni-1.2-flash",
        "text-to-video",
        True,
    )
    assert (
        res["name"] == "waves.mp4" and Path(res["path"]).read_bytes() == MP4 and res["url"].endswith("/files/waves.mp4")
    )
    assert res["estimated_cost_usd"] == round(0.104 * 6, 2)
    call = fakes.omni.calls[0]
    assert call["input"] == "waves at dusk, gulls calling"
    assert call["response_format"] == {"type": "video", "resolution": "1080p", "duration": "6s"}
    assert http.get("/files/waves.mp4").content == MP4


def test_omni_first_and_last_frame(http, fakes, frame):
    job = _run(
        http, {"prompt": "the flower blooms", "image_path": str(frame), "last_frame_path": str(frame), "duration_s": 5}
    )
    assert job["status"] == "done", job
    items = fakes.omni.calls[0]["input"]
    assert [i["type"] for i in items] == ["image", "image", "text"]
    assert base64.b64decode(items[0]["data"]) == PNG and "generation_config" not in fakes.omni.calls[0]


def test_omni_reference_task(http, fakes, frame):
    job = _run(http, {"prompt": "this mascot dances", "reference_image_paths": [str(frame)] * 2, "duration_s": 8})
    assert job["status"] == "done", job
    assert fakes.omni.calls[0]["generation_config"] == {"video_config": {"task": "reference_to_video"}}


def test_omni_uri_delivery_downloads_file(http, fakes):
    fakes.omni.mode = "uri"
    job = _run(http, {"prompt": "x"})
    assert job["status"] == "done" and fakes.omni.downloads == ["files/abc123"]
    assert Path(job["result"]["path"]).read_bytes() == MP4


def test_omni_background_status_is_polled(http, fakes):
    fakes.omni.mode = "background"
    job = _run(http, {"prompt": "x"})
    assert job["status"] == "done" and fakes.omni.gets == ["int-9"]


def test_omni_empty_result_fails_job(http, fakes):
    fakes.omni.mode = "empty"
    job = _run(http, {"prompt": "x"})
    assert job["status"] == "failed" and "no video" in job["error"]


def test_veo_backend_override_per_request(http, fakes, frame):
    job = _run(
        http,
        {
            "prompt": "a fox trots",
            "backend": "veo",
            "image_path": str(frame),
            "negative_prompt": "blur",
            "seed": 7,
            "generate_audio": False,
            "duration_s": 6,
        },
    )
    assert job["status"] == "done", job
    res = job["result"]
    assert (res["backend"], res["model"], res["audio"], res["estimated_cost_usd"]) == (
        "veo",
        "veo-3.1-generate-001",
        False,
        1.2,
    )
    call = fakes.veo.calls[0]
    cfg = call["config"]
    assert (cfg.duration_seconds, cfg.negative_prompt, cfg.seed, cfg.generate_audio, cfg.number_of_videos) == (
        6,
        "blur",
        7,
        False,
        1,
    )
    assert call["image"].image_bytes == PNG and fakes.veo.polls == 1 and fakes.omni.calls == []


def test_veo_model_alias_picks_backend_and_references(http, fakes, frame):
    job = _run(http, {"prompt": "x", "model": "veo-fast", "reference_image_paths": [str(frame)]})
    assert job["status"] == "done", job
    cfg = fakes.veo.calls[0]["config"]
    assert fakes.veo.calls[0]["model"] == "veo-3.1-fast-generate-001"
    assert cfg.reference_images[0].reference_type.value == "ASSET" and job["result"]["duration_s"] == 8


def test_veo_filtered_fails_job(http, fakes):
    fakes.veo.filtered = True
    job = _run(http, {"prompt": "x", "backend": "veo"})
    assert job["status"] == "failed" and "child safety" in job["error"]


def test_env_default_backend(http, fakes, monkeypatch):
    monkeypatch.setattr(config, "DEFAULT_BACKEND", "veo")
    assert _run(http, {"prompt": "x"})["result"]["backend"] == "veo"


def test_dry_run_never_calls_google(http, fakes):
    r = http.post("/generate", json={"prompt": "x", "backend": "veo", "resolution": "4k", "dry_run": True})
    body = r.json()
    assert r.status_code == 202 and body["dry_run"] is True and body["backend_ready"] is True
    assert body["estimated_cost_usd"] == 4.8 and "job_id" not in body
    assert core.list_jobs() == [] and fakes.veo.calls == []


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        ({"prompt": " "}, "prompt is empty"),
        ({"prompt": "x", "backend": "sora"}, "Unknown backend"),
        ({"prompt": "x", "backend": "omni", "model": "veo"}, "not an Omni model"),
        ({"prompt": "x", "negative_prompt": "blur"}, "Omni does not support negative_prompt"),
        ({"prompt": "x", "generate_audio": False}, "generate_audio=false"),
        ({"prompt": "x", "duration_s": 20}, "3-15"),
        ({"prompt": "x", "aspect_ratio": "1:1"}, "aspect_ratio"),
        ({"prompt": "x", "backend": "veo", "duration_s": 5}, "4, 6, 8"),
        ({"prompt": "x", "model": "veo-fast", "resolution": "4k"}, "supports resolution"),
        ({"prompt": "x", "last_frame_path": "/abs/a.png"}, "needs image_path"),
        ({"prompt": "x", "image_path": "/nope/a.png"}, "not found"),
    ],
)
def test_validation_rejects_before_queuing(http, fakes, payload, needle):
    r = http.post("/generate", json=payload)
    assert r.status_code in (400, 404) and needle in r.json()["error"], r.text
    assert core.list_jobs() == []


def test_veo_reference_rules(http, fakes, frame):
    r = http.post("/generate", json={"prompt": "x", "model": "veo-lite", "reference_image_paths": [str(frame)]})
    assert "does not support reference" in r.json()["error"]
    r = http.post(
        "/generate", json={"prompt": "x", "model": "veo", "reference_image_paths": [str(frame)], "duration_s": 4}
    )
    assert "8 s only" in r.json()["error"]


@pytest.mark.parametrize(("vendor_status", "status_word"), [(429, "429"), (None, "Boom")])
def test_vendor_error_fails_job(http, fakes, vendor_status, status_word):
    fakes.omni.fail = type("Boom", (Exception,), {"status_code": vendor_status})("quota exceeded")
    job = _run(http, {"prompt": "x"})
    assert job["status"] == "failed" and "quota exceeded" in job["error"]
    assert list(config.OUTPUT_DIR.glob("*.mp4")) == []


def test_missing_key_fails_job_clearly(http, fakes, monkeypatch):
    monkeypatch.setattr(client, "_omni_client", _REAL_OMNI_CLIENT)  # raises before building an SDK client
    monkeypatch.delenv("GEMINI_API_KEY")
    job = _run(http, {"prompt": "x"})
    assert job["status"] == "failed" and "GEMINI_API_KEY" in job["error"]


def test_queued_job_and_wait_timeout(http, fakes):
    fakes.omni.gate.clear()
    r = http.post("/generate", json={"prompt": "x"})
    job = http.get(f"/jobs/{r.json()['job_id']}", params={"wait_s": 0.1}).json()
    assert job["status"] in ("queued", "running")
    assert http.get("/health").json()["active_jobs"] == 1
    fakes.omni.gate.set()
    assert http.get(f"/jobs/{job['job_id']}", params={"wait_s": 5}).json()["status"] == "done"
    assert [j["job_id"] for j in http.get("/jobs").json()] == [job["job_id"]]


def test_default_resolution_is_sent(http, fakes):
    job = _run(http, {"prompt": "x", "duration_s": 4})
    assert job["result"]["estimated_cost_usd"] == round(0.0695 * 4, 2)
    assert fakes.omni.calls[0]["response_format"]["resolution"] == "720p"


def test_full_queue_rejects_before_creating_a_job(http, fakes, monkeypatch):
    monkeypatch.setattr(config, "WORKERS", 1)
    monkeypatch.setattr(config, "MAX_QUEUED", 2)
    monkeypatch.setattr(core, "_pool", None)
    fakes.omni.gate.clear()
    first = http.post("/generate", json={"prompt": "running"}).json()["job_id"]
    for _ in range(50):  # wait until the single worker has picked it up
        if core.get_job(first)["status"] == "running":
            break
        threading.Event().wait(0.02)
    assert [http.post("/generate", json={"prompt": "q"}).status_code for _ in range(3)] == [202, 202, 429]
    assert len(core.list_jobs()) == 3
    assert http.post("/generate", json={"prompt": "q", "dry_run": True}).json()["dry_run"] is True  # free, not capped
    fakes.omni.gate.set()
    assert all(core.get_job(j["job_id"], wait_s=5)["status"] == "done" for j in core.list_jobs())


def test_unknown_job_404(http):
    assert http.get("/jobs/nope").status_code == 404


def test_img2video_upload_cleans_up(http, fakes):
    r = http.post(
        "/img2video",
        data={"prompt": "animate", "duration_s": "4"},
        files={"image": ("f.png", PNG, "image/png"), "last_frame": ("l.jpg", PNG, "image/jpeg")},
    )
    assert r.status_code == 202, r.text
    job = http.get(f"/jobs/{r.json()['job_id']}", params={"wait_s": 5}).json()
    assert job["status"] == "done" and job["result"]["mode"] == "image-to-video"
    assert [i["mime_type"] for i in fakes.omni.calls[0]["input"][:2]] == ["image/png", "image/jpeg"]
    assert list((config.OUTPUT_DIR / "inputs").iterdir()) == []


def test_files_rejects_traversal(http):
    assert http.get("/files/..%2F..%2Fetc%2Fpasswd").status_code == 404


def test_bearer_auth(monkeypatch, http):
    monkeypatch.setattr(config, "API_KEY", "s3cret")
    assert http.get("/health").status_code == 401
    assert http.get("/health", headers={"Authorization": "Bearer s3cret"}).status_code == 200


def test_mcp_tools(fakes):
    async def run():
        names = {t.name for t in await mcp_server.mcp.list_tools()}
        assert names == {"check_health", "list_video_models", "generate_video", "get_video_job", "list_video_jobs"}
        res = await mcp_server.mcp.call_tool("generate_video", {"prompt": "a fox", "dry_run": True})
        content = res[0] if isinstance(res, tuple) else res
        assert json.loads(content[0].text)["dry_run"] is True
        with pytest.raises(Exception, match="prompt is empty"):
            await mcp_server.mcp.call_tool("generate_video", {"prompt": ""})

    asyncio.run(run())


def test_model_tables_are_consistent():
    for spec in core.OMNI_MODELS.values():
        assert set(spec["price_per_s"]) == set(spec["resolutions"])
    for spec in core.VEO_MODELS.values():
        for prices in spec["price_per_s"].values():
            assert set(prices) <= set(spec["resolutions"])
    json.dumps(core.list_models())
