# Deployment

## Docker Compose (recommended)
Services: `db` (postgis/postgis:16-3.4, persistent volume) → `backend` (Python 3.11 slim; runs `alembic upgrade head`, seeds config, then uvicorn with 2 workers as a non-root user) → `frontend` (Nginx serving the Vite build, reverse-proxying `/api`, with security headers and CSP).

```powershell
Copy-Item .env.example .env
# edit .env: POSTGRES_PASSWORD, CIVICGEO_SECRET_KEY (python -c "import secrets;print(secrets.token_urlsafe(48))")
docker compose up --build -d
docker compose ps            # all three should be healthy
docker compose logs -f backend
```
Open http://localhost:8080. Trained models are mounted read-only from `backend/model_store`.

Persistence: `pgdata` (database) and `uploads` (photos) are named volumes, so `docker compose down` keeps them and `down -v` deletes them.

## Production checklist
- `CIVICGEO_ENV=production`. This refuses the default secret and disables demo accounts. Create the first admin: `docker compose cp scripts/create_admin.py backend:/app/create_admin.py`, then `docker compose exec -it backend python create_admin.py --email you@example.org --name "Your Name"` (locally: `python scripts/create_admin.py --email ... --name ...`).
- Put the frontend behind HTTPS (Caddy / Traefik / Nginx with Let's Encrypt). Set `CIVICGEO_CORS_ORIGINS` to the public origin.
- Back up regularly with `pg_dump` and a copy of the `uploads` volume.
- Restrict `/docs` in Nginx if the API should not be public.
- Retention policy for photos and locations (privacy). EXIF, including GPS, is already stripped on upload.
- Monitoring: `/api/meta/health` (DB + model status) for uptime checks.
- Scale: the backend is stateless, so add workers/replicas. ONNX inference runs on CPU at about 6 ms for MobileNetV3 at 96 px in the smoke run; measure your real model with `evaluate_onnx.py`.

## Updating the model
Copy the new `image_classifier.onnx` + `.json` into `backend/model_store` → `docker compose restart backend`. The version string from the JSON appears in every stored prediction and on the Admin → AI models page.
