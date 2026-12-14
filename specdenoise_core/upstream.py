"""Adapter around the upstream Project Hoffman specdenoise implementation.

This module pins the scientific implementation to an immutable commit and provides
a stable interface for the rest of the platform. We never modify the upstream code
directly; any necessary changes are documented and proposed upstream.

Upstream: https://github.com/FanzhouKong/project_hoffman
Pinned commit: See UPSTREAM_COMMIT below
License: MIT (upstream)
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from importlib.metadata import distribution
from typing import Dict, Optional, Tuple

import numpy as np
import specdenoise
from specdenoise import formula as upstream_formula

UPSTREAM_REPO = "https://github.com/FanzhouKong/project_hoffman"
UPSTREAM_COMMIT = "32533ab7deff1a50345bad65871321b5535b243f"

# A matching version alone cannot distinguish different revisions of Hoffman.
origin = json.loads(distribution("peak3d").read_text("direct_url.json") or "{}")
if (origin.get("url") != UPSTREAM_REPO + ".git"
        or origin.get("vcs_info", {}).get("commit_id") != UPSTREAM_COMMIT):
    raise ImportError("Install the pinned Project Hoffman dependency from requirements.txt")


@dataclass
class UpstreamParams:
    """Parameters for upstream denoising call."""
    tol_ppm: float = 10.0
    tol_abs: float = 0.003
    tol_precursor: float = 0.003
    top_k: int = 5
    margin: Optional[float] = None
    prune_margin: float = 0.1
    tier: str = "auto"
    elements: Tuple[str, ...] = ("C", "H", "N", "O", "P", "S", "F", "Cl", "Br", "I")
    element_caps: Optional[Dict[str, int]] = None
    even_electron: bool = True
    electronic: bool = True
    electronic_n: int = 4
    isotopes: bool = True
    recalibrate: bool = True
    precursor_peak: bool = False
    exchange: bool = True
    max_candidates: int = 200000
    max_losses: int = 50000
    max_scored: int = 20000


@dataclass
class UpstreamResult:
    """Result from upstream denoising."""
    keep: np.ndarray
    reason: np.ndarray
    applied: bool
    tier: int
    candidates: Optional[np.ndarray] = None
    scores: Optional[np.ndarray] = None
    rank: Optional[np.ndarray] = None
    best: Optional[np.ndarray] = None
    weak: Optional[np.ndarray] = None
    flag: Optional[np.ndarray] = None
    live: Optional[np.ndarray] = None
    err: Optional[np.ndarray] = None
    overflow: bool = False
    offset: float = 0.0


def call_upstream(
    mz: np.ndarray,
    inten: np.ndarray,
    precursor_mz: float,
    formula: Optional[str] = None,
    adduct: Optional[str] = None,
    charge: Optional[int] = None,
    params: Optional[UpstreamParams] = None
) -> UpstreamResult:
    """Call upstream specdenoise.denoise with validated inputs.
    
    This is the single point of contact with the upstream implementation.
    All interfaces must use this function to ensure scientific consistency.
    """
    if params is None:
        params = UpstreamParams()
    
    # Convert to upstream Params dataclass
    up_params = specdenoise.Params(
        tol_ppm=params.tol_ppm,
        tol_abs=params.tol_abs,
        tol_precursor=params.tol_precursor,
        top_k=params.top_k,
        margin=params.margin,
        prune_margin=params.prune_margin,
        tier="auto" if params.tier == "t1" else params.tier,
        elements=params.elements,
        element_caps=params.element_caps,
        even_electron=params.even_electron,
        electronic=params.electronic,
        electronic_n=params.electronic_n,
        isotopes=params.isotopes,
        recalibrate=params.recalibrate,
        precursor_peak=params.precursor_peak,
        exchange=params.exchange,
        max_candidates=params.max_candidates,
        max_losses=params.max_losses,
        max_scored=params.max_scored
    )
    
    # Call upstream
    result = specdenoise.denoise(
        mz, inten, precursor_mz,
        formula=formula,
        adduct=adduct,
        charge=charge,
        params=up_params
    )
    
    # Wrap result
    return UpstreamResult(
        keep=result.keep,
        reason=result.reason,
        applied=result.applied,
        tier=result.tier,
        candidates=getattr(result, 'candidates', None),
        scores=getattr(result, 'scores', None),
        rank=getattr(result, 'rank', None),
        best=getattr(result, 'best', None),
        weak=getattr(result, 'weak', None),
        flag=getattr(result, 'flag', None),
        live=getattr(result, 'live', None),
        err=getattr(result, 'err', None),
        overflow=getattr(result, 'overflow', False),
        offset=getattr(result, 'offset', 0.0)
    )


def validate_formula(formula_text: str) -> Optional[np.ndarray]:
    """Validate and parse molecular formula using upstream parser."""
    return upstream_formula.parse(formula_text)


def format_formula(counts: np.ndarray) -> str:
    """Format formula counts as Hill-order text."""
    return upstream_formula.format(counts)


def formula_mass(counts: np.ndarray) -> float:
    """Calculate monoisotopic mass of formula."""
    return upstream_formula.mass(counts)


def ion_mz(counts: np.ndarray, charge: int) -> float:
    """Calculate m/z of ion with given formula and charge."""
    return upstream_formula.ion_mz(counts, charge)


def parse_adduct(adduct_text: str) -> Optional[Tuple[np.ndarray, int, int]]:
    """Parse adduct string to (delta_counts, n_mol, charge)."""
    return upstream_formula.parse_adduct(adduct_text)


def get_reason_codes() -> Dict[int, str]:
    """Return mapping of reason codes to descriptions.
    
    Codes from upstream:
    0: kept by the loss rule
    1: precursor ion
    2: kept as an isotopologue of a kept ion
    3: removed: no permitted loss
    4: removed: above the precursor
    5: removed: electronic noise (identical intensities)
    6: unsupported charge
    """
    return {
        0: "Permitted neutral loss",
        1: "Precursor ion",
        2: "Isotopologue rescue",
        3: "Forbidden or unexplained neutral loss",
        4: "Above precursor",
        5: "Electronic noise",
        6: "Untouched or unsupported"
    }


def get_upstream_version() -> str:
    """Return version of upstream specdenoise package."""
    return specdenoise.__version__


def get_upstream_commit() -> str:
    """Return the pinned upstream commit hash."""
    return UPSTREAM_COMMIT