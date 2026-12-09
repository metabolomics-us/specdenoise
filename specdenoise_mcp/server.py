"""SpecDenoise MCP Server

Model Context Protocol server for SpecDenoise spectral denoising.
Exposes denoising capabilities as MCP tools for AI agents.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    CallToolResult,
    TextContent,
    Tool,
)

from specdenoise_core.engine import denoise_spectrum
from specdenoise_core.contracts import SpectrumRequest, BatchRequest

logger = logging.getLogger(__name__)

# Create MCP server
app = Server("specdenoise")


@app.list_tools()
async def list_tools() -> list[Tool]:
    """List available MCP tools."""
    return [
        Tool(
            name="denoise_spectrum",
            description="Denoise a single MS/MS spectrum using SpecDenoise algorithm",
            inputSchema={
                "type": "object",
                "properties": {
                    "precursor_mz": {
                        "type": "number",
                        "description": "Precursor m/z value",
                    },
                    "polarity": {
                        "type": "string",
                        "enum": ["positive", "negative"],
                        "description": "Ion polarity",
                    },
                    "charge": {
                        "type": "integer",
                        "description": "Charge state",
                    },
                    "formula": {
                        "type": "string",
                        "description": "Molecular formula (optional, e.g., 'C6H12O6')",
                    },
                    "adduct": {
                        "type": "string",
                        "description": "Adduct (optional, e.g., '[M+H]+')",
                    },
                    "peaks": {
                        "type": "array",
                        "items": {
                            "type": "array",
                            "items": {"type": "number"},
                            "minItems": 2,
                            "maxItems": 2,
                        },
                        "description": "Array of [mz, intensity] pairs",
                    },
                    "strategy": {
                        "type": "string",
                        "enum": ["t0", "t1", "auto", "free"],
                        "description": "Denoising strategy",
                        "default": "auto",
                    },
                },
                "required": ["precursor_mz", "polarity", "charge", "peaks"],
            },
        ),
        Tool(
            name="get_capabilities",
            description="Get SpecDenoise server capabilities and limits",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
        Tool(
            name="list_reason_codes",
            description="List all denoising reason codes and their meanings",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> CallToolResult:
    """Handle MCP tool calls."""
    try:
        if name == "denoise_spectrum":
            return await _denoise_spectrum(arguments)
        elif name == "get_capabilities":
            return await _get_capabilities()
        elif name == "list_reason_codes":
            return await _list_reason_codes()
        else:
            raise ValueError(f"Unknown tool: {name}")
    except Exception as e:
        logger.error(f"Tool {name} failed: {e}", exc_info=True)
        return CallToolResult(
            content=[TextContent(type="text", text=f"Error: {str(e)}")],
            isError=True,
        )


async def _denoise_spectrum(args: dict[str, Any]) -> CallToolResult:
    """Denoise a single spectrum."""
    # Build request
    request = SpectrumRequest(
        precursor_mz=args["precursor_mz"],
        polarity=args["polarity"],
        charge=args["charge"],
        formula=args.get("formula"),
        adduct=args.get("adduct"),
        peaks=[tuple(p) for p in args["peaks"]],
        strategy=args.get("strategy", "auto"),
    )
    
    # Run denoising
    result = denoise_spectrum(request)
    
    # Format result
    output = {
        "status": result.status,
        "algorithm": f"{result.algorithm_id} v{result.algorithm_version}",
        "strategy": result.effective_strategy,
        "runtime_ms": result.runtime_ms,
        "original_peaks": result.original_peak_count,
        "retained_peaks": result.retained_peak_count,
        "removed_peaks": result.removed_peak_count,
        "intensity_retained": result.retained_intensity_fraction,
        "denoised_spectrum": result.denoised_spectrum,
        "decisions": [
            {
                "mz": d.mz,
                "intensity": d.intensity,
                "retained": d.retained,
                "reason": d.reason_text,
            }
            for d in result.decisions
        ],
    }
    
    if result.candidates:
        output["formula_candidates"] = [
            {
                "rank": c.rank,
                "formula": c.formula,
                "score": c.score,
                "explained_fraction": c.explained_fraction,
            }
            for c in result.candidates[:5]  # Top 5
        ]
    
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(output, indent=2))]
    )


async def _get_capabilities() -> CallToolResult:
    """Get server capabilities."""
    from specdenoise_service.app import create_app
    
    app = create_app()
    capabilities = {
        "schema_version": "1.0",
        "algorithm_versions": {"specdenoise": "1.3.1"},
        "strategies": ["t0", "t1", "auto", "free"],
        "max_peaks": 2000,
        "max_batch_size": 50,
        "max_request_bytes": 524288,
        "rate_limit_per_minute": 300,
        "supported_formats": ["msp", "text", "csv", "json"],
        "supported_elements": ["C", "H", "N", "O", "P", "S", "F", "Cl", "Br", "I"],
    }
    
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(capabilities, indent=2))]
    )


async def _list_reason_codes() -> CallToolResult:
    """List reason codes."""
    from specdenoise_core.upstream import get_reason_codes
    
    codes = get_reason_codes()
    output = {
        "reason_codes": [
            {"code": code, "description": desc}
            for code, desc in sorted(codes.items())
        ]
    }
    
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(output, indent=2))]
    )


async def main():
    """Run the MCP server."""
    async with stdio_server() as (read_stream, write_stream):
        await app.run(
            read_stream,
            write_stream,
            app.create_initialization_options(),
        )


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())