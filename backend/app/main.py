from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import engine, Base
from app.api import sessions as sessions_api
from app.api import audit as audit_api
from app.api import devices as devices_api
from app.api import stats as stats_api

app = FastAPI(title="Data Review UI", redirect_slashes=False)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sessions_api.router, prefix="/api/v1/sessions", tags=["sessions"])
app.include_router(audit_api.router, prefix="/api/v1/audit", tags=["audit"])
app.include_router(devices_api.router, prefix="/api/v1/devices", tags=["devices"])
app.include_router(stats_api.router, prefix="/api/v1/stats", tags=["stats"])


@app.on_event("startup")
async def startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
