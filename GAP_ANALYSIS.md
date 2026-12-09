# Gap Analysis and Implementation Plan

**Date**: 2026-05-19  
**Status**: Phase 1 Implementation In Progress

## Reference Repository Analysis

### Impossible Mass Denoise (impossible-mass-denoise)

**Reusable Components**:
- ✅ FastAPI service architecture (`denoise_service/app.py`)
- ✅ Configuration system (`denoise_service/config.py`)
- ✅ Rate limiting (`denoise_service/limits.py`)
- ✅ Spectrum parsing (`denoise_service/parse.py`)
- ✅ Static file serving patterns
- ✅ MCP server structure (`denoise_mcp/`)
- ✅ Woodpecker CI configuration
- ✅ Frontend design and styling

**Adaptations Needed**:
- Adjust resource limits for SpecDenoise's higher computational cost
- Replace Impossible Denoise algorithm calls with SpecDenoise adapter
- Add formula candidate visualization
- Implement T0/T1/formula-free strategy selection

### Project Hoffman (Upstream Scientific Implementation)

**Status**: Available at https://github.com/FanzhouKong/project_hoffman

**Key Modules**:
- `specdenoise/denoise.py` - Main denoising algorithm
- `specdenoise/formula.py` - Formula parsing and manipulation
- `specdenoise/losses.py` - Neutral loss calculation
- `specdenoise/search.py` - Formula search and ranking

**Integration Strategy**:
- Pin to immutable commit (currently targeting `main`, will update to specific hash)
- Import as dependency, never modify upstream code
- Wrap with validation and provenance tracking

## Current Implementation Status

### ✅ Completed

1. **Repository Structure**
   - Created directory layout matching specification
   - Initialized git repository with proper structure

2. **Core Contracts** (`specdenoise_core/contracts.py`)
   - SpectrumRequest, SpectrumResponse data classes
   - BatchRequest, BatchResponse for batch processing
   - ComparisonRequest, ComparisonResponse for algorithm comparison
   - PeakDecision, FormulaCandidate for detailed results
   - Capabilities and ReasonCodes definitions

3. **Upstream Adapter** (`specdenoise_core/upstream.py`)
   - Pinned upstream repository reference
   - Parameter mapping (UpstreamParams)
   - Result wrapping (UpstreamResult)
   - Formula utilities (parse, format, mass, ion_mz)
   - Reason code mapping

4. **Scientific Engine** (`specdenoise_core/engine.py`)
   - Main denoising entry point
   - Input validation
   - Result formatting
   - Provenance fingerprinting
   - Error handling

5. **Service Infrastructure**
   - Configuration system (YAML-based, validated)
   - Rate limiting (token bucket)
   - Spectrum parsing (MSP, text, CSV formats)

6. **Testing**
   - Scientific regression tests (test_scientific.py)
   - Formula parsing tests
   - Adduct parsing tests
   - Denoising tests
   - Provenance tracking tests

### 🚧 In Progress

1. **REST API** (`specdenoise_service/app.py`)
   - Need: FastAPI application with all endpoints
   - Endpoints: /healthz, /v1/info, /v1/capabilities, /v1/reason-codes
   - Endpoints: /v1/classify, /v1/classify/batch, /v1/convert
   - Endpoints: /v1/compare, /v1/compare/batch
   - Endpoints: /v1/candidates, /v1/explain
   - Need: Request validation, error handling, streaming

2. **Website Frontend** (`specdenoise_service/static/`)
   - Need: HTML/CSS/JS matching Impossible Mass Denoise design
   - Need: Spectrum visualization with synchronized plots
   - Need: Formula candidate explorer
   - Need: Comparison view with disagreement table
   - Need: Export functionality (SVG, PNG, MSP, MGF, JSON, CSV)

3. **MCP Server** (`specdenoise_mcp/server.py`)
   - Need: MCP tool implementations
   - Tools: clean_spectrum, clean_batch, explain_ion, candidate_formulas
   - Tools: compare_spectrum, compare_batch, service_info
   - Need: Resources for reason codes, limitations, examples

4. **Comparison Engine** (`specdenoise_core/comparison.py`)
   - Need: Run multiple algorithms on identical spectrum
   - Need: Agreement/disagreement analysis
   - Need: Per-fragment comparison table

### 📋 Planned

1. **Benchmark Framework** (`benchmarks/`)
   - Dataset registry (MassBank, MoNA, lab standards)
   - Metrics: retention, intensity, precision, recall, runtime
   - Comparative reports
   - Benchmark website

2. **Deployment Infrastructure** (`ops/`)
   - Systemd service units
   - Nginx configuration
   - TLS management
   - Woodpecker CI pipeline
   - Monitoring integration (Grafana)

3. **Documentation** (`docs/`)
   - Installation guide
   - API documentation
   - MCP connection guide
   - Scientific background
   - Limitations and assumptions
   - Troubleshooting

## Resource Limit Adjustments

SpecDenoise is more computationally expensive than Impossible Mass Denoise:

| Parameter | IMMD | SpecDenoise | Rationale |
|-----------|------|-------------|-----------|
| max_peaks | 5000 | 2000 | Formula enumeration scales with peak count |
| max_batch | 200 | 50 | CPU-intensive algorithm |
| max_body_bytes | 1MB | 512KB | Larger spectra = more candidates |
| max_pending | 8 | 4 | Fewer workers for heavy computation |
| max_inflight_per_client | 4 | 2 | Prevent overload |
| rate_per_minute | 900 | 300 | Lower throughput expected |
| rate_burst | 60 | 20 | Tighter burst limit |
| max_cache_entries | 200K | 50K | Fewer cached results |

**New SpecDenoise-specific limits**:
- `max_formula_candidates: 200000` - Cap on T0 enumeration
- `max_enumeration_work: 500000` - Total enumeration budget

## Deployment Considerations

### Port Assignments
- REST API: **8310** (IMMD uses 8300)
- MCP Server: **8311** (IMMD uses 8301)

### Service Nodes
- Verify current Whiteale node capacity
- SpecDenoise requires more CPU per request
- May need dedicated node or resource limits

### Monitoring
- Add SpecDenoise metrics to existing Grafana
- Track: request rate, error rate, latency, queue depth
- Alert on: timeout rate, resource exhaustion, fallback usage

## Scientific Validation Plan

1. **Regression Tests**
   - Exact match with upstream results on test spectra
   - Positive and negative polarity
   - T0, T1, and formula-free modes
   - Electronic filtering on/off

2. **Comparison with IMMD**
   - Run both algorithms on identical spectra
   - Document agreement/disagreement patterns
   - Validate that differences are scientifically justified

3. **Benchmark Datasets**
   - MassBank reference spectra
   - Lab-provided standards
   - Synthetic noise injection
   - Known diagnostic fragments

## Risks and Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Upstream dependency unavailable | High | Vendor fallback, document installation |
| Computational cost too high | Medium | Conservative limits, monitoring, scaling |
| Formula enumeration overflow | Medium | Cap candidates, fallback to formula-free |
| Incorrect formula inference | Medium | Clear labeling, provenance tracking |
| Integration complexity | Medium | Incremental deployment, extensive testing |

## Next Steps

1. **Complete REST API** - Implement all endpoints with proper validation
2. **Build Website** - Create frontend matching IMMD design
3. **Implement MCP Server** - Add tool implementations
4. **Create Comparison Engine** - Enable side-by-side analysis
5. **Add Benchmarking** - Build evaluation framework
6. **Deploy Infrastructure** - Set up systemd, nginx, CI/CD
7. **Write Documentation** - Complete user and developer docs
8. **Validate Scientifically** - Run comprehensive tests
9. **Performance Testing** - Measure on production hardware
10. **Security Review** - Audit input validation, resource limits

## Success Criteria

Phase 1 is complete when:
- ✅ All REST API endpoints functional
- ✅ Website displays actual backend results
- ✅ T0, T1, and formula-free strategies work
- ✅ Comparison with IMMD operational
- ✅ MCP server responds to tool calls
- ✅ Scientific regression tests pass
- ✅ Performance limits verified
- ✅ Deployment automated
- ✅ Documentation complete
- ✅ Security review passed