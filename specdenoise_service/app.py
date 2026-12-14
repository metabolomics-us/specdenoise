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
from typing import Any, Dict, List, Optional

import orjson
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, StrictInt
from pydantic import ValidationError

from specdenoise_core.contracts import SpectrumRequest, StrategyType
from specdenoise_core.upstream import get_upstream_version, parse_adduct, validate_formula
from specdenoise_core.engine import denoise_spectrum
from specdenoise_service.config import Config
from specdenoise_service.limits import TokenBucket
from specdenoise_service.parse import SpectrumParseError, parse_spectrum

__all__ = ["create_app"]

log = logging.getLogger("specdenoise_service.access")

PAGE_CSP = ("default-src 'self'; img-src 'self' data:; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'")

class SpectrumOptions(BaseModel):
    strategy: StrategyType = "auto"
    electronic: StrictBool = True
    isotopes: StrictBool = True
    top_k: StrictInt = Field(default=5, ge=1, le=100)
    tol_ppm: float = Field(default=10.0, ge=0, allow_inf_nan=False)
    tol_abs: float = Field(default=0.003, ge=0, allow_inf_nan=False)


class SpectrumApiRequest(BaseModel):
    """API request for single spectrum denoising."""

    spectrum_id: Optional[str] = None
    precursor_mz: float
    polarity: str
    charge: Optional[StrictInt] = None
    formula: Optional[str] = Field(default=None, max_length=128)
    adduct: Optional[str] = Field(default=None, max_length=128)
    instrument: Optional[str] = None
    collision_energy: Optional[float] = None
    peaks: Optional[List[List[float]]] = None
    spectrum: Optional[str] = None
    options: SpectrumOptions = Field(default_factory=SpectrumOptions)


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
    
    sign = 1 if polarity == "positive" else -1
    try:
        adduct = parse_adduct(req.adduct) if req.adduct is not None else None
        formula = validate_formula(req.formula) if req.formula is not None else None
    except (OverflowError, ValueError) as err:
        raise ApiError(422, "formula or adduct contains an invalid count") from err
    if req.adduct is not None and adduct is None:
        raise ApiError(422, "adduct: unsupported adduct")
    charge = req.charge if req.charge is not None else (adduct[2] if adduct else sign)
    if charge not in (sign, 2 * sign, 3 * sign) or (adduct and charge != adduct[2]):
        raise ApiError(422, "charge: must agree with polarity and adduct")
    if req.formula is not None and (formula is None or not formula.any()):
        raise ApiError(422, "formula: invalid molecular formula")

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
    if not math.isfinite(sum(intensity for _, intensity in peaks)):
        raise ApiError(422, "total intensity must be finite")
    
    # Build SpectrumRequest
    return SpectrumRequest(
        spectrum_id=req.spectrum_id,
        precursor_mz=req.precursor_mz,
        polarity=polarity,
        charge=charge,
        formula=req.formula,
        adduct=req.adduct,
        instrument=req.instrument,
        collision_energy=req.collision_energy,
        peaks=peaks,
        options=req.options.model_dump(),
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
    
    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, err: ApiError) -> Response:
        return _json(err.status, {"detail": err.detail}, err.headers)

    @contextlib.asynccontextmanager
    async def reserve_worker(request: Request):
        key = client_key(request)
        allowed, wait = limiter.allow(key, time.monotonic())
        if not allowed:
            raise ApiError(429, "rate limit exceeded; retry later",
                           {"Retry-After": str(max(1, math.ceil(wait)))})
        check_capacity(key)
        state["pending"] += 1
        state["clients"][key] = state["clients"].get(key, 0) + 1
        try:
            yield
        finally:
            state["pending"] -= 1
            state["clients"][key] -= 1
            if not state["clients"][key]:
                del state["clients"][key]

    async def run_denoise(spectrum_request: SpectrumRequest):
        loop = asyncio.get_running_loop()
        work = loop.run_in_executor(state["executor"], denoise_spectrum, spectrum_request)
        try:
            return await asyncio.shield(work)
        except asyncio.CancelledError:
            await work
            raise

    async def handle_denoise(request: Request, spectrum_request: SpectrumRequest) -> Response:
        start = time.monotonic()
        try:
            async with reserve_worker(request):
                result = await run_denoise(spectrum_request)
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
            
            return _json(500 if result.status == "failed" else 200, response_dict)
            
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
        return await handle_denoise(request, spectrum_request)
    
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
        
        async with reserve_worker(request):
            for spec_req in spectrum_requests:
                try:
                    result = await run_denoise(spec_req)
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
                "specdenoise": get_upstream_version(),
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
        return _json(200, {"codes": {str(code): text for code, text in get_reason_codes().items()}})
    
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