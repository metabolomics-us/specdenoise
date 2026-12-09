"""SpecDenoise scientific engine adapter.

This module provides the main denoising interface that all services use.
It wraps the upstream Project Hoffman implementation and adds:
- Input validation
- Result formatting
- Provenance tracking
- Error handling
"""
from __future__ import annotations

import hashlib
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from specdenoise_core.contracts import (
    AlgorithmResult,
    ComparisonResponse,
    FormulaCandidate,
    PeakDecision,
    SpectrumRequest,
    SpectrumResponse,
)
from specdenoise_core.upstream import (
    UpstreamParams,
    call_upstream,
    get_reason_codes,
    get_upstream_commit,
    get_upstream_version,
)


def compute_fingerprint(spectrum: SpectrumRequest) -> str:
    """Compute reproducible fingerprint of spectrum and parameters."""
    # Use sorted peaks for determinism
    peaks_sorted = sorted(spectrum.peaks)
    content = f"{spectrum.precursor_mz}:{spectrum.charge}:{spectrum.formula}:{peaks_sorted}"
    return hashlib.sha256(content.encode()).hexdigest()[:16]


def denoise_spectrum(
    request: SpectrumRequest,
    strategy: str = "auto"
) -> SpectrumResponse:
    """Denoise a single spectrum using SpecDenoise.
    
    This is the primary entry point for all denoising requests.
    """
    start_time = time.time()
    request_id = str(uuid.uuid4())
    fingerprint = compute_fingerprint(request)
    
    # Convert request to arrays
    if not request.peaks:
        return SpectrumResponse(
            request_id=request_id,
            spectrum_id=request.spectrum_id,
            algorithm_id="specdenoise",
            algorithm_version=get_upstream_version(),
            upstream_commit=get_upstream_commit(),
            requested_strategy=strategy,
            effective_strategy=strategy,
            effective_config={},
            status="unsupported",
            denoising_applied=False,
            warnings=["No peaks provided"],
            runtime_ms=(time.time() - start_time) * 1000,
            original_peak_count=0,
            retained_peak_count=0,
            removed_peak_count=0,
            retained_intensity_fraction=0.0,
            original_spectrum=[],
            denoised_spectrum=[],
            decisions=[],
            fingerprint=fingerprint,
        )
    
    mz = np.array([p[0] for p in request.peaks], dtype=np.float64)
    inten = np.array([p[1] for p in request.peaks], dtype=np.float64)
    
    # Build parameters
    params = UpstreamParams(
        tier=strategy,
        electronic=request.options.get("electronic", True),
        isotopes=request.options.get("isotopes", True),
        top_k=request.options.get("top_k", 5),
        tol_ppm=request.options.get("tol_ppm", 10.0),
        tol_abs=request.options.get("tol_abs", 0.003),
    )
    
    # Call upstream
    try:
        result = call_upstream(
            mz=mz,
            inten=inten,
            precursor_mz=request.precursor_mz,
            formula=request.formula,
            adduct=request.adduct,
            charge=request.charge,
            params=params,
        )
    except Exception as e:
        return SpectrumResponse(
            request_id=request_id,
            spectrum_id=request.spectrum_id,
            algorithm_id="specdenoise",
            algorithm_version=get_upstream_version(),
            upstream_commit=get_upstream_commit(),
            requested_strategy=strategy,
            effective_strategy=strategy,
            effective_config={},
            status="failed",
            denoising_applied=False,
            warnings=[f"Denoising failed: {str(e)}"],
            runtime_ms=(time.time() - start_time) * 1000,
            original_peak_count=len(request.peaks),
            retained_peak_count=0,
            removed_peak_count=0,
            retained_intensity_fraction=0.0,
            original_spectrum=request.peaks,
            denoised_spectrum=[],
            decisions=[],
            fingerprint=fingerprint,
        )
    
    # Build decisions
    reason_codes = get_reason_codes()
    decisions = []
    retained_peaks = []
    removed_peaks = []
    
    for i, (m, intensity) in enumerate(zip(mz, inten)):
        retained = bool(result.keep[i])
        reason_code = int(result.reason[i])
        decisions.append(PeakDecision(
            index=i,
            mz=float(m),
            intensity=float(intensity),
            retained=retained,
            reason_code=reason_code,
            reason_text=reason_codes.get(reason_code, "Unknown"),
        ))
        
        if retained:
            retained_peaks.append((float(m), float(intensity)))
        else:
            removed_peaks.append((float(m), float(intensity)))
    
    # Build formula candidates if T0
    candidates = None
    if result.tier == 0 and result.candidates is not None:
        candidates = []
        for rank in range(min(10, len(result.candidates))):
            formula_str = _format_candidate_formula(result.candidates[rank])
            candidates.append(FormulaCandidate(
                formula=formula_str,
                score=float(result.scores[rank]) if result.scores is not None else 0.0,
                rank=rank + 1,
                explained_fraction=float(result.scores[rank]) if result.scores is not None else 0.0,
                selected=(rank == 0),
            ))
    
    # Compute statistics
    total_intensity = float(inten.sum())
    retained_intensity = float(inten[result.keep].sum())
    retained_fraction = retained_intensity / total_intensity if total_intensity > 0 else 0.0
    
    effective_strategy = f"t{result.tier}" if result.applied else strategy
    
    return SpectrumResponse(
        request_id=request_id,
        spectrum_id=request.spectrum_id,
        algorithm_id="specdenoise",
        algorithm_version=get_upstream_version(),
        upstream_commit=get_upstream_commit(),
        requested_strategy=strategy,
        effective_strategy=effective_strategy,
        effective_config={
            "electronic": params.electronic,
            "isotopes": params.isotopes,
            "top_k": params.top_k,
        },
        status="success" if result.applied else "unsupported",
        denoising_applied=result.applied,
        warnings=[],
        runtime_ms=(time.time() - start_time) * 1000,
        original_peak_count=len(request.peaks),
        retained_peak_count=int(result.keep.sum()),
        removed_peak_count=int((~result.keep).sum()),
        retained_intensity_fraction=retained_fraction,
        original_spectrum=request.peaks,
        denoised_spectrum=retained_peaks,
        decisions=decisions,
        candidates=candidates,
        overflow=result.overflow,
        fallback=not result.applied,
        recalibration_offset=result.offset,
        fingerprint=fingerprint,
    )


def _format_candidate_formula(counts: np.ndarray) -> str:
    """Format formula count vector as Hill-order text."""
    from specdenoise_core.upstream import format_formula
    return format_formula(counts)