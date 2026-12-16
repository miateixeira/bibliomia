from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.core.settings import get_settings

WEB_DIR = Path(__file__).resolve().parent / "web"
STATIC_DIR = WEB_DIR / "static"

# Guest (non-ingress, direct LAN) access: browse + checkout/return only.
# Admin-only actions (add copies, manage locations) are blocked.
GUEST_ALLOWED_EXACT = {
    "/health",
    "/",
    "/checkout",
    "/return",
    "/browse",
    "/favicon.ico",
    "/v1/access",
    "/v1/books/resolve",
    "/v1/books",
    "/v1/loans",
    "/v1/loans/active",
    "/v1/summary",
    "/v1/borrowers",
    "/v1/locations",  # read-only for browse filters
}
GUEST_ALLOWED_PREFIXES = (
    "/static/",
    "/v1/copies",
    "/v1/books/",  # GET book detail
)
GUEST_ALLOWED_LOAN_RETURN_RE = r"^/v1/loans/\d+/return$"

# Pages that guests should be redirected away from (admin-only).
GUEST_REDIRECT_PAGES = {"/add", "/locations"}


def _is_guest_allowed(path: str) -> bool:
    import re

    if path in GUEST_ALLOWED_EXACT:
        return True
    if any(path == p or path.startswith(p) for p in GUEST_ALLOWED_PREFIXES):
        return True
    if re.match(GUEST_ALLOWED_LOAN_RETURN_RE, path):
        return True
    return False


def _is_guest_request(request: Request) -> bool:
    # HA ingress requests include X-Ingress-Path. Treat them as authenticated/household admin.
    return "x-ingress-path" not in request.headers


def _role_for_request(request: Request) -> str:
    s = request.app.state.settings
    if s.guest_access == "checkout_only" and _is_guest_request(request):
        return "guest"
    return "admin"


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
            if path in GUEST_REDIRECT_PAGES:
                # Send guests to browse instead of a raw 403.
                return RedirectResponse(url=(root + "/browse") if root else "browse", status_code=302)
            if not _is_guest_allowed(path):
                return JSONResponse({"detail": "Not available on guest access."}, status_code=403)
            # Extra method restriction for guest: read/circulation only.
            if path.startswith("/v1/borrowers") and request.method not in {"GET"}:
                return JSONResponse({"detail": "Not available on guest access."}, status_code=403)
            if path.startswith("/v1/copies") and request.method not in {"GET"}:
                return JSONResponse({"detail": "Not available on guest access."}, status_code=403)
            if path.startswith("/v1/books") and request.method not in {"GET"}:
                return JSONResponse({"detail": "Not available on guest access."}, status_code=403)
            if path.startswith("/v1/locations") and request.method not in {"GET"}:
                return JSONResponse({"detail": "Not available on guest access."}, status_code=403)
            if path == "/v1/loans" and request.method not in {"GET", "POST"}:
                return JSONResponse({"detail": "Not available on guest access."}, status_code=403)
        return await call_next(request)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/v1/access", tags=["access"])
    def access_info(request: Request) -> dict[str, object]:
        role = _role_for_request(request)
        is_admin = role == "admin"
        return {
            "role": role,
            "can_browse": True,
            "can_checkout": True,
            "can_return": True,
            "can_add_copy": is_admin,
            "can_manage_locations": is_admin,
            "household_members": request.app.state.settings.household_members,
            "default_owner_name": request.app.state.settings.default_owner_name,
        }

    @app.get("/", include_in_schema=False)
    def library_page() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/add", include_in_schema=False)
    def add_page() -> FileResponse:
        return FileResponse(WEB_DIR / "add.html")

    @app.get("/checkout", include_in_schema=False)
    def checkout_page() -> FileResponse:
        # Legacy route: send to library (scan/checkout flow is unified there).
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/return", include_in_schema=False)
    def return_page() -> FileResponse:
        # Legacy route: send to library (scan/return flow is unified there).
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/browse", include_in_schema=False)
    def browse_page() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/locations", include_in_schema=False)
    def locations_page() -> FileResponse:
        return FileResponse(WEB_DIR / "locations.html")

    app.include_router(api_router, prefix="/v1")
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app


app = create_app()
