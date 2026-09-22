from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router

WEB_DIR = Path(__file__).resolve().parent / "web"
STATIC_DIR = WEB_DIR / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="Bibliomia", version="0.1.0")

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/checkout", include_in_schema=False)
    def checkout_page() -> FileResponse:
        return FileResponse(WEB_DIR / "checkout.html")

    @app.get("/return", include_in_schema=False)
    def return_page() -> FileResponse:
        return FileResponse(WEB_DIR / "return.html")

    @app.get("/browse", include_in_schema=False)
    def browse_page() -> FileResponse:
        return FileResponse(WEB_DIR / "browse.html")

    app.include_router(api_router, prefix="/v1")
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app


app = create_app()
