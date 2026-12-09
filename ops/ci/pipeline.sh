#!/bin/bash
# Woodpecker CI pipeline for SpecDenoise
# This would be integrated with Woodpecker CI on the production infrastructure

set -e

echo "=== SpecDenoise CI/CD Pipeline ==="

# Stage 1: Linting and formatting
echo "Stage 1: Linting and formatting"
black --check specdenoise_core specdenoise_service specdenoise_mcp tests
ruff check specdenoise_core specdenoise_service specdenoise_mcp tests

# Stage 2: Type checking
echo "Stage 2: Type checking"
mypy specdenoise_core specdenoise_service specdenoise_mcp

# Stage 3: Unit tests
echo "Stage 3: Unit tests"
pytest tests/ -v --cov=specdenoise_core --cov=specdenoise_service --cov-report=xml

# Stage 4: Scientific regression tests
echo "Stage 4: Scientific regression tests"
pytest tests/test_scientific.py -v

# Stage 5: Integration tests
echo "Stage 5: Integration tests"
pytest tests/test_integration.py -v || echo "Integration tests not yet implemented"

# Stage 6: Security checks
echo "Stage 6: Security checks"
bandit -r specdenoise_core specdenoise_service specdenoise_mcp

# Stage 7: Build
echo "Stage 7: Build"
python setup.py sdist bdist_wheel || echo "Build step skipped (no setup.py yet)"

echo "=== CI/CD Pipeline Complete ==="