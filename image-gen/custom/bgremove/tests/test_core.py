import numpy as np
import pytest
from bgremove import core
from PIL import Image, ImageDraw


def _diagram(tmp_path, bg=(254, 254, 254)):
    """White page with dark text-like strokes, an 'o' with a hole, and a framed white panel with text on it."""
    img = Image.new("RGB", (200, 120), bg)
    d = ImageDraw.Draw(img)
    d.ellipse((10, 10, 40, 40), outline=(20, 20, 60), width=4)  # letter 'o': hole inside should go
    d.line((50, 20, 90, 20), fill=(30, 100, 220), width=3)  # arrow
    d.ellipse((100, 10, 190, 100), fill=(230, 150, 40))  # orange frame
    d.rectangle((120, 30, 170, 80), fill=(255, 255, 255))  # white paper inside the frame: stays
    d.line((125, 50, 165, 50), fill=(40, 40, 40), width=2)  # text on the paper
    path = tmp_path / "in.png"
    img.save(path)
    return path


def test_flat_removes_page_keeps_content(tmp_path):
    r = core.remove_background(_diagram(tmp_path), hole_area=500)
    a = np.asarray(Image.open(r.output))[..., 3]
    assert r.output.name == "in-transparent.png"
    assert a[2, 2] == 0  # page
    assert a[60, 60] == 0  # page in the middle (bg 254, pixel 254)
    assert a[25, 25] == 0  # hole of the 'o'
    assert a[10 + 1, 25] > 200  # 'o' stroke
    assert a[20, 70] > 200  # arrow
    assert a[40, 145] == 255  # white paper inside the frame
    assert a[45, 125] == 255  # paper next to its text
    assert r.background == "#fefefe"


def test_pure_white_on_near_white_bg_is_transparent(tmp_path):
    img = Image.new("RGB", (50, 50), (254, 254, 254))
    img.putpixel((25, 25), (255, 255, 255))
    p = tmp_path / "w.png"
    img.save(p)
    a = np.asarray(Image.open(core.remove_background(p).output))[..., 3]
    assert a.max() == 0


def test_antialiased_edge_is_dark_not_grey(tmp_path):
    img = Image.new("RGB", (30, 30), (255, 255, 255))
    for x in range(30):
        img.putpixel((x, 15), (128, 128, 128))  # half-covered black pixel row
    p = tmp_path / "aa.png"
    img.save(p)
    out = np.asarray(Image.open(core.remove_background(p).output)).astype(int)
    assert 100 < out[15, 10, 3] < 160
    assert out[15, 10, :3].max() < 40


def test_remove_enclosed_and_never_overwrite(tmp_path):
    p = _diagram(tmp_path)
    r1 = core.remove_background(p, keep_enclosed=False)
    r2 = core.remove_background(p, keep_enclosed=False)
    assert r1.output != r2.output
    assert np.asarray(Image.open(r1.output))[40, 145, 3] == 0


def test_explicit_bg_trim_and_preview(tmp_path):
    p = _diagram(tmp_path, bg=(0, 128, 0))
    r = core.remove_background(p, tmp_path / "o.webp", background="#008000", trim_pad=2, preview=True)
    assert r.size[0] < 200 and r.preview and r.preview.exists()


def test_errors(tmp_path):
    with pytest.raises(core.ServiceError):
        core.remove_background(tmp_path / "missing.png")
    p = _diagram(tmp_path)
    with pytest.raises(core.ServiceError):
        core.remove_background(p, tmp_path / "o.jpg")
    with pytest.raises(core.ServiceError):
        core.remove_background(p, background="#zz")


class _FakeRembg:
    """Stands in for rembg: makes the left half transparent, so tests need no model or download."""

    sessions: list[str] = []

    @classmethod
    def new_session(cls, model):
        cls.sessions.append(model)
        return model

    @staticmethod
    def remove(img, session=None):
        out = img.convert("RGBA")
        a = np.asarray(out).copy()
        a[:, : a.shape[1] // 2, 3] = 0
        return Image.fromarray(a, "RGBA")


def test_subject_mode_uses_rembg(tmp_path, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "rembg", _FakeRembg)
    r = core.remove_background(_diagram(tmp_path), mode="subject", model="u2net")
    a = np.asarray(Image.open(r.output))[..., 3]
    assert r.mode == "subject" and r.background is None
    assert _FakeRembg.sessions[-1] == "u2net"
    assert a[60, 10] == 0 and a[60, 190] == 255
    assert 0.45 < r.transparent_fraction < 0.55


def test_subject_mode_without_ml_extra_says_how_to_install(tmp_path, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "rembg", None)  # makes `import rembg` raise ImportError
    with pytest.raises(core.ServiceError, match="uv sync --extra ml"):
        core.remove_background(_diagram(tmp_path), mode="subject")


def test_unknown_mode_is_rejected(tmp_path):
    with pytest.raises(core.ServiceError, match="mode must be"):
        core.remove_background(_diagram(tmp_path), mode="magic")


@pytest.mark.parametrize("edge", [0, 1])
def test_background_within_tolerance_is_fully_cleared(tmp_path, edge):
    img = Image.new("RGB", (40, 40), (255, 255, 255))
    for x in range(0, 40, 2):
        img.putpixel((x, 0), (237, 237, 237))  # #ededed: within tolerance 0.08 of white, on the border
    ImageDraw.Draw(img).rectangle((15, 15, 25, 25), fill=(20, 20, 20))
    p = tmp_path / "g.png"
    img.save(p)
    r = core.remove_background(p, background="#ffffff", tolerance=0.08, edge=edge)
    a = np.asarray(Image.open(r.output))[..., 3]
    assert a[0, 0] == 0 and a[0, 2] == 0  # the light-grey border pixels are gone, not left at alpha ~8
    assert a[20, 20] == 255
