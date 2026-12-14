"""MCP transport for the existing SpecDenoise scientific engine."""

from __future__ import annotations

import argparse
from dataclasses import asdict

import anyio
import orjson
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import CallToolResult, TextContent, ToolAnnotations
from starlette.requests import Request
from starlette.responses import JSONResponse

from specdenoise_core.contracts import StrategyType
from specdenoise_core.engine import denoise_spectrum
from specdenoise_core.upstream import get_reason_codes, get_upstream_commit, get_upstream_version
from specdenoise_service.app import ApiError, _validate_spectrum_request
from specdenoise_service.config import Config, load_config

VERSION = "1.0.0"


def tool_error(code: str, message: str) -> CallToolResult:
    payload = orjson.dumps({"code": code, "message": message, "retryable": False})
    return CallToolResult(
        is_error=True,
        content=[TextContent(type="text", text=payload.decode())],
    )


def structured_result(payload: dict) -> CallToolResult:
    envelope = {
        "data": payload,
        "provenance": {"study_ids": [], "sample_ids": [], "job_ids": [], "file_refs": []},
        "page": {"next_cursor": None, "has_more": False},
        "partial": {"missing": []},
        "truncated": False,
    }
    encoded = orjson.dumps(envelope)
    if len(encoded) > 20 * 1024:
        return tool_error("INVALID_INPUT", "Result exceeds the MCP response limit. Submit the full spectrum through the REST API.")
    return CallToolResult(
        content=[TextContent(type="text", text=encoded.decode())],
        structured_content=envelope,
    )


def create_server(config: Config) -> MCPServer:
    server = MCPServer(
        name="specdenoise",
        version=VERSION,
        description="MS/MS spectral denoising with Project Hoffman",
    )
    workers = anyio.CapacityLimiter(config.max_pending)

    @server.tool(
        name="denoise_spectrum",
        description="Classify MS/MS fragments by neutral-loss plausibility with Project Hoffman.",
        annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False),
    )
    async def clean(
        precursor_mz: float,
        polarity: str,
        charge: int | None = None,
        formula: str | None = None,
        adduct: str | None = None,
        peaks: list[list[float]] | None = None,
        strategy: StrategyType = "auto",
    ) -> CallToolResult:
        try:
            spectrum = _validate_spectrum_request({
                "precursor_mz": precursor_mz,
                "polarity": polarity,
                "charge": charge,
                "formula": formula,
                "adduct": adduct,
                "peaks": peaks,
                "options": {"strategy": strategy},
            }, config)
        except ApiError as err:
            return tool_error("INVALID_INPUT", err.detail)

        result = await anyio.to_thread.run_sync(denoise_spectrum, spectrum, limiter=workers)
        if result.status == "failed":
            return tool_error("INTERNAL", "Project Hoffman execution failed")
        return structured_result(orjson.loads(orjson.dumps(asdict(result))))

    @server.tool(
        description="Report the SpecDenoise version, spectrum limits, and supported processing strategies.",
        annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False),
    )
    def get_capabilities() -> CallToolResult:
        return structured_result({
            "service": "SpecDenoise",
            "version": VERSION,
            "algorithm_version": get_upstream_version(),
            "upstream_commit": get_upstream_commit(),
            "limits": {
                "max_peaks": config.max_peaks,
                "max_request_bytes": config.max_body_bytes,
                "max_response_bytes": 20 * 1024,
            },
            "strategies": ["t0", "t1", "auto", "free"],
        })

    @server.tool(
        description="List SpecDenoise fragment decision codes.",
        annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False),
    )
    def list_reason_codes() -> CallToolResult:
        return structured_result({"codes": {str(code): text for code, text in get_reason_codes().items()}})

    @server.custom_route("/healthz", methods=["GET"])
    async def healthz(request: Request) -> JSONResponse:
        return JSONResponse({
            "status": "ok",
            "version": VERSION,
            "checks": [{"name": "project_hoffman", "status": "ok", "latency_ms": 0}],
        })

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stdio", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8311)
    parser.add_argument("--config")
    parser.add_argument("--allowed-host", action="append", default=[])
    args = parser.parse_args()
    config = load_config(args.config) if args.config else Config()
    server = create_server(config)
    if args.stdio:
        server.run("stdio")
        return

    server.run(
        "streamable-http",
        host=args.host,
        port=args.port,
        stateless_http=True,
        json_response=True,
        max_request_body_size=config.max_body_bytes,
        transport_security=TransportSecuritySettings(
            allowed_hosts=["127.0.0.1:*", "localhost:*", *args.allowed_host],
        ),
    )


if __name__ == "__main__":
    main()
