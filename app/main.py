from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.core.settings import get_settings

WEB_DIR = Path(__file__).resolve().parent / "web"
STATIC_DIR = WEB_DIR / "static"

# Guest (non-ingress, direct LAN) access is limited to checkout/return flows.
GUEST_ALLOWED_EXACT = {
    "/health",
    "/checkout",
    "/return",
    "/favicon.ico",
    "/v1/books/resolve",
    "/v1/loans",
    "/v1/loans/active",
    "/v1/summary",
    "/v1/borrowers",
}
GUEST_ALLOWED_PREFIXES = (
    "/static/",
    "/v1/copies",
)
GUEST_ALLOWED_LOAN_RETURN_RE = r"^/v1/loans/\d+/return$"


def _is_guest_allowed(path: str) -> bool:
    import re

    if path in GUEST_ALLOWED_EXACT:
        return True
    if any(path == p or path.startswith(p) for p in GUEST_ALLOWED_PREFIXES):
        # /v1/copies and /v1/copies/{id} (GET) are needed for checkout/return; block other /v1/copies* writes by method at route level is overkill,
        # but guest flow only needs GET/POST create copy is not guest. We restrict method below.
        return True
    if re.match(GUEST_ALLOWED_LOAN_RETURN_RE, path):
        return True
    return False


def _is_guest_request(request: Request) -> bool:
    # HA ingress requests include X-Ingress-Path. Treat them as authenticated/household.
    return "x-ingress-path" not in request.headers


def create_app(settings=None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Bibliomia", version="0.1.0", root_path=settings.root_path)
    app.state.settings = settings

    @app.middleware("http")
    async def guest_access_guard(request: Request, call_next):
        s = request.app.state.settings
        if s.guest_access == "checkout_only" and _is_guest_request(request):
            path = request.url.path
            # Normalize root_path-prefixed paths if present.
            root = (s.root_path or "").rstrip("/")
            if root and path.startswith(root):
                path = path[len(root):] or "/"
            if not _is_guest_allowed(path):
                return JSONResponse({"detail": "Not available on guest access."}, status_code=403)
            # Extra method restriction for guest: only safe methods on some endpoints.
            if path.startswith("/v1/borrowers") and request.method not in {"GET"}:
                return JSONResponse({"detail": "Not available on guest access."}, status_code=403)
            if path.startswith("/v1/copies") and request.method not in {"GET"}:
                return JSONResponse({"detail": "Not available on guest access."}, status_code=403)
            if path == "/v1/loans" and request.method not in {"GET", "POST"}:
                return JSONResponse({"detail": "Not available on guest access."}, status_code=403)
        return await call_next(request)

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

    @app.get("/locations", include_in_schema=False)
    def locations_page() -> FileResponse:
        return FileResponse(WEB_DIR / "locations.html")

    app.include_router(api_router, prefix="/v1")
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app


app = create_app()
