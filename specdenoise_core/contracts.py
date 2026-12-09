"""Shared contracts for all SpecDenoise interfaces.

These types ensure consistency between REST API, MCP server, and website.
Every interface must use these exact structures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Tuple, Union


# Strategy modes matching upstream
StrategyType = Literal["t0", "t1", "auto", "free"]

# Processing status
ProcessingStatus = Literal["success", "partial", "failed", "unsupported"]

# Charge state
ChargeState = Literal[1, -1, 2, -2, 3, -3]

# Polarity
Polarity = Literal["positive", "negative"]


@dataclass
class SpectrumRequest:
    """Versioned input contract for spectral denoising."""
    schema_version: str = "1.0"
    spectrum_id: Optional[str] = None
    precursor_mz: float = 0.0
    polarity: Polarity = "positive"
    charge: ChargeState = 1
    formula: Optional[str] = None
    adduct: Optional[str] = None
    instrument: Optional[str] = None
    collision_energy: Optional[float] = None
    peaks: List[Tuple[float, float]] = field(default_factory=list)
    options: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PeakDecision:
    """Per-peak processing decision."""
    index: int
    mz: float
    intensity: float
    retained: bool
    reason_code: int
    reason_text: str


@dataclass
class FormulaCandidate:
    """T0 formula candidate with scoring information."""
    formula: str
    score: float
    rank: int
    explained_fraction: float
    selected: bool


@dataclass
class SpectrumResponse:
    """Complete response from denoising operation."""
    request_id: str
    spectrum_id: Optional[str]
    algorithm_id: str
    algorithm_version: str
    upstream_commit: str
    requested_strategy: StrategyType
    effective_strategy: StrategyType
    effective_config: Dict[str, Any]
    status: ProcessingStatus
    denoising_applied: bool
    warnings: List[str]
    runtime_ms: float
    original_peak_count: int
    retained_peak_count: int
    removed_peak_count: int
    retained_intensity_fraction: float
    original_spectrum: List[Tuple[float, float]]
    denoised_spectrum: List[Tuple[float, float]]
    decisions: List[PeakDecision]
    candidates: Optional[List[FormulaCandidate]] = None
    overflow: bool = False
    fallback: bool = False
    recalibration_offset: float = 0.0
    fingerprint: str = ""


@dataclass
class BatchRequest:
    """Multiple spectra for batch processing."""
    schema_version: str = "1.0"
    spectra: List[SpectrumRequest] = field(default_factory=list)
    options: Dict[str, Any] = field(default_factory=dict)


@dataclass
class BatchResponse:
    """Aggregate batch processing results."""
    request_id: str
    total_spectra: int
    completed: int
    failed: int
    unsupported: int
    results: List[SpectrumResponse]
    aggregate_stats: Dict[str, Any]
    fingerprint: str


@dataclass
class ComparisonRequest:
    """Compare multiple algorithms on identical spectrum."""
    spectrum: SpectrumRequest
    schema_version: str = "1.0"
    algorithms: List[str] = field(default_factory=lambda: ["impossible", "specdenoise_t0"])
    options: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AlgorithmResult:
    """Result from one algorithm in comparison."""
    algorithm_id: str
    algorithm_version: str
    status: ProcessingStatus
    retained_peaks: List[Tuple[float, float]]
    removed_peaks: List[Tuple[float, float]]
    retained_intensity_fraction: float
    runtime_ms: float
    decisions: List[PeakDecision]


@dataclass
class ComparisonResponse:
    """Side-by-side algorithm comparison."""
    request_id: str
    spectrum_id: Optional[str]
    original_spectrum: List[Tuple[float, float]]
    results: List[AlgorithmResult]
    agreement_count: int
    disagreement_count: int
    fingerprint: str


@dataclass
class Capabilities:
    """Server capabilities and limits."""
    schema_version: str
    algorithm_versions: Dict[str, str]
    strategies: List[StrategyType]
    max_peaks: int
    max_batch_size: int
    max_request_bytes: int
    rate_limit_per_minute: int
    supported_formats: List[str]
    supported_elements: List[str]


@dataclass
class ReasonCodes:
    """Reason code definitions."""
    codes: Dict[int, str] = field(default_factory=lambda: {
        0: "Permitted neutral loss",
        1: "Precursor ion",
        2: "Isotopologue rescue",
        3: "Forbidden or unexplained neutral loss",
        4: "Above precursor",
        5: "Electronic noise",
        6: "Untouched or unsupported"
    })