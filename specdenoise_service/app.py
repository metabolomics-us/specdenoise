"""SpecDenoise REST API.

Provides spectral denoising, comparison, and batch processing via HTTP.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import math
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import orjson
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StrictBool, StrictInt, StrictFloat, StrictStr
from pydantic import ValidationError

from specdenoise_core.contracts import SpectrumRequest
from specdenoise_core.engine import denoise_spectrum
from specdenoise_service.config import Config
from specdenoise_service.limits import TokenBucket
from specdenoise_service.parse import SpectrumParseError, parse_spectrum

__all__ = ["create_app"]

log = logging.getLogger("specdenoise_service.access")

PAGE_CSP = ("default-src 'self'; img-src 'self' data:; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'")

_Number = Union[StrictInt, StrictFloat]


class SpectrumApiRequest(BaseModel):
    """API request for single spectrum denoising."""
    precursor_mz: float
    polarity: str
    charge: int = 1
    formula: Optional[str] = None
    adduct: Optional[str] = None
    instrument: Optional[str] = None
    collision_energy: Optional[float] = None
    peaks: Optional[List[List[float]]] = None
    spectrum: Optional[str] = None
    options: Dict[str, Any] = {}


class BatchApiRequest(BaseModel):
    """API request for batch processing."""
    spectra: List[Dict[str, Any]]
    options: Dict[str, Any] = {}


class ApiError(Exception):
    def __init__(self, status: int, detail: str, headers: Optional[Dict[str, str]] = None):
        super().__init__(detail)
        self.status, self.detail, self.headers = status, detail, headers or {}


def _json(status: int, payload: Any, headers: Optional[Dict[str, str]] = None) -> Response:
    return Response(content=orjson.dumps(payload), status_code=status,
                    media_type="application/json", headers=headers)


def _model_error(exc: ValidationError) -> str:
    """Extract error message from Pydantic validation error."""
    first = exc.errors()[0]
    loc = ".".join(str(p) for p in first.get("loc", ()) if p != "__root__") or "body"
    return "%s: %s" % (loc, first.get("msg", "invalid"))


def _validate_spectrum_request(raw: Dict[str, Any], config: Config) -> SpectrumRequest:
    """Validate and convert API request to internal SpectrumRequest."""
    if not isinstance(raw, dict):
        raise ApiError(422, "body must be a JSON object")
    
    try:
        req = SpectrumApiRequest(**raw)
    except ValidationError as exc:
        raise ApiError(422, _model_error(exc))
    
    # Validate polarity
    if req.polarity not in ("positive", "negative", "pos", "neg"):
        raise ApiError(422, "polarity: must be 'positive' or 'negative'")
    
    # Convert polarity to standard form
    polarity = "positive" if req.polarity in ("positive", "pos") else "negative"
    
    # Validate charge
    if req.charge not in (1, -1, 2, -2, 3, -3):
        raise ApiError(422, "charge: must be ±1, ±2, or ±3")
    
    # Validate precursor m/z
    if not (math.isfinite(req.precursor_mz) and req.precursor_mz > 0):
        raise ApiError(422, "precursor_mz: must be a finite number greater than zero")
    
    # Parse peaks
    peaks = []
    if req.peaks is not None:
        if len(req.peaks) > config.max_peaks:
            raise ApiError(422, "too many peaks: at most %d allowed" % config.max_peaks)
        for i, p in enumerate(req.peaks):
            if not (isinstance(p, (list, tuple)) and len(p) == 2):
                raise ApiError(422, "peaks[%d]: must be a pair [mz, intensity]" % i)
            mz, inten = float(p[0]), float(p[1])
            if not (math.isfinite(mz) and math.isfinite(inten)):
                raise ApiError(422, "peaks[%d]: values must be finite" % i)
            if mz <= 0:
                raise ApiError(422, "peaks[%d]: m/z must be greater than zero" % i)
            if inten < 0:
                raise ApiError(422, "peaks[%d]: intensity must not be negative" % i)
            peaks.append((mz, inten))
    elif req.spectrum is not None:
        try:
            peaks = parse_spectrum(req.spectrum, config.max_peaks)
        except SpectrumParseError as exc:
            raise ApiError(422, "line %d: %s" % (exc.line, exc.reason) if exc.line else exc.reason)
    else:
        raise ApiError(422, "must provide either 'peaks' or 'spectrum'")
    
    if not peaks:
        raise ApiError(422, "no peaks found")
    
    # Build SpectrumRequest
    return SpectrumRequest(
        spectrum_id=raw.get("spectrum_id"),
        precursor_mz=req.precursor_mz,
        polarity=polarity,
        charge=req.charge,
        formula=req.formula,
        adduct=req.adduct,
        instrument=req.instrument,
        collision_energy=req.collision_energy,
        peaks=peaks,
        options=req.options,
    )


def create_app(config: Config) -> FastAPI:
    """Create FastAPI application with all endpoints."""
    limiter = TokenBucket(config.rate_per_minute, config.rate_burst)
    
    # Worker thread pool for CPU-intensive denoising
    state = {"executor": None, "pending": 0, "clients": {}}
    
    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        state["executor"] = ThreadPoolExecutor(max_workers=config.max_pending, 
                                               thread_name_prefix="specdenoise-worker")
        state["pending"] = 0
        state["clients"] = {}
        yield
        state["executor"].shutdown(wait=True, cancel_futures=True)
    
    app = FastAPI(
        title="SpecDenoise API",
        description="Neutral-loss-guided spectral denoising for metabolomics",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
    )
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
        allow_credentials=False,
        expose_headers=["Retry-After"],
    )
    
    def client_key(request: Request) -> str:
        """Extract client identifier for rate limiting."""
        if config.trusted_proxy:
            fwd = request.headers.get("x-forwarded-for", "")
            first = fwd.split(",")[0].strip()
            if first:
                return first
        return request.client.host if request.client else "unknown"
    
    async def read_body(request: Request) -> bytes:
        """Read request body with size limit enforcement."""
        declared = request.headers.get("content-length")
        if declared is not None and declared.isdigit() and int(declared) > config.max_body_bytes:
            raise ApiError(413, "request body too large (limit %d bytes)" % config.max_body_bytes)
        
        chunks = []
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > config.max_body_bytes:
                raise ApiError(413, "request body too large (limit %d bytes)" % config.max_body_bytes)
            chunks.append(chunk)
        return b"".join(chunks)
    
    def check_capacity(key: str) -> None:
        """Check if server can accept more work."""
        if state["pending"] >= config.max_pending:
            raise ApiError(503, "server busy; retry later", {"Retry-After": "1"})
        if state["clients"].get(key, 0) >= config.max_inflight_per_client:
            raise ApiError(429, "too many requests in progress for this client; retry later",
                           {"Retry-After": "1"})
    
    async def handle_denoise(request: Request, spectrum_request: SpectrumRequest, 
                           strategy: str = "auto") -> Response:
        """Handle a denoising request."""
        start = time.monotonic()
        try:
            # Rate limiting
            allowed, wait = limiter.allow(client_key(request), time.monotonic())
            if not allowed:
                raise ApiError(429, "rate limit exceeded; retry later",
                               {"Retry-After": str(max(1, int(math.ceil(wait))))})
            
            key = client_key(request)
            check_capacity(key)
            
            # Submit to worker thread
            state["pending"] += 1
            state["clients"][key] = state["clients"].get(key, 0) + 1
            
            try:
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(
                    state["executor"],
                    lambda: denoise_spectrum(spectrum_request, strategy)
                )
            finally:
                state["pending"] -= 1
                state["clients"][key] -= 1
                if not state["clients"][key]:
                    del state["clients"][key]
            
            # Convert to dict for JSON
            response_dict = {
                "request_id": result.request_id,
                "spectrum_id": result.spectrum_id,
                "algorithm_id": result.algorithm_id,
                "algorithm_version": result.algorithm_version,
                "upstream_commit": result.upstream_commit,
                "requested_strategy": result.requested_strategy,
                "effective_strategy": result.effective_strategy,
                "effective_config": result.effective_config,
                "status": result.status,
                "denoising_applied": result.denoising_applied,
                "warnings": result.warnings,
                "runtime_ms": result.runtime_ms,
                "original_peak_count": result.original_peak_count,
                "retained_peak_count": result.retained_peak_count,
                "removed_peak_count": result.removed_peak_count,
                "retained_intensity_fraction": result.retained_intensity_fraction,
                "original_spectrum": result.original_spectrum,
                "denoised_spectrum": result.denoised_spectrum,
                "decisions": [
                    {
                        "index": d.index,
                        "mz": d.mz,
                        "intensity": d.intensity,
                        "retained": d.retained,
                        "reason_code": d.reason_code,
                        "reason_text": d.reason_text,
                    }
                    for d in result.decisions
                ],
                "candidates": [
                    {
                        "formula": c.formula,
                        "score": c.score,
                        "rank": c.rank,
                        "explained_fraction": c.explained_fraction,
                        "selected": c.selected,
                    }
                    for c in (result.candidates or [])
                ] if result.candidates else None,
                "overflow": result.overflow,
                "fallback": result.fallback,
                "recalibration_offset": result.recalibration_offset,
                "fingerprint": result.fingerprint,
            }
            
            return _json(200, response_dict)
            
        except ApiError as err:
            return _json(err.status, {"detail": err.detail}, err.headers)
        except Exception as e:
            log.error("Denoising failed: %s", str(e))
            return _json(500, {"detail": "Internal server error"})
        finally:
            log.info("%s %s %.1fms", request.method, request.url.path,
                     (time.monotonic() - start) * 1000.0)
    
    # Health check endpoint
    @app.get("/healthz")
    async def healthz() -> Response:
        """Health check endpoint."""
        import subprocess
        try:
            commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent.parent, stderr=subprocess.DEVNULL, timeout=2).decode().strip()
        except Exception:
            commit = "unknown"
        return _json(200, {
            "status": "ok",
            "version": "1.0.0",
            "commit": commit,
            "pending": state["pending"],
        })
    
    # Denoise single spectrum
    @app.post("/v1/classify")
    async def classify(request: Request) -> Response:
        """Denoise a single spectrum."""
        body = await read_body(request)
        try:
            raw = orjson.loads(body)
        except orjson.JSONDecodeError:
            raise ApiError(422, "body is not valid JSON")
        
        spectrum_request = _validate_spectrum_request(raw, config)
        strategy = raw.get("options", {}).get("strategy", "auto")
        
        return await handle_denoise(request, spectrum_request, strategy)
    
    # Batch processing
    @app.post("/v1/classify/batch")
    async def classify_batch(request: Request) -> Response:
        """Denoise multiple spectra."""
        body = await read_body(request)
        try:
            raw = orjson.loads(body)
        except orjson.JSONDecodeError:
            raise ApiError(422, "body is not valid JSON")
        
        if not isinstance(raw, dict) or "spectra" not in raw:
            raise ApiError(422, "body must contain 'spectra' array")
        
        spectra_raw = raw["spectra"]
        if not isinstance(spectra_raw, list) or not spectra_raw:
            raise ApiError(422, "spectra must be a non-empty array")
        
        if len(spectra_raw) > config.max_batch:
            raise ApiError(422, "too many spectra: at most %d allowed" % config.max_batch)
        
        # Validate all spectra first
        spectrum_requests = []
        for i, spec_raw in enumerate(spectra_raw):
            try:
                spec_req = _validate_spectrum_request(spec_raw, config)
                spectrum_requests.append(spec_req)
            except ApiError as e:
                raise ApiError(422, "spectra[%d]: %s" % (i, e.detail))
        
        # Process batch
        start = time.monotonic()
        results = []
        completed = 0
        failed = 0
        unsupported = 0
        
        for spec_req in spectrum_requests:
            try:
                result = denoise_spectrum(spec_req)
                results.append({
                    "spectrum_id": result.spectrum_id,
                    "status": result.status,
                    "denoising_applied": result.denoising_applied,
                    "retained_peak_count": result.retained_peak_count,
                    "removed_peak_count": result.removed_peak_count,
                    "retained_intensity_fraction": result.retained_intensity_fraction,
                    "runtime_ms": result.runtime_ms,
                })
                
                if result.status == "success":
                    completed += 1
                elif result.status == "unsupported":
                    unsupported += 1
                else:
                    failed += 1
            except Exception as e:
                log.error("Batch item failed: %s", str(e))
                results.append({
                    "spectrum_id": spec_req.spectrum_id,
                    "status": "failed",
                    "error": "Processing failed",
                })
                failed += 1
        
        response = {
            "request_id": str(uuid.uuid4()),
            "total_spectra": len(spectra_raw),
            "completed": completed,
            "failed": failed,
            "unsupported": unsupported,
            "results": results,
            "runtime_ms": (time.monotonic() - start) * 1000,
        }
        
        return _json(200, response)
    
    # Capabilities endpoint
    @app.get("/v1/capabilities")
    async def capabilities() -> Response:
        """Return server capabilities and limits."""
        return _json(200, {
            "schema_version": "1.0",
            "algorithm_versions": {
                "specdenoise": "1.3.1",
            },
            "strategies": ["t0", "t1", "auto", "free"],
            "max_peaks": config.max_peaks,
            "max_batch_size": config.max_batch,
            "max_request_bytes": config.max_body_bytes,
            "rate_limit_per_minute": config.rate_per_minute,
            "supported_formats": ["msp", "text", "csv", "json"],
            "supported_elements": ["C", "H", "N", "O", "P", "S", "F", "Cl", "Br", "I"],
        })
    
    # Reason codes endpoint
    @app.get("/v1/reason-codes")
    async def reason_codes() -> Response:
        """Return reason code definitions."""
        from specdenoise_core.upstream import get_reason_codes
        return _json(200, {"codes": get_reason_codes()})
    
    # Info endpoint
    @app.get("/v1/info")
    async def info() -> Response:
        """Return service information."""
        from specdenoise_core.upstream import get_upstream_version, get_upstream_commit
        return _json(200, {
            "service": "SpecDenoise",
            "version": "1.0.0",
            "algorithm": "SpecDenoise",
            "algorithm_version": get_upstream_version(),
            "upstream_commit": get_upstream_commit(),
            "upstream_repo": "https://github.com/FanzhouKong/project_hoffman",
        })
    
    # MCP server endpoint (placeholder - will be implemented)
    @app.get("/mcp", include_in_schema=False)
    async def mcp_guide() -> Response:
        """Serve MCP connection guide."""
        return FileResponse(static_dir / "mcp.html", media_type="text/html")
    
    # Static file serving
    static_dir = Path(__file__).resolve().parent / "static"
    
    @app.get("/", include_in_schema=False)
    async def index() -> Response:
        """Serve main page."""
        return FileResponse(static_dir / "index.html", media_type="text/html")
    
    @app.get("/mcp", include_in_schema=False)
    async def mcp_guide() -> Response:
        """Serve MCP connection guide."""
        return FileResponse(static_dir / "mcp.html", media_type="text/html")
    
    @app.middleware("http")
    async def page_headers(request: Request, call_next) -> Response:
        """Add security headers to pages."""
        response = await call_next(request)
        path = request.url.path
        if path in ("/", "/mcp") or path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache"
            response.headers["Content-Security-Policy"] = PAGE_CSP
        return response
    
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
    
    return app