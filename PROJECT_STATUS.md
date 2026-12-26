# PROJECT_STATUS.md

_Last updated: 18 Dec 2026 (v2: real-dataset pipeline)_

## Phase checklist

| Phase | Status | Evidence |
|---|---|---|
| 1. Project structure & environment | ✅ Done | Folder layout per spec; pinned `backend/requirements.txt`, `frontend/package.json`, `ai_ml/requirements-train.txt` |
| 2. Database, auth, RBAC | ✅ Done | 21 tables, Alembic `0001` + `0002` (PostGIS), JWT + bcrypt, roles citizen/officer/admin, officer row-level isolation |
| 3. Dataset collection & preparation | 🟡 **v2:** 25 real sources selected (`ai_ml/datasets/sources.yaml`, `docs/DATASET_INVENTORY.md`); automatic downloader + Colab notebook ready; **waiting for the Colab run** | `prepare_dataset.py` (decode check, SHA-256 + pHash dedup, cluster-aware 70/15/15 split, leakage assertion), `detection_to_classification.py`, `class_mapping.yaml`. No images downloaded (see blockers) |
| 4. Train computer-vision models | 🟡 Code ready for Colab (resumable per-model training on Drive, ONNX export with output check); **not trained yet** | `train_image.py` (MobileNetV3-L, EfficientNet-B0/V2-S, ResNet50, ConvNeXt-T; transfer learning, early stopping, temperature scaling, ONNX export) + Colab notebook. Smoke-run only (synthetic noise, 2 epochs, results discarded) |
| 5. NLP classification | ✅ Trained & evaluated | `nlp_evaluation.json`: test acc 0.926, macro-F1 0.931 (27 hand-written rows) |
| 6. Multimodal decision | ✅ Done | `app/ml/fusion.py`: auto / review / clarify / reject; text alone never auto-assigns |
| 7. GIS & routing | ✅ Done | PostGIS `ST_Contains` / `ST_DWithin` with GiST indexes; city core vs extent; corporation and road-ownership layers; review queue for anything unverified |
| 8. Dashboards | ✅ Done | Citizen, officer and admin UIs; maps, heatmap, charts, notifications |
| 9. Integration & E2E tests | ✅ Done | 23/23 pass on SQLite **and** PostgreSQL+PostGIS; browser walkthrough with screenshots |
| 10. Fixes, performance, security | ✅ Done | Fixed during testing: timezone display, unconfirmed categories shown as confirmed, stale department relation, ONNX IR version |
| 11. Docker | 🟡 Config validated | `docker compose config` OK; `up` not executed (no daemon available) |
| 12. Documentation & packaging | ✅ Done | `README.md`, `docs/*`, diagrams, screenshots, ZIP |

## Actual model metrics

| Model | Data | Result |
|---|---|---|
| NLP (TF-IDF + calibrated LR) | 119 train / 27 test, hand-written | Accuracy **92.6 %**, macro-F1 **0.931**, 2 errors (garbage ↔ sewage) |
| Image classifier | — | **Not trained.** No accuracy is claimed. The 97 % target is still open |

## Test results (actual)

`docs/test_results/pytest_sqlite.txt` and `pytest_postgis.txt`: **23 passed** each.
The end-to-end tests use a tiny *test-only* ONNX "colour-probe" model (nearest colour prototype). It exercises the real ONNX inference path on real pixels. It is **not** a civic-issue model and is never installed in `model_store`. See `docs/TEST_CASES.md` for spec tests 1–16.

## Blockers and how to resolve them

| Blocker | Why | Resolution steps |
|---|---|---|
| No trained image model | Build sandbox: CPU only, and Kaggle, Hugging Face, Roboflow and the PyTorch weight servers were blocked | 1) Download datasets + take local photos (`docs/DATASET_INVENTORY.md`). 2) `prepare_dataset.py`. 3) Run the Colab notebook. 4) Copy the `.onnx` + `.json` into `backend/model_store`. 5) `evaluate_onnx.py`, `tune_thresholds.py`. 6) Record the metrics here |
| 97 % accuracy unverified | Depends on step above | Report actual `summary.json`. Improve weak classes with more local data |
| Bengaluru corporation boundaries not loaded | No verified GeoJSON in hand for the 5 GBA corporations / 369 wards | Obtain official boundaries (GBA / Karnataka GIS portal), load via Admin → Departments & routing → *Load official GIS data* (`level=corporation`). Rules are created automatically |
| Road-ownership layer missing | Needed to decide municipal vs PWD vs NHAI for potholes/roads | Load LineStrings with `owner_type` + `department_code` from an official source. Until then, road complaints go to review |
| Unverified mappings | Traffic-signal maintenance (both cities); MCC sewage, trees, flooding, public works | Confirm with the authority, then click *Mark verified* in the admin UI |
| City extents are approximate circles | No official city-limit polygons loaded | Load official city/ward polygons; points outside the conservative core go to review meanwhile |
| `docker compose up` not executed | No Docker daemon in sandbox | Run `.\scripts\docker-up.ps1` on your laptop with Docker Desktop |
| Nearby-facility data empty | Overpass API unreachable from sandbox | `python scripts/import_osm_facilities.py --city Mysuru` (and Bengaluru) |
| Real NLP evaluation data | Seed corpus is synthetic | Collect labelled real complaints; retrain |

## Pending enhancements (not required for completion)
- Integrate a YOLO detector to localise multiple issues per photo (training cell is in the notebook).
- Email / SMS notifications (in-app notifications are implemented).
- Official government API integration (none assumed).
