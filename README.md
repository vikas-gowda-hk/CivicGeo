# CivicGeo AI

**AI-Powered Geo-Intelligent Civic Issue Detection, Automatic Department Routing and Resolution Management System**
MCA major project · ATME College of Engineering, Mysuru

A citizen uploads a photo of a civic problem and drops a pin on the map. CivicGeo AI then:

1. classifies the **photo** (CNN, ONNX Runtime) and the **description** (NLP, English + Kannada);
2. fuses both with a calibrated **decision engine** (auto / review / clarify / reject);
3. resolves the **jurisdiction** with PostGIS (city core, corporation boundaries, road ownership);
4. assigns the complaint to the **responsible department**, or sends it to admin review when the evidence is not enough;
5. scores **priority** with explainable rules and detects **duplicates**;
6. lets officers acknowledge, work on and resolve the complaint with before/after photos, while the citizen tracks it and gives feedback.

> Assignments are **internal to CivicGeo AI**. No government system receives a complaint unless an authorised integration confirms delivery.

## Current status (honest summary)

| Component | State |
|---|---|
| Backend API, database, auth/RBAC, routing, GIS, priority, duplicates, workflows | ✅ Working. 23/23 automated tests pass on **SQLite and PostgreSQL 16 + PostGIS 3.4** |
| React dashboards (citizen / officer / admin) | ✅ Working. Driven end to end in headless Chrome (`docs/screenshots`) |
| NLP model | ✅ Trained. 92.6 % accuracy on a **27-row hand-written** test set (needs real data) |
| Image model | ⏳ **Not trained yet**: no GPU or dataset access in the build environment. The pipeline is complete and smoke-tested. Train on Colab (`docs/MODEL_TRAINING.md`). Until then every complaint goes to **admin review**; nothing is faked |
| Docker Compose | ✅ Config validated. ⏳ `docker compose up` not run (no Docker daemon in the build environment) |

Full details: [`PROJECT_STATUS.md`](PROJECT_STATUS.md).

## Quick start (Windows, VS Code, PowerShell)

Prerequisites: **Python 3.11**, **Node.js 22 LTS**, Git. PostgreSQL is optional for development (SQLite is the default).

```powershell
git clone <your-repo> CivicGeo_AI; cd CivicGeo_AI
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup.ps1        # venv, deps, .env with random secret, NLP training, migrations, demo data, npm ci
.\scripts\start-all.ps1    # backend :8000 + frontend :5173, opens the browser
```

| Demo account | Password | Role |
|---|---|---|
| citizen@civicgeo.local | Demo@12345 | Citizen |
| admin@civicgeo.local | Demo@12345 | Administrator |
| officer.mccswm@civicgeo.local | Demo@12345 | MCC – Solid Waste Management (Mysuru) |
| officer.cesc@civicgeo.local / officer.bescom@… / officer.bwssb@… / officer.mccwater@… / officer.mccelec@… / officer.mccengg@… / officer.gbacentral@… | Demo@12345 | Other departments |

Demo accounts exist only when `CIVICGEO_ENV` is not `production`. Change the password via `CIVICGEO_DEMO_PASSWORD`.

API docs: http://127.0.0.1:8000/docs · Tests: `.\scripts\run-tests.ps1`

### Docker (production-like)
```powershell
Copy-Item .env.example .env   # set POSTGRES_PASSWORD and CIVICGEO_SECRET_KEY
.\scripts\docker-up.ps1       # PostGIS + FastAPI + Nginx → http://localhost:8080
```

## Project structure

```
CivicGeo_AI/
├─ backend/                FastAPI app
│  ├─ app/api/             auth, complaints, officer, admin, meta routers
│  ├─ app/ml/              categories (single source of truth), image (ONNX), nlp, fusion
│  ├─ app/gis/             PostGIS / Shapely spatial queries
│  ├─ app/routing/         department routing engine
│  ├─ app/services/        intake pipeline, priority, duplicates
│  ├─ app/authentication/  JWT, bcrypt, RBAC, audit
│  ├─ data/jurisdictions.json  departments, routing rules, approximate city extents (with sources)
│  ├─ migrations/          Alembic (0001 schema, 0002 PostGIS geom + GiST)
│  ├─ model_store/         put image_classifier.onnx/.json here; nlp_classifier.joblib
│  └─ tests/               23 end-to-end + security + unit tests
├─ frontend/               React 18 + TS + Vite + Tailwind + Leaflet + Recharts, Nginx config
├─ ai_ml/
│  ├─ datasets/            class_mapping.yaml, NLP seed corpus
│  ├─ preprocessing/       prepare_dataset.py (pHash dedup, leakage-safe split), detection_to_classification.py
│  ├─ training/            train_image.py (4 architectures), train_nlp.py
│  ├─ evaluation/          evaluate_onnx.py, tune_thresholds.py
│  ├─ notebooks/           Colab GPU notebook
│  └─ reports/             actual evaluation outputs
├─ docs/                   architecture, install, training, deployment, tests, report, viva, screenshots, diagrams
├─ scripts/                PowerShell helpers, OSM facility importer
├─ docker-compose.yml  ·  .env.example  ·  PROJECT_STATUS.md
```

## Documentation
- [Windows install & troubleshooting](docs/INSTALL_WINDOWS.md)
- [Architecture, DFD, use case, sequence, ER diagrams](docs/ARCHITECTURE.md) (PNG exports in `docs/diagrams/`)
- [**Colab step-by-step (start here for training)**](docs/COLAB_STEP_BY_STEP.md) · [Model training & actual metrics](docs/MODEL_TRAINING.md) · [Dataset inventory](docs/DATASET_INVENTORY.md)
- [Deployment](docs/DEPLOYMENT.md) · [Test cases & results](docs/TEST_CASES.md)
- [Academic report content](docs/ACADEMIC_REPORT.md) · [Viva, demo & seminar guide](docs/VIVA_AND_DEMO.md)

Map data © OpenStreetMap contributors (ODbL). Geocoding by Nominatim, limited to 1 request per second per its usage policy.
