import json
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend import (
    allowlist,
    audit_log,
    auth_routes,
    device_events,
    event_reviews,
    events,
    gate_devices,
    gates,
    households,
    training_export,
    users,
    vehicle_import,
    vehicles,
)
from backend.config import get_object_storage_settings, get_settings
from backend.db import make_engine
from backend.snapshots import SnapshotStore, connect_snapshot_store


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.engine = make_engine()
    yield
    app.state.engine.dispose()


router = APIRouter()


@router.get("/healthz")
def healthz(request: Request) -> dict[str, str]:
    with Session(request.app.state.engine) as session:
        session.execute(text("SELECT 1"))
    return {"status": "ok"}


async def refuse_invalid_request(request: Request, error: RequestValidationError) -> Response:
    return Response(
        json.dumps({"detail": jsonable_encoder(error.errors())}),
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        media_type="application/json",
    )


def create_app(snapshot_store: SnapshotStore | None = None) -> FastAPI:
    app = FastAPI(lifespan=lifespan)
    app.state.snapshot_store = snapshot_store or connect_snapshot_store(
        get_object_storage_settings()
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[get_settings().admin_web_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["content-type"],
    )
    app.add_exception_handler(RequestValidationError, refuse_invalid_request)
    app.include_router(router)
    app.include_router(auth_routes.router)
    app.include_router(users.router)
    app.include_router(households.router)
    app.include_router(vehicle_import.router)
    app.include_router(vehicles.router)
    app.include_router(gates.router)
    app.include_router(gate_devices.router)
    app.include_router(allowlist.router)
    app.include_router(device_events.router)
    app.include_router(events.router)
    app.include_router(event_reviews.router)
    app.include_router(training_export.router)
    app.include_router(audit_log.router)
    return app
