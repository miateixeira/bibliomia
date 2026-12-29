from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.api.routes import router as api_router
from app.core.access import GUEST_REDIRECT_PAGES, is_guest_allowed
from app.core.settings import Settings, get_settings
from app.db.session import get_db
from app.services.ha_members import resolve_default_owner_name
from app.services.owner_settings import resolved_owner_names
from app.version import APP_VERSION

WEB_DIR = Path(__file__).resolve().parent / "web"
STATIC_DIR = WEB_DIR / "static"


def _is_guest_request(request: Request) -> bool:
    # HA ingress requests include X-Ingress-Path. Treat them as authenticated/household admin.
    return "x-ingress-path" not in request.headers


def _role_for_request(request: Request) -> str:
    s = request.app.state.settings
    if s.guest_access == "checkout_only" and _is_guest_request(request):
        return "guest"
    return "admin"


def _no_store(response: Response) -> Response:
    # HA's mobile WebView can otherwise keep serving an old index.html after an add-on
    # update. Versioned asset URLs help, but the HTML itself must never be cached.
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


def _page(filename: str) -> HTMLResponse:
    html = (WEB_DIR / filename).read_text(encoding="utf-8")
    return HTMLResponse(html.replace("__BIBLIOMIA_VERSION__", APP_VERSION))


def create_app(settings=None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Bibliomia", version=APP_VERSION, root_path=settings.root_path)
    app.state.settings = settings
    app.dependency_overrides[get_settings] = lambda: settings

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
                return _no_store(
                    RedirectResponse(url=(root + "/browse") if root else "browse", status_code=302)
                )
            if not is_guest_allowed(request.method, path):
                return _no_store(
                    JSONResponse({"detail": "Not available on guest access."}, status_code=403)
                )
        return _no_store(await call_next(request))

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": APP_VERSION}

    @app.get("/v1/access", tags=["access"])
    def access_info(
        request: Request,
        db: Annotated[Session, Depends(get_db)],
        settings: Annotated[Settings, Depends(get_settings)],
    ) -> dict[str, object]:
        role = _role_for_request(request)
        is_admin = role == "admin"
        members = resolved_owner_names(db, settings)
        default_owner = resolve_default_owner_name(members, settings.default_owner_name)
        return {
            "version": APP_VERSION,
            "role": role,
            "can_browse": True,
            "can_checkout": True,
            "can_return": True,
            "can_add_copy": is_admin,
            "can_manage_locations": is_admin,
            "can_manage_copies": is_admin,
            "can_manage_owners": is_admin,
            "can_view_active_loans": is_admin,
            "household_members": members,
            "default_owner_name": default_owner,
        }

    @app.get("/", include_in_schema=False)
    def library_page() -> HTMLResponse:
        return _page("index.html")

    @app.get("/add", include_in_schema=False)
    def add_page() -> HTMLResponse:
        return _page("add.html")

    @app.get("/checkout", include_in_schema=False)
    def checkout_page() -> HTMLResponse:
        # Compatibility alias: send legacy checkout URLs to the unified Library.
        return _page("index.html")

    @app.get("/return", include_in_schema=False)
    def return_page() -> HTMLResponse:
        # Compatibility alias: send legacy return URLs to the unified Library.
        return _page("index.html")

    @app.get("/browse", include_in_schema=False)
    def browse_page() -> HTMLResponse:
        return _page("index.html")

    @app.get("/locations", include_in_schema=False)
    def locations_page() -> HTMLResponse:
        return _page("locations.html")

    app.include_router(api_router, prefix="/v1")
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app


app = create_app()
print(f"Bibliomia version {APP_VERSION} started", flush=True)
