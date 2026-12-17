import asyncio
import json
import os
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

import streamlit as st

from review_runner import run
from procurement import Package, Quote
from samples import make_package

st.set_page_config(page_title="Switchgear Bid Review", layout="wide")
st.title("Switchgear Bid Review")
st.caption("Compare supplier scope and pricing, then verify each offer against the project specification.")

if st.session_state.pop("show_overview", False):
    st.session_state.dashboard_page = "Overview"

with st.sidebar:
    st.subheader("Procurement review")
    page = st.radio("Navigation", ["Documents", "Overview", "Findings"], key="dashboard_page",
                    label_visibility="collapsed")
    if "review" in st.session_state:
        st.caption(f"{len(st.session_state.review['leveling']['bids'])} bids reviewed")

if page == "Documents":
    st.header("Prepare a review")
    previous = st.session_state.get("document_draft", {})
    modes = ["Sample package", "Upload project PDFs"]
    mode = st.radio("Input", modes, index=modes.index(previous.get("mode", modes[0])), horizontal=True)
    draft = {"mode": mode}
    extractor = os.environ.get("BID_EXTRACTOR", "sample")

    extractor_env = None

    if mode == "Sample package":
        case = st.selectbox("Package", ["development", "held_out"],
                            index=int(previous.get("case") == "held_out"), format_func=lambda value: {
            "development": "Development · three supplier quotes",
            "held_out": "Held-out · different ratings and bid order",
        }[value])
        revised = st.checkbox("Include the revised submittal with the missing rating",
                              value=previous.get("revised", False))
        draft.update(case=case, revised=revised)
        ready = True
    else:
        if extractor == "sample" or (extractor == "gemini" and not os.environ.get("GEMINI_API_KEY")):
            gemini_key = st.text_input("Gemini API key", type="password",
                                       help="Used for this session's review subprocess.")
            if gemini_key.strip():
                extractor = "gemini"
                extractor_env = {"BID_EXTRACTOR": "gemini", "GEMINI_API_KEY": gemini_key.strip()}
        revision = st.session_state.get("upload_revision", 0)
        spec_column, count_column = st.columns([3, 1])
        spec = spec_column.file_uploader("Project specification", type="pdf", key=f"spec-{revision}") or previous.get("spec")
        if spec:
            spec_column.caption(f"Selected: {spec.name}")
        count = count_column.number_input("Supplier bids", min_value=1, max_value=6, value=previous.get("count", 2))
        uploads = []
        saved_uploads = dict(enumerate(previous.get("uploads", [])))
        for index in range(count):
            with st.container(border=True):
                st.markdown(f"**Bid {index + 1}**")
                quote_column, technical_column = st.columns(2)
                quote = quote_column.file_uploader("Supplier quote", type="pdf", key=f"quote-{revision}-{index}")
                submittals = technical_column.file_uploader("Technical submittals", type="pdf", accept_multiple_files=True,
                                            key=f"submittals-{revision}-{index}")
                saved_quote, saved_submittals = saved_uploads.get(index, (None, []))
                quote = quote or saved_quote
                submittals = submittals or saved_submittals
                uploads.append((quote, submittals))
                if quote:
                    quote_column.caption(f"Selected: {quote.name}")
                if submittals:
                    technical_column.caption(f"{len(submittals)} technical PDFs selected")
        draft.update(spec=spec, count=count, uploads=uploads)
        ready = bool(spec and all(quote for quote, _ in uploads) and extractor in {"openai", "gemini"})
        if extractor == "sample":
            st.info("Enter a Gemini key to review uploaded PDFs.")

    st.session_state.document_draft = draft
    if mode == "Upload project PDFs" and st.button("Clear selected PDFs"):
        # Rotate uploader keys so clearing also resets the visible widgets.
        st.session_state.document_draft = {"mode": mode}
        st.session_state.upload_revision = st.session_state.get("upload_revision", 0) + 1
        st.rerun()

    if st.button("Review bids", type="primary", disabled=not ready):
        root = Path(os.environ.get("BID_DATA_ROOT", ".")).resolve()
        try:
            with st.spinner("Running bid leveling and compliance through MCP…"):
                with TemporaryDirectory(prefix="switchgear-ui-", dir=root) as directory:
                    folder = Path(directory)
                    pdf_sources = {}
                    if mode == "Sample package":
                        package = make_package(case, revised, root=folder)
                    else:
                        def save_pdf(upload, filename):
                            path = folder / filename / Path(upload.name).name
                            path.parent.mkdir()
                            path.write_bytes(upload.getvalue())
                            return path.relative_to(root).as_posix()

                        quotes = []
                        for index, (quote, submittals) in enumerate(uploads, 1):
                            quotes.append(Quote(
                                bid_id=str(index),
                                quote_pdf=save_pdf(quote, f"quote-{index}.pdf"),
                                technical_pdfs=[save_pdf(file, f"submittal-{index}-{number}.pdf")
                                                for number, file in enumerate(submittals, 1)],
                            ))
                        package = Package(spec_pdf=save_pdf(spec, "spec.pdf"), quotes=quotes)
                    result = asyncio.run(run(package, subprocess=True, extractor_env=extractor_env))
                    documents = {package.spec_pdf}
                    for quote in package.quotes:
                        documents.update([quote.quote_pdf, *quote.technical_pdfs])
                    for document in documents:
                        pdf_sources[document] = (root / document).read_bytes()

            st.session_state.review = result
            st.session_state.pdf_sources = pdf_sources
            st.session_state.show_overview = True
            st.rerun()
        except Exception as exc:
            error = exc
            while isinstance(error, BaseExceptionGroup):
                error = error.exceptions[0]
            st.error(f"Review failed. {error}")

else:
    if "review" not in st.session_state:
        st.info("Choose a sample or upload your PDFs in Documents, then run the review.")
    else:
        result = st.session_state.review
        decision = result["recommendation"]
        leveling = result["leveling"]
        bids = leveling["bids"]
        compliance = {bid["bid_id"]: bid["findings"] for bid in result["compliance"]["bids"]}

        def display_price(amount, currency):
            return f"{currency} {Decimal(amount):,.0f}" if amount is not None and Decimal(amount) % 1 == 0 else (
                f"{currency} {Decimal(amount):,.2f}" if amount is not None else "Unresolved"
            )

        def technical_status(rows):
            statuses = {row["status"] for row in rows}
            if "deviates" in statuses:
                return "Deviation found"
            if rows and statuses == {"meets"}:
                return "Verified"
            return "Evidence needed"

        if page == "Overview":
            st.header("Award decision")
            if decision["bid_id"]:
                st.success(f"Recommend Bid {decision['bid_id']} for award review")
            else:
                st.warning("Hold award for review")
            st.write(decision["reason"])

            st.subheader("Supplier bids")
            for offset in range(0, len(bids), 3):
                visible_bids = bids[offset:offset + 3]
                for column, bid in zip(st.columns(min(3, len(bids))), visible_bids):
                    bid_id = bid["bid_id"]
                    with column.container(border=True):
                        st.markdown(f"**Bid {bid_id}**")
                        st.metric("Comparable price", display_price(bid["comparable_price"], bid["currency"]),
                                  border=False)
                        st.caption(f"Quoted: {display_price(bid['quoted_price'], bid['currency'])}")
                        status = technical_status(compliance[bid_id])
                        color = {"Verified": "green", "Evidence needed": "orange", "Deviation found": "red"}[status]
                        st.badge(status, color=color)

            st.subheader("Next steps")
            for bid in bids:
                actions = [row["detail"] for row in bid["findings"] if row["human_review_required"]]
                technical = compliance[bid["bid_id"]]
                actions.extend(row["detail"] for row in technical if row["status"] == "deviates")
                pending = [row for row in technical if row["human_review_required"]]
                if pending:
                    items = ", ".join(row["item"] for row in pending)
                    actions.append(f"Request a configuration-specific submittal confirming {items}.")
                if actions:
                    with st.container(border=True):
                        st.markdown(f"**Bid {bid['bid_id']}**")
                        for action in dict.fromkeys(actions):
                            st.write(action)
                        if not bid["technical_pdfs"]:
                            st.caption("Technical PDFs received: 0")
            if all(bid["comparable_price"] is not None and technical_status(compliance[bid["bid_id"]]) == "Verified"
                   for bid in bids):
                st.caption("All bids have comparable prices and verified technical checks.")

        else:
            st.header("Findings")
            selected_id = st.selectbox("Bid", [bid["bid_id"] for bid in bids], format_func=lambda bid_id: f"Bid {bid_id}")
            selected = next(bid for bid in bids if bid["bid_id"] == selected_id)
            st.caption(f"Technical PDFs received: {len(selected['technical_pdfs'])}")
            for label, rows in [("Commercial review", selected["findings"]),
                                ("Technical compliance", compliance[selected_id])]:
                st.subheader(label)
                for row in rows:
                    status = row["status"].replace("_", " ").capitalize()
                    with st.expander(f"{row['item'].capitalize()} · {status}"):
                        st.write(row["detail"])
                        st.caption(f"Evidence score {row['confidence']:.1f}")
                        for source in row["evidence"]:
                            st.caption(f"{Path(source['document']).name} · PDF page {source['page']}")
                            st.text(source["excerpt"])

        st.download_button("Download JSON report", json.dumps(result, indent=2),
                           file_name="switchgear-review.json", mime="application/json")
        with st.expander("Source PDFs and run details"):
            for document, data in sorted(st.session_state.pdf_sources.items()):
                filename = Path(document).name
                st.download_button(filename, data, file_name=filename, mime="application/pdf", key=document)
            st.caption(f"{leveling['metrics']['model']} · {result['elapsed_seconds']:.2f} s")
            st.caption(f"Estimated standard-rate model cost · USD {result['estimated_usd']:.6f}")
