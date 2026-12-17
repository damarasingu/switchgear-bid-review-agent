import os
import sys
import time

from mcp import Client, StdioServerParameters

from procurement import ComplianceResult, LevelResult, Package, recommend
from server import server as in_process_server


async def run(
    package: Package, subprocess: bool = False, extractor_env: dict[str, str] | None = None
) -> dict:
    started = time.perf_counter()
    env_names = ("BID_DATA_ROOT", "BID_EXTRACTOR", "OPENAI_API_KEY", "GEMINI_API_KEY")
    env = {key: os.environ[key] for key in env_names if key in os.environ}
    if extractor_env:
        env.update(extractor_env)
    server = (StdioServerParameters(command=sys.executable, args=["server.py"], env=env)
              if subprocess else in_process_server)
    async with Client(server, raise_exceptions=True, read_timeout_seconds=600) as client:
        payload = package.model_dump(mode="json")
        level_call = await client.call_tool("level_switchgear_bids", {"package": payload})
        level = LevelResult.model_validate(level_call.structured_content)
        check_call = await client.call_tool("check_switchgear_compliance", {
            "package": payload, "leveled_bids": level.model_dump(mode="json")
        })
        compliance = ComplianceResult.model_validate(check_call.structured_content)
    decision = recommend(level, compliance)
    return {"recommendation": decision, "elapsed_seconds": round(time.perf_counter() - started, 3),
            "estimated_usd": level.metrics.estimated_usd + compliance.metrics.estimated_usd,
            "leveling": level.model_dump(mode="json"),
            "compliance": compliance.model_dump(mode="json")}


