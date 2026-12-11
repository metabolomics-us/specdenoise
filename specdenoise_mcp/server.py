"""SpecDenoise MCP Server.

Exposes SpecDenoise denoising capabilities via Model Context Protocol.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List

import orjson
from mcp.server import MCPServer
from mcp_types import (
    CallToolResult,
    ListToolsResult,
    TextContent,
    Tool,
    ToolAnnotations,
)

from specdenoise_core.contracts import SpectrumRequest
from specdenoise_core.engine import denoise_spectrum as engine_denoise
from specdenoise_core.upstream import (
    get_upstream_version,
    get_upstream_commit,
    get_reason_codes,
)

log = logging.getLogger("specdenoise_mcp")

mcp = MCPServer(
    name="specdenoise",
    version="1.0.0",
    description="MS/MS spectral denoising using Project Hoffman algorithm",
)


@mcp.tool(
    name="denoise_spectrum",
    title="Denoise MS/MS Spectrum",
    description="Denoise a single MS/MS spectrum using the SpecDenoise algorithm. Removes noise peaks while preserving informative fragment ions.",
    annotations=ToolAnnotations(
        title="Denoise Spectrum",
        readOnlyHint=False,
        openWorldHint=False,
    ),
)
async def denoise_spectrum_tool(
    precursor_mz: float,
    polarity: str,
    charge: int = 1,
    formula: str | None = None,
    adduct: str | None = None,
    peaks: list[list[float]] | None = None,
    strategy: str = "auto",
) -> CallToolResult:
    """Denoise a single MS/MS spectrum.
    
    Args:
        precursor_mz: Precursor m/z value
        polarity: Ion polarity ("positive" or "negative")
        charge: Charge state (default: 1)
        formula: Molecular formula (optional)
        adduct: Adduct type (optional)
        peaks: List of [mz, intensity] pairs
        strategy: Denoising strategy ("t0", "t1", "auto", "free")
    
    Returns:
        Denoised spectrum with decisions and metadata
    """
    try:
        # Build request
        request = SpectrumRequest(
            precursor_mz=precursor_mz,
            polarity=polarity,
            charge=charge,
            formula=formula,
            adduct=adduct,
            peaks=peaks or [],
            strategy=strategy,
        )
        
        # Run denoising
        result = await asyncio.to_thread(engine_denoise, request)
        
        # Format response
        response = {
            "status": result.status,
            "algorithm": f"specdenoise v{get_upstream_version()}",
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
                    "code": d.code,
                    "reason": d.reason,
                }
                for d in result.decisions
            ],
        }
        
        return CallToolResult(
            content=[TextContent(type="text", text=orjson.dumps(response).decode())]
        )
        
    except Exception as e:
        log.exception("Denoising failed")
        return CallToolResult(
            content=[TextContent(type="text", text=f"Error: {str(e)}")],
            isError=True,
        )


@mcp.tool(
    name="get_capabilities",
    title="Get Server Capabilities",
    description="Get SpecDenoise server capabilities, limits, and supported features.",
    annotations=ToolAnnotations(
        title="Get Capabilities",
        readOnlyHint=True,
        idempotentHint=True,
    ),
)
async def get_capabilities_tool() -> CallToolResult:
    """Get server capabilities and limits."""
    from specdenoise_service.config import Config
    
    config = Config.from_yaml("/etc/specdenoise-service/config.yaml")
    
    response = {
        "service": "SpecDenoise",
        "version": "1.0.0",
        "algorithm": "SpecDenoise",
        "algorithm_version": get_upstream_version(),
        "upstream_commit": get_upstream_commit(),
        "limits": {
            "max_peaks": config.max_peaks,
            "max_intensity": config.max_intensity,
            "max_batch_size": config.max_batch_size,
            "rate_limit_per_minute": config.rate_limit_per_minute,
        },
        "strategies": ["t0", "t1", "auto", "free"],
        "supported_elements": ["C", "H", "N", "O", "P", "S", "F", "Cl", "Br", "I"],
    }
    
    return CallToolResult(
        content=[TextContent(type="text", text=orjson.dumps(response).decode())]
    )


@mcp.tool(
    name="list_reason_codes",
    title="List Reason Codes",
    description="List all denoising reason codes and their meanings.",
    annotations=ToolAnnotations(
        title="List Reason Codes",
        readOnlyHint=True,
        idempotentHint=True,
    ),
)
async def list_reason_codes_tool() -> CallToolResult:
    """List all denoising reason codes."""
    response = {
        "codes": get_reason_codes(),
    }
    
    return CallToolResult(
        content=[TextContent(type="text", text=orjson.dumps(response).decode())]
    )


async def main() -> None:
    """Run the MCP server."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    
    log.info("Starting SpecDenoise MCP server")
    log.info(f"Algorithm: specdenoise v{get_upstream_version()}")
    log.info(f"Upstream commit: {get_upstream_commit()}")
    
    # Run with SSE transport on port 8311
    # Allow external access with proper host validation
    from mcp.server.transport_security import TransportSecuritySettings
    
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=False,
        allowed_hosts=["specdenoise.mcp.metabolomics.us:*", "127.0.0.1:*", "localhost:*"],
        allowed_origins=["https://specdenoise.mcp.metabolomics.us", "http://127.0.0.1:*", "http://localhost:*"],
    )
    
    await mcp.run_sse_async(
        host="127.0.0.1",
        port=8311,
        transport_security=security
    )


if __name__ == "__main__":
    asyncio.run(main())
