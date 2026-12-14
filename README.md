# SpecDenoise Platform

Standalone spectral denoising platform for the West Coast Metabolomics Center.

## Overview

This platform provides a production-ready implementation of Kong et al.'s SpecDenoise algorithm (Project Hoffman) alongside comparison with Impossible Mass Denoise. It delivers:

- **Web interface**: Interactive spectral visualization and comparison
- **REST API**: Documented HTTP service for batch processing
- **MCP server**: Model Context Protocol integration for AI agents
- **Scientific benchmarking**: Extensible framework for algorithm evaluation

## Architecture

```
Website ──────┐
REST API ─────┼── Shared application service
MCP server ───┘          │
                         ├── SpecDenoise adapter
                         ├── Impossible Denoise adapter
                         ├── Comparison engine
                         └── Benchmark engine
```

All interfaces use the same scientific core to ensure consistent results.

## Scientific Background

### SpecDenoise Algorithm

SpecDenoise evaluates whether a fragment's neutral loss is chemically plausible relative to a known or inferred precursor ion formula:

- **T1 Mode**: Known molecular formula → bounded mass decomposition per ion
- **T0 Mode**: Precursor m/z only → formula enumeration ranked by explained fragment intensity
- **Formula-free Mode**: Plausibility check without formula constraints

### Impossible Mass Denoise

Evaluates whether a fragment mass is plausible under configured elemental and charge assumptions using precomputed mass tables.

### Key Distinction

Neither approach independently proves that a retained fragment is real or that a rejected fragment is noise. They evaluate different chemical questions.

## Installation

```bash
# Clone repository
git clone https://github.com/metabolomics-us/specdenoise.git
cd specdenoise

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # or on Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Local Development

### Start the REST API

```bash
python -m specdenoise_service --config specdenoise_service/config.example.yaml
```

Service runs at `http://127.0.0.1:8310` (configurable).

### Start the MCP Server

```bash
python -m specdenoise_mcp.server --port 8311
```

### Access the Website

Open `http://127.0.0.1:8310` in your browser.

## API Documentation

- **OpenAPI spec**: `http://localhost:8310/openapi.json`
- **Interactive docs**: `http://localhost:8310/docs`
- **MCP connection guide**: `http://localhost:8310/mcp`

## Testing

```bash
# Run all tests
pytest tests/

# Run with coverage
pytest --cov=specdenoise_core --cov=specdenoise_service tests/

# Scientific regression tests
pytest tests/test_scientific.py -v
```

## Deployment

See `ops/deploy/` for:
- Systemd service units
- Nginx configuration
- Woodpecker CI pipeline
- Monitoring integration

## Project Structure

```
specdenoise/
├── specdenoise_core/       # Scientific algorithms
│   ├── contracts.py        # Shared type definitions
│   ├── upstream.py         # Project Hoffman adapter
│   ├── comparison.py       # Algorithm comparison
│   └── adapters/           # Engine adapters
├── specdenoise_service/    # REST API and web
│   ├── app.py              # FastAPI application
│   ├── static/             # Frontend assets
│   └── config.py           # Configuration
├── specdenoise_mcp/        # MCP server
│   ├── server.py           # MCP implementation
│   └── contract.py         # Tool definitions
├── benchmarks/             # Evaluation framework
├── tests/                  # Test suite
├── docs/                   # Documentation
└── ops/                    # Deployment
```

## Upstream Attribution

This platform implements the SpecDenoise algorithm from:

**Kong F, et al. (2025). Neutral-loss-guided denoising of MS/MS spectra. Nature Methods.**

Upstream implementation: https://github.com/FanzhouKong/project_hoffman

Pinned to commit: `32533ab7deff1a50345bad65871321b5535b243f` (see `specdenoise_core/upstream.py`)

License: MIT (upstream), Apache 2.0 (this platform)

## Limitations

- SpecDenoise requires accurate precursor mass and appropriate charge state
- T0 formula inference is not confirmed molecular identification
- Neither algorithm proves fragment authenticity independently
- Computational cost scales with precursor mass and candidate enumeration

See `docs/limitations.md` for complete details.

## License

Apache License 2.0 - see LICENSE file for details.

## Support

West Coast Metabolomics Center
- Website: https://metabolomics.us
- Issues: https://github.com/metabolomics-us/specdenoise/issues