"""Test fixtures.

No trained civic-image weights exist in the repo, so the end-to-end tests install
a tiny *test-only* ONNX model ("colour-probe"): GlobalAveragePool -> Gemm that
picks the nearest colour prototype. It is real ONNX inference on real pixels via
the production code path (app.ml.image.ImageClassifier), which lets us test the
whole workflow deterministically. It is NOT a civic-issue model and is never
installed in backend/model_store.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pytest

TMP = Path(tempfile.mkdtemp(prefix="civicgeo_test_"))
BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

PROTOS = {  # RGB prototypes for the colour-probe test model
    "pothole": (200, 30, 30), "damaged_road": (120, 120, 120), "garbage": (30, 200, 30),
    "water_leakage": (30, 30, 200), "sewage_overflow": (110, 70, 20), "streetlight": (245, 245, 245),
    "electrical": (210, 210, 30), "traffic_signal": (200, 30, 200), "fallen_tree": (20, 90, 20),
    "flooding": (70, 140, 230), "public_infrastructure": (170, 120, 200), "unknown": (30, 200, 200),
}
MEAN, STD = np.array([0.485, 0.456, 0.406]), np.array([0.229, 0.224, 0.225])


def build_probe_model(path: Path) -> None:
    import onnx
    from onnx import TensorProto, helper, numpy_helper
    classes = list(PROTOS)
    P = np.array([(np.array(PROTOS[c]) / 255 - MEAN) / STD for c in classes])  # (K,3) normalised
    k = 6.0
    W = (2 * k * P).T.astype(np.float32)                 # (3,K)
    b = (-k * (P ** 2).sum(1)).astype(np.float32)        # (K,)
    g = helper.make_graph(
        [helper.make_node("GlobalAveragePool", ["input"], ["gap"]),
         helper.make_node("Flatten", ["gap"], ["flat"]),
         helper.make_node("Gemm", ["flat", "W", "b"], ["logits"])],
        "colour_probe", [helper.make_tensor_value_info("input", TensorProto.FLOAT, [None, 3, 64, 64])],
        [helper.make_tensor_value_info("logits", TensorProto.FLOAT, [None, len(classes)])],
        [numpy_helper.from_array(W, "W"), numpy_helper.from_array(b, "b")])
    onnx.save(helper.make_model(g, opset_imports=[helper.make_opsetid("", 17)], ir_version=10), str(path))
    path.with_suffix(".json").write_text(json.dumps({"version": "TEST-colour-probe", "classes": classes,
                                                     "input_size": 64, "temperature": 1.0}))


MODEL = TMP / "probe.onnx"
build_probe_model(MODEL)
os.environ.update({
    "CIVICGEO_DATABASE_URL": os.getenv("CIVICGEO_TEST_DATABASE_URL", f"sqlite:///{TMP / 'test.db'}"),
    "CIVICGEO_UPLOAD_DIR": str(TMP / "uploads"),
    "CIVICGEO_IMAGE_MODEL_PATH": str(MODEL), "CIVICGEO_IMAGE_MODEL_META": str(MODEL.with_suffix(".json")),
    "CIVICGEO_RATE_LIMIT_ENABLED": "false", "CIVICGEO_SECRET_KEY": "test-secret-key-0123456789",
})

if os.environ["CIVICGEO_DATABASE_URL"].startswith("postgresql"):
    # PostGIS mode: build schema with the real Alembic migrations (adds geom columns + GiST indexes)
    from alembic import command
    from alembic.config import Config
    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

PW = "Demo@12345"
BLR = (12.9716, 77.5946)
MYS = (12.3052, 76.6552)


def photo(category: str, seed: int = 0, size=(320, 240)) -> bytes:
    from PIL import Image
    rng = np.random.default_rng(seed)
    blocks = rng.normal(0, 22, (size[1] // 40 + 1, size[0] // 40 + 1, 1)).repeat(40, 0).repeat(40, 1)[:size[1], :size[0]]
    a = np.clip(np.array(PROTOS[category])[None, None, :] + blocks + rng.normal(0, 8, (size[1], size[0], 3)), 0, 255)
    buf = io.BytesIO(); Image.fromarray(a.astype(np.uint8)).save(buf, "JPEG"); return buf.getvalue()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def token(client, email, pw=PW):
    r = client.post("/api/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def citizen(client):
    return token(client, "citizen@civicgeo.local")


@pytest.fixture(scope="session")
def admin(client):
    return token(client, "admin@civicgeo.local")


def submit(client, hdr, category, lat, lon, desc=None, city=None, seed=0):
    data = {"latitude": str(lat), "longitude": str(lon)}
    if desc: data["description"] = desc
    if city: data["city"] = city
    return client.post("/api/complaints", headers=hdr, data=data,
                       files={"image": ("p.jpg", photo(category, seed), "image/jpeg")})
