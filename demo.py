import argparse
import asyncio
import json
from pathlib import Path

from mcp import Client

from procurement import ComplianceResult, LevelResult, Package
from review_runner import run
from samples import make_package
from server import server as in_process_server


async def evaluate(subprocess: bool) -> None:
    expected = [
        ("development", False, "C", "A", "B"),
        ("held_out", False, "A", "C", "B"),
        ("held_out", True, "B", "C", None),
    ]
    for case, revised, winner, missing_cost, missing_rating in expected:
        package = make_package(case, revised)
        result = await run(package, subprocess)
        level = LevelResult.model_validate(result["leveling"])
        compliance = ComplianceResult.model_validate(result["compliance"])
        assert result["recommendation"]["bid_id"] == winner, result
        assert {bid.bid_id for bid in level.bids if bid.comparable_price is None} == {missing_cost}
        assert {bid.bid_id for bid in compliance.bids if any(
            row.status != "meets" for row in bid.findings
        )} == ({missing_rating} if missing_rating else set())
        findings = [row for bid in [*level.bids, *compliance.bids] for row in bid.findings]
        assert all(row.evidence for row in findings)
        print(f"{case} revised={revised}: recommend {winner}, {len(findings)} cited findings, "
              f"{result['elapsed_seconds']:.3f}s end-to-end")


    package = make_package("held_out")
    remaining = package.model_copy(update={"quotes": [quote for quote in package.quotes if quote.bid_id != "A"]})
    outcome = await run(remaining, subprocess)
    assert outcome["recommendation"]["status"] == "needs_review"
    assert outcome["recommendation"]["bid_id"] is None
    print("held_out without the eligible bid: needs review")

    async with Client(in_process_server, raise_exceptions=True) as client:
        tools = await client.list_tools()
        assert {tool.name for tool in tools.tools} == {
            "level_switchgear_bids", "check_switchgear_compliance"
        }
        response = await client.call_tool("check_switchgear_compliance", {"package": package.model_dump(mode="json")})
        independent = ComplianceResult.model_validate(response.structured_content)
        assert {bid.bid_id for bid in independent.bids} == {"A", "B", "C"}
        assert next(row for bid in independent.bids if bid.bid_id == "B" for row in bid.findings
                    if row.item == "short-circuit withstand").status == "needs_review"
        print("compliance tool passed without a bid-leveling handoff")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, help="Path to a package JSON file.")
    parser.add_argument("--case", choices=["development", "held_out"], default="development")
    parser.add_argument("--revised", action="store_true")
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--stdio", action="store_true", help="Run MCP over subprocess stdio.")
    args = parser.parse_args()
    if args.evaluate:
        asyncio.run(evaluate(args.stdio))
    else:
        package = (Package.model_validate_json(args.package.read_text(encoding="utf-8"))
                   if args.package else make_package(args.case, args.revised))
        print(json.dumps(asyncio.run(run(package, args.stdio)), indent=2))


