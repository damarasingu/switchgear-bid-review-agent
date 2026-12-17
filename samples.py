from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

from procurement import Package, Quote

ROOT = Path("demo-data")


def make_package(name: str, revised: bool = False, root: Path = ROOT) -> Package:
    if name not in {"development", "held_out"}:
        raise ValueError("Unknown sample package.")
    folder = root / (name + ("_revised" if revised else ""))
    folder.mkdir(parents=True, exist_ok=True)
    held_out = name == "held_out"

    def pdf(filename: str, title: str, rows: list[str]) -> str:
        path = folder / filename
        canvas = Canvas(str(path))
        text = canvas.beginText(54, 755)
        text.setFont("Helvetica", 11)
        for line in [title, "SYNTHETIC SAMPLE - no real vendor offer or certified product", "", *rows]:
            text.textLine(line)
        canvas.drawText(text)
        canvas.save()
        return path.as_posix()

    current = "2500 A" if held_out else "2000 A"
    withstand = "85 kA" if held_out else "65 kA"
    spec = pdf("spec.pdf", "Fictional Data Center - Low Voltage Switchgear", [
        "Scope | commissioning | Required",
        f"Requirement | short-circuit withstand | >= {withstand}",
        f"Requirement | continuous current | >= {current}",
        "Requirement | voltage | = 480 V",
    ])
    quotes = []
    actors = ["A", "B", "C"]
    if held_out:
        actors.reverse()
    for role, bid_id in enumerate(actors):
        configuration = f"SAMPLE-{name.upper()}-{bid_id}"
        terms = [
            f"Configuration | offered assembly | {configuration}",
            f"Price | base | INR {1000000 + role * 100000}",
            f"Scope | commissioning | {'Excluded' if role == 0 else 'Included'}",
        ]
        values = [
            f"Configuration | assembly | {configuration}",
            "Rating | voltage | 0.48 kV",
            f"Rating | continuous current | {current}",
        ]
        if role != 1 or revised:
            values.append(f"Rating | short-circuit withstand | {withstand}")
        file = pdf(f"quote-{bid_id}.pdf", f"Fictional Quote {bid_id}", terms[::-1] if held_out else terms)
        submittal = pdf(f"submittal-{bid_id}.pdf", f"Fictional Submittal {bid_id}", values)
        quotes.append(Quote(bid_id=bid_id, quote_pdf=file, technical_pdfs=[submittal]))
    return Package(spec_pdf=spec, quotes=quotes)


if __name__ == "__main__":
    for case in ("development", "held_out"):
        package = make_package(case)
        folder = Path(package.spec_pdf).parent
        (folder / "package.json").write_text(package.model_dump_json(indent=2), encoding="utf-8")

