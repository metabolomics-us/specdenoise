"""Exercise the real server processes with a known Hoffman T1 spectrum."""

import json
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pytest
import specdenoise
from mcp import Client

SPECTRUM = {
    "precursor_mz": 181.0707,
    "polarity": "positive",
    "formula": "C6H12O6",
    "adduct": "[M+H]+",
    "peaks": [[163.0601, 70.0], [180.5707, 20.0], [181.0707, 100.0]],
}
EXPECTED = [True, False, True]


@pytest.fixture(params=["rest", "mcp"])
def running_service(request, unused_tcp_port, tmp_path):
    service = request.param
    port = unused_tcp_port
    command = [sys.executable, "-m"]
    if service == "rest":
        command += ["specdenoise_service", "--config", "specdenoise_service/config.example.yaml"]
    else:
        command += ["specdenoise_mcp.server"]
    command += ["--port", str(port)]
    base = f"http://127.0.0.1:{port}"
    log = tmp_path / "server.log"
    with log.open("wb") as output, subprocess.Popen(
        command, stdout=output, stderr=subprocess.STDOUT,
    ) as process:
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    with urlopen(base + "/healthz", timeout=1) as response:
                        assert json.load(response)["status"] == "ok"
                    break
                except URLError:
                    time.sleep(0.1)
            else:
                pytest.fail(log.read_text())
            yield service, base
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()


def post(base, path, payload):
    req = Request(
        base + path, json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=180) as response:
        return json.load(response)


@pytest.mark.asyncio
async def test_t1_uses_the_real_algorithm(running_service):
    service, base = running_service
    mz, intensity = zip(*SPECTRUM["peaks"])
    upstream = specdenoise.denoise(
        mz, intensity, SPECTRUM["precursor_mz"], formula=SPECTRUM["formula"],
        adduct=SPECTRUM["adduct"], charge=1,
    )
    assert upstream.keep.tolist() == EXPECTED

    if service == "rest":
        payload = dict(SPECTRUM, options={"strategy": "t1"})
        with urlopen(base + "/v1/reason-codes", timeout=5) as response:
            assert json.load(response)["codes"]["3"]
        result = post(base, "/v1/classify", payload)
        batch = post(base, "/v1/classify/batch", {"spectra": [payload]})
        assert batch["completed"] == 1
        assert batch["results"][0]["removed_peak_count"] == 1
        with pytest.raises(HTTPError) as error:
            post(base, "/v1/classify", dict(payload, peaks=[]))
        assert error.value.code == 422
    else:
        async with Client(base + "/mcp", read_timeout_seconds=180) as client:
            assert client.server_info.name == "specdenoise"
            tools = await client.list_tools()
            assert {tool.name for tool in tools.tools} == {
                "denoise_spectrum", "get_capabilities", "list_reason_codes",
            }
            for tool_name in ("get_capabilities", "list_reason_codes"):
                response = await client.call_tool(tool_name)
                assert response.structured_content["data"]
            response = await client.call_tool(
                "denoise_spectrum", dict(SPECTRUM, strategy="t1"),
            )
            assert not response.is_error
            result = response.structured_content["data"]
            invalid = await client.call_tool("denoise_spectrum", dict(SPECTRUM, peaks=[]))
            assert invalid.is_error
            assert json.loads(invalid.content[0].text)["code"] == "INVALID_INPUT"

    assert result["status"] == "success"
    assert result["effective_strategy"] == "t1"
    assert result["removed_peak_count"] == 1
    assert [decision["retained"] for decision in result["decisions"]] == EXPECTED
    assert [decision["reason_code"] for decision in result["decisions"]] == upstream.reason.tolist()
