from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from .api import admin, auth, complaints, meta, officer
from .config import settings
from .limiter import limiter
from .seed import init_db

app = FastAPI(title="CivicGeo AI", version="1.0.0",
              description="AI-powered geo-intelligent civic issue detection, routing and resolution.")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
                   allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type"],
                   allow_credentials=False)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                         "Referrer-Policy": "strict-origin-when-cross-origin",
                         "Permissions-Policy": "geolocation=(self), camera=(self)"})
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    import logging
    logging.getLogger("civicgeo").exception("Unhandled error")
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.on_event("startup")
def startup():
    if settings.env == "production" and settings.secret_key.startswith("change-me"):
        raise RuntimeError("Set CIVICGEO_SECRET_KEY in production")
    init_db(demo=settings.env != "production")


for r in (auth.router, auth.notif, complaints.router, complaints.images, officer.router, admin.router, meta.router):
    app.include_router(r)
