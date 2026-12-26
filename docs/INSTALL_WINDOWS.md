# Installation on Windows (VS Code + PowerShell)

## 1. Install tools
| Tool | Version | Notes |
|---|---|---|
| Python | **3.11.x** (64-bit) | python.org installer. Tick *Add to PATH* and *py launcher* |
| Node.js | 22 LTS | nodejs.org |
| Git | latest | |
| VS Code extensions | Python, Pylance, ESLint, Tailwind CSS IntelliSense, Markdown Preview Mermaid Support | |
| PostgreSQL + PostGIS (optional) | PostgreSQL 16, PostGIS 3.4 via *Stack Builder* | Only if you want PostGIS locally. SQLite works out of the box |
| Docker Desktop (optional) | latest, WSL 2 backend | For the production-like stack |

Check: `py -3.11 --version`, `node -v`, `npm -v`.

## 2. Automatic setup
```powershell
cd CivicGeo_AI
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup.ps1
```
This script:
1. creates `.venv` and installs `backend/requirements.txt`;
2. creates `.env` with a random `CIVICGEO_SECRET_KEY` (copied to `backend/.env`);
3. trains the NLP model → `backend/model_store/nlp_classifier.joblib`;
4. runs `alembic upgrade head` and seeds departments, rules and demo accounts;
5. runs `npm ci` in `frontend/`.

## 3. Run
```powershell
.\scripts\start-all.ps1          # or start-backend.ps1 / start-frontend.ps1 in two terminals
```
- App: http://localhost:5173 · API docs: http://127.0.0.1:8000/docs · Health: http://127.0.0.1:8000/api/meta/health

## 4. Manual setup (if you prefer)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item .env.example backend\.env      # edit the secret
python ai_ml\training\train_nlp.py
cd backend; alembic upgrade head; python -m app.seed
uvicorn app.main:app --reload --port 8000
# new terminal
cd frontend; npm ci; npm run dev
```

## 5. Using PostgreSQL + PostGIS locally
```powershell
psql -U postgres -c "CREATE USER civicgeo WITH PASSWORD 'change-me';"
psql -U postgres -c "CREATE DATABASE civicgeo OWNER civicgeo;"
psql -U postgres -d civicgeo -c "CREATE EXTENSION postgis;"
```
In `backend\.env`: `CIVICGEO_DATABASE_URL=postgresql+psycopg2://civicgeo:change-me@localhost:5432/civicgeo`
Then: `cd backend; alembic upgrade head; python -m app.seed`.
Migration `0002` adds `geom` columns and GiST indexes. Always run Alembic **before** the first app start on Postgres.

## 6. Install the trained image model
Copy `image_classifier.onnx` and `image_classifier.json` from Colab into `backend\model_store\` and restart the backend. See `docs/MODEL_TRAINING.md`.

## 7. Optional data
- Nearby schools / hospitals for priority: `python scripts\import_osm_facilities.py --city Mysuru` (and `--city Bengaluru`).
- Official boundaries / road ownership: Admin → *Departments & routing* → *Load official GIS data*.

## 8. Troubleshooting
| Symptom | Fix |
|---|---|
| `running scripts is disabled on this system` | `Set-ExecutionPolicy -Scope Process Bypass` in that window |
| `py -3.11` not found | Install Python 3.11 with the py launcher, or use the full path to python.exe |
| `pip` build errors for bcrypt / psycopg2 | Use Python 3.11 64-bit; the pinned versions ship Windows wheels |
| `onnxruntime` DLL load failed | Install the *Microsoft Visual C++ Redistributable 2015–2022 (x64)* |
| Frontend shows *Network Error* | Backend not running on :8000, or another app holds the port (`netstat -ano | findstr :8000`) |
| Login works but everything goes to review | Expected until the image model is installed (`/api/meta/health` → `image_model.loaded:false`) |
| `table ... already exists` on `alembic upgrade` | The DB was created by app startup first. Delete `backend\civicgeo_dev.db` (`scripts\reset-dev-db.ps1`) and run Alembic first |
| Map is grey | No internet / tiles blocked; OpenStreetMap tiles need network access |
| Location button fails | Browser permission denied, or the page is not on `localhost`/HTTPS. Use map click or manual coordinates |
| Address search says unavailable | Nominatim rate limit (1/s) or network. Pick on the map instead |
| 429 Too Many Requests | Rate limiter. Wait a minute, or set `CIVICGEO_RATE_LIMIT_ENABLED=false` for local testing only |
| Docker: backend unhealthy | `docker compose logs backend`. Usually `POSTGRES_PASSWORD` or `CIVICGEO_SECRET_KEY` is missing from `.env` |
