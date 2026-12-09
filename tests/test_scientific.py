"""Scientific regression tests for SpecDenoise core.

These tests verify that the SpecDenoise implementation produces correct results
matching the upstream Project Hoffman algorithm.
"""
import pytest
import numpy as np

from specdenoise_core.engine import denoise_spectrum, compute_fingerprint
from specdenoise_core.contracts import SpectrumRequest
from specdenoise_core.upstream import (
    validate_formula,
    format_formula,
    formula_mass,
    ion_mz,
    parse_adduct,
    get_reason_codes,
)


class TestFormulaParsing:
    """Test molecular formula parsing and validation."""
    
    def test_parse_simple_formula(self):
        """Test parsing a simple molecular formula."""
        result = validate_formula("C6H12O6")
        assert result is not None
        assert result[11] == 6  # Carbon
        assert result[12] == 12  # Hydrogen
        assert result[9] == 6  # Oxygen
    
    def test_parse_formula_with_elements(self):
        """Test formula with multiple elements."""
        result = validate_formula("C4H9N3O2")
        assert result is not None
        assert result[11] == 4  # C
        assert result[12] == 9  # H
        assert result[10] == 3  # N
        assert result[9] == 2  # O
    
    def test_format_formula(self):
        """Test formatting formula back to text."""
        counts = np.array([0, 0, 0, 0, 0, 0, 0, 0, 0, 6, 0, 6, 12], dtype=np.int64)
        result = format_formula(counts)
        assert result == "C6H12O6"
    
    def test_formula_mass(self):
        """Test mass calculation."""
        counts = validate_formula("C6H12O6")
        mass = formula_mass(counts)
        # Glucose monoisotopic mass ~180.063
        assert 179.0 < mass < 181.0


class TestAdductParsing:
    """Test adduct string parsing."""
    
    def test_parse_protonated_adduct(self):
        """Test [M+H]+ adduct."""
        result = parse_adduct("[M+H]+")
        assert result is not None
        delta, n_mol, charge = result
        assert charge == 1
    
    def test_parse_deprotonated_adduct(self):
        """Test [M-H]- adduct."""
        result = parse_adduct("[M-H]-")
        assert result is not None
        delta, n_mol, charge = result
        assert charge == -1


class TestDenoising:
    """Test core denoising functionality."""
    
    def test_simple_spectrum_t1(self):
        """Test T1 denoising with known formula."""
        request = SpectrumRequest(
            precursor_mz=181.0707,
            polarity="positive",
            charge=1,
            formula="C6H12O6",
            adduct="[M+H]+",
            peaks=[
                (85.0284, 100.0),
                (101.0441, 42.0),
                (119.0340, 78.0),
            ],
            options={"strategy": "t1", "electronic": True}
        )
        
        result = denoise_spectrum(request, strategy="t1")
        
        assert result.status == "success"
        assert result.denoising_applied is True
        assert result.effective_strategy == "t1"
        assert len(result.decisions) == 3
        assert result.original_peak_count == 3
    
    def test_t0_formula_inference(self):
        """Test T0 mode with formula inference."""
        request = SpectrumRequest(
            precursor_mz=181.0707,
            polarity="positive",
            charge=1,
            peaks=[
                (85.0284, 100.0),
                (101.0441, 42.0),
                (119.0340, 78.0),
            ],
            options={"strategy": "t0", "top_k": 5}
        )
        
        result = denoise_spectrum(request, strategy="t0")
        
        assert result.status == "success"
        assert result.candidates is not None
        assert len(result.candidates) > 0
    
    def test_empty_spectrum(self):
        """Test handling of empty spectrum."""
        request = SpectrumRequest(
            precursor_mz=181.0707,
            polarity="positive",
            charge=1,
            peaks=[],
        )
        
        result = denoise_spectrum(request)
        
        assert result.status == "unsupported"
        assert result.denoising_applied is False
    
    def test_retained_intensity_fraction(self):
        """Test intensity fraction calculation."""
        request = SpectrumRequest(
            precursor_mz=181.0707,
            polarity="positive",
            charge=1,
            formula="C6H12O6",
            adduct="[M+H]+",
            peaks=[
                (181.0707, 100.0),  # Precursor
                (85.0284, 50.0),
            ],
        )
        
        result = denoise_spectrum(request)
        
        assert 0.0 <= result.retained_intensity_fraction <= 1.0


class TestProvenance:
    """Test fingerprinting and provenance tracking."""
    
    def test_compute_fingerprint(self):
        """Test fingerprint computation."""
        request = SpectrumRequest(
            precursor_mz=181.0707,
            polarity="positive",
            charge=1,
            peaks=[(100.0, 50.0)],
        )
        
        fp1 = compute_fingerprint(request)
        fp2 = compute_fingerprint(request)
        
        assert fp1 == fp2
        assert len(fp1) == 16
    
    def test_different_spectra_different_fingerprints(self):
        """Test that different spectra produce different fingerprints."""
        req1 = SpectrumRequest(precursor_mz=181.0, peaks=[(100.0, 50.0)])
        req2 = SpectrumRequest(precursor_mz=182.0, peaks=[(100.0, 50.0)])
        
        fp1 = compute_fingerprint(req1)
        fp2 = compute_fingerprint(req2)
        
        assert fp1 != fp2


class TestReasonCodes:
    """Test reason code mapping."""
    
    def test_reason_codes_complete(self):
        """Test that all reason codes are defined."""
        codes = get_reason_codes()
        
        expected_codes = [0, 1, 2, 3, 4, 5, 6]
        for code in expected_codes:
            assert code in codes
            assert isinstance(codes[code], str)
            assert len(codes[code]) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])