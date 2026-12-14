#!/usr/bin/env bash
# SpecDenoise Platform Setup Script
# Installs dependencies and sets up the development environment

set -e

echo "=== SpecDenoise Platform Setup ==="
echo

# Check Python version
echo "Checking Python version..."
if ! command -v python3 &> /dev/null; then
    echo "Error: python3 not found. Please install Python 3.9 or higher."
    exit 1
fi

PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}' | cut -d. -f1,2)
REQUIRED_VERSION="3.9"

if [ "$(printf '%s\n' "$REQUIRED_VERSION" "$PYTHON_VERSION" | sort -V | head -n1)" != "$REQUIRED_VERSION" ]; then
    echo "Warning: Python $PYTHON_VERSION detected. Python 3.9+ recommended."
fi

echo "✓ Python $PYTHON_VERSION detected"
echo

# Create virtual environment
echo "Creating virtual environment..."
if [ ! -d ".venv" ]; then
    python3 -m venv .venv
    echo "✓ Virtual environment created"
else
    echo "✓ Virtual environment already exists"
fi
echo

# Activate virtual environment
echo "Activating virtual environment..."
source .venv/bin/activate
echo "✓ Virtual environment activated"
echo

# Upgrade pip
echo "Upgrading pip..."
pip install --upgrade pip setuptools wheel
echo "✓ pip upgraded"
echo

# Install dependencies
echo "Installing dependencies..."
pip install -r requirements.txt
echo "✓ Dependencies installed"
echo

# Create necessary directories
echo "Creating directories..."
mkdir -p specdenoise_core/adapters
mkdir -p specdenoise_service/static
mkdir -p specdenoise_mcp
mkdir -p benchmarks
mkdir -p tests
mkdir -p docs
mkdir -p ops/ci
mkdir -p ops/deploy
echo "✓ Directories created"
echo

# Run tests if they exist
echo "Running tests..."
if [ -f "tests/test_scientific.py" ]; then
    pytest tests/test_scientific.py -v || {
        echo "Warning: Some tests failed. This is expected during initial setup."
    }
else
    echo "No tests found yet."
fi
echo

echo "=== Setup Complete ==="
echo
echo "Next steps:"
echo "1. Activate the virtual environment: source .venv/bin/activate"
echo "2. Start the service: python -m specdenoise_service --config specdenoise_service/config.example.yaml"
echo "3. Open http://127.0.0.1:8310 in your browser"
echo