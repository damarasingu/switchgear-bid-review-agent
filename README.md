# Switchgear procurement specialists

Two independently callable MCP tools help a procurement manager compare
low-voltage switchgear bids and verify the offered equipment against the
project specification. The demo client combines their results into a
recommendation for award review.

## Run the demo

From the repository root on Python 3.14:

```powershell
python -m pip install -r requirements.txt
python demo.py --stdio --evaluate
python demo.py --stdio --case held_out
python demo.py --stdio --case held_out --revised
```

The default sample extractor reads the labeled rows in the generated PDFs.
It is offline, costs $0 in model charges, and runs the same decision
logic as model mode. The demo uses generated PDFs, not recorded responses.
On the development machine, the three full sample packages each took
about 1.27-1.30 seconds end to end, including MCP server startup. The
evaluation also checks that the compliance tool works independently and
that the demo requests human review if no bid qualifies.

To connect another MCP client, configure it to run `python server.py` over
stdio with the repository as its working directory. Set `BID_DATA_ROOT`
to the directory containing the input PDFs if they live outside the working
directory. Package paths are relative to this directory. Run
`python samples.py` to generate example PDFs and package JSON manifests.

## Tools and handoff

- `level_switchgear_bids(package)` returns prices, scope findings, comparable
  totals, offered configurations, source references, and run metrics.
- `check_switchgear_compliance(package, leveled_bids=None)` returns one
  finding per requirement per offer. It accepts the normalized bid
  records as an optional handoff. It rechecks configuration evidence
  against the quote PDF and can extract the configuration independently
  when called with the package alone.

A package contains `spec_pdf` and `quotes`. Each quote contains
`bid_id`, `quote_pdf`, and `technical_pdfs`. Both tools return
structured MCP responses. The demo client recommends the lowest comparable
price among bids with verified scope and all technical requirements met,
when eligible offers share a currency and there is a unique lowest price.
An unresolved result includes a question for the buyer to investigate.

## Model-backed extraction

Supply an OpenAI API key through your shell environment. Then enable model
mode and run the sample evaluation or a custom package:

```powershell
$env:BID_EXTRACTOR = "openai"
python demo.py --stdio --evaluate
python samples.py
python demo.py --stdio --package demo-data/held_out/package.json
```

This sends extracted PDF text to GPT-6.1 Terra through the Responses API.
Structured Outputs constrain the extraction schema. The server verifies
the cited block and verbatim excerpt before returning a finding. That
mechanical check proves the cited words exist. A human evaluation is
still needed to establish how often the model labels them correctly.
Model-mode accuracy, latency, and cost have not been measured in this
workspace because no API key was configured. The tools report elapsed
seconds, tokens, and estimated standard API cost using $1 per million
uncached input tokens and $5 per million output tokens. A hypothetical
20,000-input-token and 2,000-output-token package costs about $0.03.

The reader currently supports searchable PDFs and keeps line-level evidence.
OCR and complex multi-column table reconstruction require preprocessing.
The compliance engine covers explicit equality/minimum checks on voltage
and current values. Configuration evidence must identify a single matching
assembly per technical document. Mixed configurations, ambiguous values,
and unverified mandatory scope should go to review.

## Confidence and data

Confidence is an evidence rubric. 1.0 means the accepted documents support
a specific finding, including an explicit exclusion. 0.5 means evidence
is present but ambiguous. 0.0 means the necessary evidence was missing.
Human review is tracked separately from confidence. A known exclusion
can still require a buyer to request a price.

All generated bids, configurations, submittals, prices, and project
requirements are synthetic and visibly marked. The held-out package uses
different ratings, reversed quote row order, and a different winning bid.
Its revised version supplies the missing rating so the recommendation
changes. Expected decisions live in the evaluation client.

Public references for constructing realistic packages:

- [UFGS 26 23 00 Low Voltage Switchgear](https://www.wbdg.org/ffc/dod/unified-facilities-guide-specifications-ufgs/ufgs-26-23-00)
  is a reference for the kinds of requirements and submittals to include.
- [Eaton Magnum DS design guide](https://www.eaton.com/content/dam/eaton/products/design-guides---consultant-audience/eaton-rear-access-low-voltage-switchgear-design-guide-dg019004en.pdf)
  is a public source of product-family technical data. The generated
  fixture ratings come from the synthetic submittals. To evaluate an
  actual offer, supply its exact configuration and supporting submittal.
- [ALCE](https://arxiv.org/abs/2305.14627) informs citation evaluation.
  Review both evidence coverage and whether the source supports the
  specific conclusion.

## Run with a Gemini free-tier key and real PDFs

Create a key in [Google AI Studio](https://aistudio.google.com/apikey) for a
project on the Gemini API Free Tier. Use public or authorized non-confidential
documents. The free tier may use submitted document text to improve Google
products. This adapter uses `gemini-3.1-flash-lite` via generateContent with
structured JSON. Estimated USD in the report is the standard paid-rate
equivalent ($0.25 input and $1.50 output per million text tokens), while
eligible free-tier usage within quota is free.

```powershell
$key = Read-Host "Gemini API key" -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", $key).Password
Remove-Variable key
$env:BID_EXTRACTOR = "gemini"
python demo.py --stdio --case development
python demo.py --stdio --package real-project/package.json
```

Put searchable PDFs in `real-project` and edit its package manifest to match
their filenames. Use an issued project spec with selected requirements, a
quote with pricing and scope for each bid, and a configuration-specific
submittal for each quote. Public guide specs and catalogs are useful references.
A guide spec still needs project-specific selections, and a catalog may
describe multiple configurations without confirming the offered one. For a
mixed-data demo, label sample quotes explicitly and expect review when the
public documents cannot establish a requirement.

The Gemini adapter's request and citation handling were verified with a
mocked response. A live provider run requires your key and project's quota.

## Streamlit demo

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Choose **Sample package** and click **Review bids** to run the two MCP tools
using the offline sample parser by default. For the demo video, choose the
**Held-out** package, run the review, then enable **Include the revised
submittal with the missing rating** and run again. The recommendation switches from bid A to bid B.
Expand bid B to show the source PDF page, excerpt, and evidence score.

For public or approved non-confidential PDFs, set the Gemini environment
variables above before launching Streamlit, then choose **Upload project PDFs**.
The screen compares prices, displays findings and citations, and lets the
buyer download the source PDFs and structured JSON report. Uploaded files
are staged temporarily for the MCP subprocess. The current session keeps
the latest completed report and its source PDFs available for download.

Keep the MCP server and CLI demo in the submission so judges can test the
agent interface directly.

## Custom procurement website

From the repository root:

```powershell
python -m pip install -r requirements.txt
python -m uvicorn dashboard:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. The **Run sample package** button uses the
offline extractor. To use your own PDFs, upload the specification, quotes,
and technical submittals and enter a Gemini key or configure one in the
server environment. Both paths call the existing MCP tools in order and
open the Overview. Use Findings to expand an individual citation and
Overview to export the JSON report. PDF uploads are staged temporarily.
The website runs locally with the Python MCP subprocess.

The Streamlit fallback is available with `python -m streamlit run app.py`.

## Multi-page bid package

The fictional Meridian E-04 package is in `output/pdf/meridian-switchgear`.
The original manifest selects Bid A R0. The revised manifest selects R1
as the active quote. In both cases, use the separate scope PDF as a
commercial attachment and the assembly PDF as a technical submittal.
Do not upload the archived revision as a commercial attachment.

```powershell
$env:BID_EXTRACTOR = "sample"
python demo.py --stdio --package output/pdf/meridian-switchgear/original.json
python demo.py --stdio --package output/pdf/meridian-switchgear/revised.json
```

The structured fixture test checks layout-spanning citations, an excluded
service, a priced add-on, and a technical deviation. B is eligible in the
original run. A becomes the lowest eligible bid at INR 5,220,000 after
commissioning is priced at INR 320,000 in R1. C documents 65 kA against
the required 85 kA and is held out of the award recommendation.

In the custom dashboard, upload the currently effective revision in
Supplier quote, the scope PDF in Commercial attachments, and the assembly
PDF in Technical submittals. This upload route uses a configured live
model. The saved results in the package exercise the offline sample
parser and both MCP tools.
