from mcp.server.mcpserver import MCPServer

from procurement import ComplianceResult, LevelResult, Package, check_compliance, level_bids

server = MCPServer("Switchgear procurement specialists")


@server.tool()
def level_switchgear_bids(package: Package) -> LevelResult:
    """Compare quote prices and scope against mandatory project requirements."""
    return level_bids(package)


@server.tool()
def check_switchgear_compliance(package: Package, leveled_bids: LevelResult | None = None) -> ComplianceResult:
    """Check configuration-specific technical ratings, optionally using bid-leveling results."""
    if leveled_bids is not None:
        quotes = [quote for quote in package.quotes]
        if {(q.bid_id, q.quote_pdf, tuple(q.technical_pdfs), tuple(q.commercial_pdfs)) for q in quotes} != {
            (b.bid_id, b.quote_pdf, tuple(b.technical_pdfs), tuple(b.commercial_pdfs)) for b in leveled_bids.bids
        }:
            raise ValueError("Normalized bids must refer to the quote documents in the package.")
    return check_compliance(package, leveled_bids)


if __name__ == "__main__":
    server.run()
