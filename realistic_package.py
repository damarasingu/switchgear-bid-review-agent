from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from procurement import Package, Quote

ROOT = Path("output/pdf/meridian-switchgear")
NAVY = HexColor("#142F3B")
TEAL = HexColor("#08756E")
PALE = HexColor("#EBF4F3")


def write_pdf(name, reference, pages):
    path = ROOT / name
    pdf = Canvas(str(path), pagesize=A4)
    pdf.setTitle(reference)
    for page, (title, sections) in enumerate(pages, 1):
        pdf.setFillColor(NAVY)
        pdf.rect(0, 728, 596, 114, fill=1, stroke=0)
        pdf.setFillColor(white)
        pdf.setFont("Helvetica", 10)
        pdf.drawString(46, 809, "MERIDIAN DATA CENTRE  /  PROCUREMENT PACKAGE E-04")
        pdf.setFont("Helvetica-Bold", 23)
        pdf.drawString(46, 766, title)
        pdf.setFont("Helvetica", 10)
        pdf.drawString(46, 745, reference)
        y = 691
        for heading, lines in sections:
            pdf.setFillColor(TEAL)
            pdf.setFont("Helvetica-Bold", 12)
            pdf.drawString(46, y, heading)
            y -= 25
            for line in lines:
                if "|" in line:
                    pdf.setFillColor(PALE)
                    pdf.roundRect(46, y - 6, 503, 21, 3, fill=1, stroke=0)
                    pdf.setFont("Courier", 9)
                else:
                    pdf.setFont("Helvetica", 11)
                pdf.setFillColor(NAVY)
                assert pdf.stringWidth(line) < 491, line
                pdf.drawString(54, y, line)
                y -= 26
            y -= 20
        pdf.setStrokeColor(TEAL)
        pdf.line(46, 60, 549, 60)
        pdf.setFont("Helvetica", 9)
        pdf.drawString(46, 43, "SYNTHETIC PROCUREMENT FIXTURE  /  NOT A COMMERCIAL OFFER")
        pdf.drawRightString(549, 43, f"{page} / {len(pages)}")
        pdf.showPage()
    pdf.save()
    return path.as_posix()


def make():
    ROOT.mkdir(parents=True, exist_ok=True)
    spec = write_pdf("project-spec.pdf", "E-04 / Issue for tender / 30 Nov 2026", [
        ("Package scope", [
            ("Supply and commissioning", [
                "The package includes one indoor low-voltage switchgear lineup.",
                "Scope | commissioning | Required",
                "Include factory testing and provide the final as-built documentation.",
            ]),
            ("Bid return instructions", [
                "Price the base offer in INR. Identify exclusions and separately priced options.",
                "Technical schedules must identify the exact proposed assembly.",
                "Commercial comparison in this exercise uses pre-tax prices.",
            ]),
        ]),
        ("Technical schedule", [
            ("Mandatory assembly ratings", [
                "Requirement | voltage                   | 480 V",
                "Requirement | continuous current        | minimum 2500 A",
                "Requirement | short-circuit withstand   | minimum 85 kA",
            ]),
            ("Evidence required", [
                "Provide configuration-specific ratings in the technical submittal.",
                "List any deviations against the specified assembly ratings.",
            ]),
        ]),
    ])

    def quote(bid, revision, config, amount, addon=None):
        change = ("Supersedes R0. Adds separately priced commissioning; base scope is unchanged."
                  if addon else "Commercial scope exclusions are listed in the separate attachment.")
        rows = [f"Base offer                 | 1 lineup      | INR {amount:,}"]
        if addon:
            rows.append(f"Add-on: commissioning      | 1 visit       | INR {addon:,}")
        return write_pdf(f"bid-{bid}-{revision}.pdf", f"Bid {bid.upper()} / {revision.upper()} / Package E-04", [
            ("Commercial offer", [
                ("Offer summary", [
                    f"Configuration | offered assembly | {config}",
                    change,
                    "Prices are before tax. Freight is included in the base offer.",
                ]),
                ("Commercial conditions", [
                    "Validity: 30 calendar days. Delivery: 22 weeks after approved submittals.",
                    "Prices apply to one complete lineup as described in the technical schedule.",
                ]),
            ]),
            ("Price schedule", [
                ("Schedule P1", [
                    "Item                       | Quantity      | Extended price",
                    *rows,
                ]),
                ("Payment terms", [
                    "20% on order, 70% after factory acceptance, 10% at delivery.",
                    "See the exclusion attachment for items outside the base offer.",
                ]),
            ]),
        ])

    def scope(bid, commissioning):
        return write_pdf(f"bid-{bid}-scope.pdf", f"Bid {bid.upper()} / Commercial attachment S1", [
            ("Scope and exclusions", [
                ("Base supply", [
                    "Lineup, factory testing, freight and standard documentation are included.",
                    f"On-site commissioning is {commissioning} in the base price.",
                ]),
                ("By others", [
                    "Site unloading, field cabling and civil works are by the general contractor.",
                    "Any separately priced commissioning option appears in the active quote.",
                ]),
            ]),
        ])

    def technical(bid, config, withstand):
        return write_pdf(f"bid-{bid}-technical.pdf", f"Bid {bid.upper()} / Technical attachment T1", [
            ("Assembly submittal", [
                ("Equipment identity", [
                    f"Configuration | assembly | {config}",
                    "Indoor metal-enclosed distribution lineup for the E-04 tender.",
                ]),
            ]),
            ("Nameplate schedule", [
                ("Ratings for the assembly identified on page 1", [
                    "Rating | voltage                   | 480 V",
                    "Rating | continuous current        | 2500 A",
                    f"Rating | short-circuit withstand   | {withstand} kA",
                ]),
            ]),
        ])

    a_scope = scope("a", "excluded")
    a_tech = technical("a", "FIXTURE-A2500", 85)
    a0 = Quote(bid_id="A", quote_pdf=quote("a", "r0", "FIXTURE-A2500", 4900000),
               commercial_pdfs=[a_scope], technical_pdfs=[a_tech])
    a1 = a0.model_copy(update={"quote_pdf": quote("a", "r1", "FIXTURE-A2500", 4900000, 320000)})
    b = Quote(bid_id="B", quote_pdf=quote("b", "r0", "FIXTURE-B2500", 5400000),
              commercial_pdfs=[scope("b", "included")], technical_pdfs=[technical("b", "FIXTURE-B2500", 100)])
    c = Quote(bid_id="C", quote_pdf=quote("c", "r0", "FIXTURE-C2500", 4700000),
              commercial_pdfs=[scope("c", "included")], technical_pdfs=[technical("c", "FIXTURE-C2500", 65)])
    for name, bid in [("original", a0), ("revised", a1)]:
        manifest = Package(spec_pdf=spec, quotes=[bid, b, c])
        (ROOT / f"{name}.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")


if __name__ == "__main__":
    make()
