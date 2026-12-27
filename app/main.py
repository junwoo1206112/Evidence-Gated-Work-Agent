from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware

from app.api import pages, routes
from app.config import Settings
from app.db import Database
from app.errors import AppError
from app.services.corpus import load_corpus
from app.services.workflow import WorkflowService
from app.version import APP_NAME, APP_VERSION

logger = logging.getLogger(__name__)

CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


class _BodyTooLarge(Exception):
    pass


class BodySizeLimitMiddleware:
    """Pure ASGI byte counter.

    Content-Length is a fast path, but the middleware also counts streamed
    request chunks so a chunked upload cannot bypass the limit.
    """

    def __init__(self, app, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http" or scope.get("method") not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return

        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        raw_length = headers.get(b"content-length")
        if raw_length:
            try:
                length = int(raw_length)
            except ValueError:
                length = 0
            if length > self.max_bytes:
                await self._reject(send)
                return

        total = 0
        started = False

        async def wrapped_send(message):
            nonlocal started
            if message.get("type") == "http.response.start":
                started = True
            await send(message)

        async def limited_receive():
            nonlocal total
            message = await receive()
            if message.get("type") == "http.request":
                total += len(message.get("body", b""))
                if total > self.max_bytes:
                    raise _BodyTooLarge
            return message

        try:
            await self.app(scope, limited_receive, wrapped_send)
        except _BodyTooLarge:
            if not started:
                await self._reject(send)

    async def _reject(self, send) -> None:
        body = json.dumps(
            {
                "error": {
                    "code": "E_BODY_TOO_LARGE",
                    "message": f"요청 본문은 {self.max_bytes}바이트 이하여야 합니다.",
                }
            },
            ensure_ascii=False,
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        limit_per_minute: int,
        trust_proxy_headers: bool = False,
        window_seconds: float = 60.0,
        sweep_interval_seconds: float = 60.0,
        max_tracked_keys: int = 10_000,
    ) -> None:
        super().__init__(app)
        self.limit = limit_per_minute
        self.trust_proxy_headers = trust_proxy_headers
        self.window = window_seconds
        self.sweep_interval = sweep_interval_seconds
        self.max_tracked_keys = max_tracked_keys
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._last_sweep = float("-inf")
        self._lock = threading.Lock()

    def _client_key(self, request: Request) -> str:
        if self.trust_proxy_headers:
            forwarded = request.headers.get("x-forwarded-for")
            if forwarded:
                # A trusted reverse proxy appends the address it observed to the
                # right end of the chain. Everything to the left of that hop is
                # client-supplied and spoofable, so only the right-most non-empty
                # hop is a usable bucket key.
                hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
                if hops:
                    return hops[-1]
        return request.client.host if request.client else "unknown"

    def _sweep(self, now: float) -> None:
        """Drop entries outside the window and remove now-empty buckets.

        Without this, a bucket that is never revisited keeps its expired
        entries forever, so tracked memory grows without bound.
        """
        self._last_sweep = now
        for key in list(self._hits):
            bucket = self._hits[key]
            while bucket and bucket[0] < now - self.window:
                bucket.popleft()
            if not bucket:
                del self._hits[key]

    async def dispatch(self, request: Request, call_next):
        if self.limit <= 0 or not request.url.path.startswith("/api"):
            return await call_next(request)
        client = self._client_key(request)
        now = time.monotonic()
        with self._lock:
            bucket = self._hits[client]
            while bucket and bucket[0] < now - self.window:
                bucket.popleft()
            if len(bucket) >= self.limit:
                retry_after = max(1, int(self.window - (now - bucket[0])))
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                    content={
                        "error": {
                            "code": "E_RATE_LIMITED",
                            "message": "요청이 너무 많습니다. 잠시 후 다시 시도해주세요.",
                            "retry_after_seconds": retry_after,
                        }
                    },
                )
            bucket.append(now)
            if len(self._hits) > self.max_tracked_keys or now - self._last_sweep >= self.sweep_interval:
                self._sweep(now)
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
        if request.url.path.startswith(("/api", "/runs", "/health")):
            response.headers.setdefault("Cache-Control", "no-store")
        return response


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    db = Database(settings.db_path)
    db.initialize()

    try:
        corpus = load_corpus(
            settings.corpus_path,
            allowed_hosts=settings.allowed_hosts,
            min_excerpt_chars=settings.min_excerpt_chars,
        )
    except Exception as exc:
        raise RuntimeError(f"코퍼스를 불러오지 못했습니다: {exc}") from exc

    service = WorkflowService(settings, corpus, db)
    static_dir = Path(__file__).parent / "static"
    templates_dir = Path(__file__).parent / "templates"

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        try:
            reconciled = service.reconcile_stale_runs()
            claims = service.reconcile_stale_llm_claims()
            if reconciled or claims:
                logger.warning(
                    "startup reconciliation: %s interrupted runs, %s stale LLM claims",
                    reconciled,
                    claims,
                )
        except Exception:
            logger.exception("startup reconciliation failed")

        reconcile_task: asyncio.Task | None = None
        if settings.reconcile_interval_seconds > 0:

            async def reconcile_loop() -> None:
                while True:
                    await asyncio.sleep(settings.reconcile_interval_seconds)
                    try:
                        reconciled = await asyncio.to_thread(service.reconcile_stale_runs)
                        claims = await asyncio.to_thread(service.reconcile_stale_llm_claims)
                        if reconciled or claims:
                            logger.warning(
                                "periodic reconciliation: %s interrupted runs, %s stale LLM claims",
                                reconciled,
                                claims,
                            )
                    except Exception:
                        logger.exception("periodic reconciliation failed")

            reconcile_task = asyncio.create_task(reconcile_loop())
        try:
            yield
        finally:
            if reconcile_task is not None:
                reconcile_task.cancel()

    app = FastAPI(
        title=APP_NAME,
        version=APP_VERSION,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.db = db
    app.state.corpus = corpus
    app.state.service = service
    app.state.templates = Jinja2Templates(directory=str(templates_dir))

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_body_bytes)
    app.add_middleware(
        RateLimitMiddleware,
        limit_per_minute=settings.rate_limit_per_minute,
        trust_proxy_headers=settings.trust_proxy_headers,
    )

    app.include_router(routes.router)
    app.include_router(pages.router)
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code, content=exc.to_body())

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "E_VALIDATION",
                    "message": "요청 형식이 올바르지 않습니다.",
                    "details": jsonable_encoder(exc.errors()),
                }
            },
        )

    @app.exception_handler(Exception)
    async def internal_error_handler(request: Request, exc: Exception):
        logger.exception("unhandled error path=%s", request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "E_INTERNAL",
                    "message": "서버 내부 오류가 발생했습니다. 잠시 후 다시 시도해주세요.",
                }
            },
        )

    logger.info(
        "app ready version=%s corpus_docs=%s corpus_sha=%s db=%s",
        APP_VERSION,
        len(corpus.documents),
        corpus.sha256[:12],
        settings.db_path,
    )
    return app
