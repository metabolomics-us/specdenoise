"""SpecDenoise service entry point."""
import argparse
import logging
import sys

import uvicorn

from specdenoise_service.app import create_app
from specdenoise_service.config import load_config


def main():
    """Main entry point for the SpecDenoise service."""
    parser = argparse.ArgumentParser(description="SpecDenoise REST API and Web Service")
    parser.add_argument("--config", required=True, help="Path to configuration YAML file")
    parser.add_argument("--host", help="Override host from config")
    parser.add_argument("--port", type=int, help="Override port from config")
    parser.add_argument("--debug", action="store_true", help="Enable debug mode")
    
    args = parser.parse_args()
    
    # Configure logging
    log_level = logging.DEBUG if args.debug else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    
    # Load configuration
    try:
        config = load_config(args.config)
    except Exception as e:
        print(f"Error loading config: {e}", file=sys.stderr)
        sys.exit(1)
    
    # Override host/port if specified
    host = args.host or config.host
    port = args.port or config.port
    
    # Create and run app
    app = create_app(config)
    
    print(f"Starting SpecDenoise service on {host}:{port}")
    print(f"Documentation: http://{host}:{port}/docs")
    print(f"Website: http://{host}:{port}/")
    
    uvicorn.run(
        app,
        host=host,
        port=port,
        log_level="debug" if args.debug else "info",
        access_log=True,
    )


if __name__ == "__main__":
    main()