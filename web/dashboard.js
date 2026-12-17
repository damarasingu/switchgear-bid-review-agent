const byId = id => document.getElementById(id);
const form = byId("review-form");
let report;
let busy = false;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function show(view) {
  document.querySelectorAll(".view").forEach(section => { section.hidden = section.id !== view; });
  document.querySelectorAll("nav button").forEach(button => {
    if (button.dataset.view === view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
}

document.querySelectorAll("nav button").forEach(button => {
  button.addEventListener("click", () => show(button.dataset.view));
});

function pdfInput(label, type, multiple = false) {
  const field = element("label", label);
  const input = element("input");
  input.type = "file";
  input.accept = ".pdf,application/pdf";
  input.multiple = multiple;
  input.required = !multiple;
  input.dataset.slot = type;
  field.append(input);
  return field;
}

function renumberBids() {
  const cards = [...byId("bid-inputs").children];
  cards.forEach((card, index) => {
    const bid = index + 1;
    card.querySelector("h3").textContent = "Bid " + bid;
    const remove = card.querySelector("button");
    remove.hidden = cards.length === 1;
    remove.setAttribute("aria-label", "Remove bid " + bid);
    card.querySelectorAll("input").forEach(input => { input.name = input.dataset.slot + "_" + bid; });
  });
  byId("add-bid").disabled = cards.length >= 6 || busy;
}

function addBid() {
  const card = element("article", undefined, "panel");
  const title = element("div", undefined, "bid-input-head");
  const remove = element("button", "Remove", "quiet");
  remove.type = "button";
  remove.addEventListener("click", () => { card.remove(); renumberBids(); });
  title.append(element("h3"), remove);
  const grid = element("div", undefined, "file-grid");
  grid.append(pdfInput("Supplier quote", "quote"), pdfInput("Technical submittals", "submittal", true),
    pdfInput("Commercial attachments", "commercial", true));
  card.append(title, grid);
  byId("bid-inputs").append(card);
  renumberBids();
}

byId("add-bid").addEventListener("click", addBid);
addBid();
addBid();

const labels = {
  included: "Included", verified: "Verified", priced_option: "Priced option",
  meets: "Meets requirement", deviates: "Deviation", needs_review: "Needs review",
};
const formatPrice = (value, currency) => value === null ? "Unresolved" :
  new Intl.NumberFormat("en-IN", {style: "currency", currency, maximumFractionDigits: 2}).format(value);

function statusBadge(status, label = labels[status] ?? status) {
  return element("span", label, "badge " + status);
}

function renderOverview() {
  const {recommendation, leveling, compliance} = report;
  const target = byId("overview-content");
  const decision = element("article", undefined, recommendation.bid_id ? "decision" : "decision hold");
  if (report.package_revision) decision.append(element("p", "Meridian · " + report.package_revision + " quote", "hint"));
  decision.append(element("h2", recommendation.bid_id ?
    "Recommend Bid " + recommendation.bid_id + " for award review" : "Hold award for review"),
    element("p", recommendation.reason));
  const cards = element("div", undefined, "cards");
  leveling.bids.forEach(bid => {
    const technical = compliance.bids.find(row => row.bid_id === bid.bid_id)?.findings ?? [];
    const pending = technical.filter(row => row.human_review_required);
    const rejects = technical.filter(row => row.status === "deviates");
    const card = element("article", undefined, "bid-card");
    const badge = rejects.length ? statusBadge("deviates", "Technical deviation") :
      pending.length || !technical.length ? statusBadge("needs_review", "Technical evidence needed") :
        statusBadge("meets", "Technical checks verified");
    card.append(element("h3", "Bid " + bid.bid_id), badge);
    const prices = element("dl");
    for (const [label, value] of [["Quoted", bid.quoted_price], ["Comparable", bid.comparable_price]]) {
      const line = element("div");
      line.append(element("dt", label), element("dd", formatPrice(value, bid.currency)));
      prices.append(line);
    }
    card.append(prices);
    const actions = [...bid.findings.filter(row => row.human_review_required), ...rejects].map(row => row.detail);
    if (pending.length) actions.push("Request a configuration-specific submittal covering " +
      pending.map(row => row.item).join(", ") + ".");
    if (actions.length) {
      const block = element("div", undefined, "actions");
      const list = element("ul");
      [...new Set(actions)].forEach(action => list.append(element("li", action)));
      block.append(element("strong", "Next steps"), list);
      card.append(block);
    }
    cards.append(card);
  });
  target.replaceChildren(decision, element("h2", "Supplier bids"), cards,
    element("p", leveling.metrics.model + " · " + report.elapsed_seconds.toFixed(1) + " s", "hint"));
}

function renderFindings() {
  const id = byId("finding-bid").value;
  const bid = report.leveling.bids.find(row => row.bid_id === id);
  const technical = report.compliance.bids.find(row => row.bid_id === id)?.findings ?? [];
  const target = byId("finding-content");
  target.replaceChildren(element("p", "Technical PDFs received: " + bid.technical_pdfs.length, "hint"));
  for (const [title, rows] of [["Commercial review", bid.findings], ["Technical compliance", technical]]) {
    target.append(element("h2", title));
    rows.forEach(row => {
      const details = element("details");
      const summary = element("summary", row.item[0].toUpperCase() + row.item.slice(1));
      summary.append(statusBadge(row.status));
      const body = element("div", undefined, "finding-body");
      body.append(element("p", row.detail), element("p", "Evidence score " + row.confidence.toFixed(1), "hint"));
      row.evidence.forEach(source => {
        const filename = source.document.split(/[\\/]/).at(-1);
        body.append(element("p", filename + " · PDF page " + source.page, "hint"),
          element("blockquote", source.excerpt));
      });
      details.append(summary, body);
      target.append(details);
    });
  }
}

byId("finding-bid").addEventListener("change", renderFindings);
byId("download").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type: "application/json"}));
  const link = element("a");
  link.href = url;
  link.download = report.package_revision ? "meridian-" + report.package_revision + "-review.json" : "switchgear-review.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

async function submit(url, body) {
  if (busy) return;
  busy = true;
  const status = byId("status");
  const controls = [...form.querySelectorAll("input, button"), byId("sample")];
  controls.forEach(control => { control.disabled = true; });
  form.setAttribute("aria-busy", "true");
  status.className = "";
  status.textContent = "Reviewing commercial scope and technical compliance…";
  status.hidden = false;
  try {
    const response = await fetch(url, {method: "POST", body});
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "The review could not complete.");
    report = result;
    byId("finding-bid").replaceChildren(...report.leveling.bids.map(bid => {
      const option = element("option", "Bid " + bid.bid_id);
      option.value = bid.bid_id;
      return option;
    }));
    byId("bid-filter").hidden = false;
    byId("download").hidden = false;
    renderOverview();
    renderFindings();
    status.hidden = true;
    show("overview");
  } catch (error) {
    status.className = "error";
    status.textContent = error instanceof TypeError ? "Cannot reach the local dashboard server. Start it on port 8765, then retry Review bids." : error.message;
    show("documents");
  } finally {
    busy = false;
    controls.forEach(control => { control.disabled = false; });
    renumberBids();
    form.removeAttribute("aria-busy");
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  const data = new FormData(form);
  data.set("count", byId("bid-inputs").children.length);
  submit("/api/review", data);
});
document.querySelectorAll("[data-revision]").forEach(button => {
  button.addEventListener("click", () => {
    const data = new FormData();
    data.set("gemini_key", form.elements.gemini_key.value);
    submit("/api/meridian/" + button.dataset.revision, data);
  });
});
byId("sample").addEventListener("click", () => submit("/api/sample"));
byId("overview-content").append(element("p", "Run a review from Documents to compare bids.", "hint"));
byId("finding-content").append(element("p", "Run a review from Documents to inspect findings.", "hint"));

