from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.api import (
    auth,
    batch_results,
    batches,
    experiments,
    gif,
    health,
    history,
    illumination,
    jobs,
    params,
    plots,
    precheck,
    preview,
    results,
    setups,
    upload,
    videos,
)
from app.api.deps import get_current_user
from app.config import get_settings

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Moving Chlamydomonas API",
        version="0.1.0",
        description="API contract and backend for Moving Chlamydomonas MVP",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Health check
    app.include_router(health.router, prefix="/api")

    # Authentication (login is public; /me has its own dependency)
    app.include_router(auth.router, prefix="/api")

    # Protected API routers
    protected_routers = [
        experiments.router,
        illumination.router,
        upload.router,
        preview.router,
        preview.experiments_router,
        params.router,
        # Before jobs.router: /jobs/precheck is a fixed path under /jobs.
        precheck.router,
        # Before jobs.router, so /jobs/batch/... is never read as a job ID.
        batches.router,
        batch_results.router,
        jobs.router,
        plots.router,
        results.router,
        gif.router,
        history.router,
        videos.router,
        setups.router,
    ]
    for router in protected_routers:
        app.include_router(
            router,
            prefix="/api",
            dependencies=[Depends(get_current_user)],
        )

    @app.middleware("http")
    async def serve_frontend(request: Request, call_next):
        response = await call_next(request)
        if response.status_code != 404:
            return response

        path = request.url.path.lstrip("/")
        if path == "api" or path.startswith("api/"):
            return response

        frontend_dir = FRONTEND_DIST.resolve()
        requested_file = (frontend_dir / path).resolve()
        if not requested_file.is_relative_to(frontend_dir):
            return response

        if requested_file.is_file():
            return FileResponse(requested_file)
        if Path(path).suffix:
            return response

        index_file = frontend_dir / "index.html"
        if not index_file.is_file():
            return response
        return FileResponse(index_file)

    return app


app = create_app()
