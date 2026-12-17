import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import UploadFile

from procurement import Package, Quote
from review_runner import run
from samples import make_package

ROOT = Path(__file__).resolve().parent
MAX_PDF_BYTES = 20 * 1024 * 1024
app = FastAPI(title="Switchgear Procurement Review")


@app.post("/api/sample")
async def sample(revised: bool = False):
    with TemporaryDirectory(prefix="switchgear-sample-") as directory:
        package = make_package("held_out", revised, root=Path(directory))
        return await run(package, subprocess=True, extractor_env={
            "BID_DATA_ROOT": directory, "BID_EXTRACTOR": "sample"
        })



def review_error(error: Exception) -> HTTPException:
    cause = error
    while isinstance(cause, BaseExceptionGroup):
        cause = cause.exceptions[0]
    message = str(cause).lower()
    if "429" in message:
        return HTTPException(429, "The model provider rate limit was reached. Try again shortly.")
    if any(code in message for code in ("401", "403", "api key")):
        return HTTPException(400, "The model provider rejected access. Check the API key and project quota.")
    logging.getLogger(__name__).warning("Review failed (%s)", type(cause).__name__)
    return HTTPException(422, "The review could not complete. Check that the PDFs contain searchable text and a project-specific specification.")


@app.post("/api/meridian/{revision}")
async def meridian(revision: str, request: Request):
    if revision not in {"original", "revised"}:
        raise HTTPException(404, "Unknown Meridian revision.")
    async with request.form(max_files=0, max_fields=1) as form:
        key = str(form.get("gemini_key", "")).strip() or os.environ.get("GEMINI_API_KEY")
    if not key:
        raise HTTPException(400, "Enter your Gemini key in Documents to test this package.")
    path = ROOT / "output" / "pdf" / "meridian-switchgear" / f"{revision}.json"
    package = Package.model_validate_json(path.read_text(encoding="utf-8"))
    try:
        report = await run(package, subprocess=True, extractor_env={
            "BID_DATA_ROOT": str(ROOT), "BID_EXTRACTOR": "gemini", "GEMINI_API_KEY": key,
        })
    except Exception as error:
        raise review_error(error) from error
    report["package_revision"] = revision
    return report


@app.post("/api/review")
async def review(request: Request):
    async with request.form(max_files=25, max_fields=6) as form:
        try:
            count = int(str(form.get("count", "")))
        except ValueError as error:
            raise HTTPException(400, "Select a valid bid count.") from error
        if not 1 <= count <= 6:
            raise HTTPException(400, "Upload between one and six bids.")

        key = str(form.get("gemini_key", "")).strip()
        extractor = {"BID_EXTRACTOR": "gemini", "GEMINI_API_KEY": key} if key else {}
        if not key and not os.environ.get("GEMINI_API_KEY") and not os.environ.get("OPENAI_API_KEY"):
            raise HTTPException(400, "Enter a Gemini key to review uploaded PDFs.")
        if not key:
            if os.environ.get("BID_EXTRACTOR") in {"gemini", "openai"}:
                extractor["BID_EXTRACTOR"] = os.environ["BID_EXTRACTOR"]
            else:
                extractor["BID_EXTRACTOR"] = "gemini" if os.environ.get("GEMINI_API_KEY") else "openai"

        with TemporaryDirectory(prefix="switchgear-upload-") as directory:
            root = Path(directory)

            async def save(upload, slot):
                if not isinstance(upload, UploadFile) or not upload.filename:
                    raise HTTPException(400, f"Upload a PDF for {slot}.")
                data = await upload.read(MAX_PDF_BYTES + 1)
                if len(data) > MAX_PDF_BYTES or not data.startswith(b"%PDF-"):
                    raise HTTPException(400, f"{slot} must be a PDF no larger than 20 MB.")
                filename = upload.filename.replace(chr(92), "/").rsplit("/", 1)[-1]
                path = root / slot / filename
                if Path(filename).suffix.lower() != ".pdf":
                    raise HTTPException(400, f"{slot} needs a .pdf filename.")
                path.parent.mkdir()
                path.write_bytes(data)
                return path.relative_to(root).as_posix()

            spec = await save(form.get("spec"), "Specification")
            bids = []
            for index in range(1, count + 1):
                quote = await save(form.get(f"quote_{index}"), f"Bid {index} quote")
                submittals = [await save(file, f"Bid {index} submittal {number}")
                              for number, file in enumerate(form.getlist(f"submittal_{index}"), 1)]
                attachments = [await save(file, f"Bid {index} commercial attachment {number}")
                               for number, file in enumerate(form.getlist(f"commercial_{index}"), 1)]
                bids.append(Quote(bid_id=str(index), quote_pdf=quote, technical_pdfs=submittals,
                                  commercial_pdfs=attachments))
            extractor["BID_DATA_ROOT"] = directory
            try:
                return await run(Package(spec_pdf=spec, quotes=bids), subprocess=True, extractor_env=extractor)
            except Exception as error:
                raise review_error(error) from error



app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="dashboard")
