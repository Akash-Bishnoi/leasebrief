// The only state used for display, clipboard and downloads is the category report.
const byId = id => document.getElementById(id);
const input = byId("capture");
const fileInput = byId("file");
const adapters = byId("adapters");
const views = document.querySelectorAll("[data-view]");
const lead = byId("lead");
const note = byId("input-note").querySelector("span");
const instructions = lead.textContent;
const privacyNote = note.textContent;
const encoder = new TextEncoder();
let allReports = [];
let reports = [];
let view = "review";
let isExample = false;
let inputRevision = 0;
let messageTimer;

function notify(message) {
  clearTimeout(messageTimer);
  byId("announce").textContent = message;
  messageTimer = setTimeout(() => { byId("announce").textContent = ""; }, 3000);
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function icon(id) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#i-" + id);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}

function adapterCard(item) {
  const card = element("article", "record");
  const header = element("div", "record-header");
  const media = item.media === "disconnected" ? " (disconnected)" : "";
  const title = element("h3", "record-title", "Adapter " + item.adapter + media);
  title.prepend(icon("adapter"));
  header.append(title, element("small", "", "DHCP " + item.dhcp));
  card.append(header);
  const fields = element("dl");
  for (const [name, key] of [["IPv4", "ipv4"], ["IPv6", "ipv6"], ["Gateway", "gateway"], ["DNS", "dns"]]) {
    const pair = element("div");
    const value = item[key].join(", ");
    pair.append(element("dt", "", name), element("dd", "", value[0].toUpperCase() + value.slice(1)));
    fields.append(pair);
  }
  card.append(fields);
  for (const check of item.checks) {
    const message = element("p", "hint", config.hints[check]);
    message.prepend(icon("hint"));
    card.append(message);
  }
  return card;
}

function exported() {
  return view === "json" ? JSON.stringify(reports, null, 2) : asText(reports);
}

function showView(next) {
  view = next;
  const active = reports.length > 0;
  for (const button of views) {
    button.setAttribute("aria-pressed", String(view === button.dataset.view));
  }
  byId("view-switch").hidden = !active;
  byId("sample-tag").hidden = !active || !isExample;
  byId("output-actions").hidden = !active;
  byId("waiting").hidden = active;
  byId("overview").hidden = !active || view !== "review";
  byId("raw-report").hidden = !active || view === "review";
  byId("raw-report").textContent = active && view !== "review" ? exported() : "";
  byId("raw-report").scrollTop = 0;
  const noun = view === "json" ? "JSON" : "text";
  byId("copy-report").querySelector("span").textContent = "Copy " + noun;
  byId("save").querySelector("span").textContent = "Save " + noun;
}

function setReports(next, demo = false) {
  allReports = next;
  isExample = demo;
  adapters.replaceChildren();
  adapters.hidden = next.length <= 1;
  if (!adapters.hidden) {
    const options = document.createDocumentFragment();
    options.append(new Option("All " + next.length + " adapters", "all"));
    for (const item of next) {
      options.append(new Option("Adapter " + item.adapter, String(item.adapter)));
    }
    adapters.append(options);
    adapters.value = "all";
  }
  selectReports("review");
}

function selectReports(nextView) {
  const selection = adapters.value;
  reports = adapters.hidden || selection === "all"
    ? allReports : allReports.filter(item => String(item.adapter) === selection);
  const overview = byId("overview");
  overview.replaceChildren();
  overview.classList.toggle("compact", reports.length <= 3);
  // Large captures can still be reviewed and exported in full via Text or JSON.
  if (reports.length > 50) {
    overview.append(element("p", "hint", "Showing 50 of " + reports.length +
      " adapters. Text and JSON include all adapters."));
  }
  overview.append(...reports.slice(0, 50).map(adapterCard));
  overview.scrollTop = 0;
  showView(nextView);
}

adapters.addEventListener("change", () => selectReports(view));

function updateInput() {
  const hasText = input.value.trim().length > 0;
  const bytes = encoder.encode(input.value).length;
  const demo = input.readOnly;
  byId("summarize").disabled = !hasText || demo;
  byId("summarize").hidden = demo;
  byId("try-own").hidden = !demo;
  byId("erase").hidden = !bytes || demo;
  byId("input-size").textContent = bytes ? Math.ceil(bytes / 1024) + " KiB" : "Up to 1 MiB";
  byId("preview").hidden = hasText;
  byId("example").hidden = hasText;
  lead.textContent = demo ? "This fictional capture shows three network adapters." : instructions;
  note.textContent = demo ? "This example is read-only. Use your own capture to start fresh." : privacyNote;
  byId("waiting-title").textContent = hasText
    ? "Ready to create your summary" : "Your summary will appear here";
}

function reset(focus = true) {
  inputRevision++;
  fileInput.value = "";
  input.readOnly = false;
  input.value = "";
  byId("entry").hidden = false;
  byId("cleared").hidden = true;
  byId("error").hidden = true;
  byId("announce").textContent = "";
  setReports([]);
  updateInput();
  if (focus) input.focus();
}

function showError(reason) {
  reset();
  const warning = byId("error");
  warning.textContent = reason === "large"
    ? "This capture exceeds 1 MiB. Use one smaller capture."
    : reason === "file"
    ? "This file could not be opened. Choose a plain text file or paste the output."
    : "No supported adapter fields found. Use English ipconfig /all output and keep the indentation.";
  warning.hidden = false;
}

function processCapture(text, fromFile = false) {
  let next;
  try {
    // Files are bounded by their original byte length before decoding.
    if (!fromFile && encoder.encode(text).length > config.limit) throw new Error("large");
    next = summarize(text);
  } catch (error) {
    showError(error.message);
    return;
  }
  reset(false);
  byId("entry").hidden = true;
  byId("cleared").hidden = false;
  setReports(next, text.trim() === config.example.trim());
  byId("result-title").focus({preventScroll: true});
  const block = matchMedia("(max-width: 810px)").matches ? "start" : "nearest";
  byId("result-title").closest("section").scrollIntoView({block});
}

function loadExample() {
  reset(false);
  input.readOnly = true;
  input.value = config.example;
  updateInput();
  setReports(summarize(config.example), true);
  byId("result-title").focus({preventScroll: true});
  if (matchMedia("(max-width: 810px)").matches) {
    byId("result-title").closest("section").scrollIntoView({block: "start"});
  }
}

input.addEventListener("input", () => {
  inputRevision++;
  if (input.value.length > config.limit || encoder.encode(input.value).length > config.limit) {
    showError("large");
    return;
  }
  byId("error").hidden = true;
  if (reports.length) setReports([]);
  updateInput();
});
input.addEventListener("keydown", event => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter" && !byId("summarize").disabled) {
    event.preventDefault();
    processCapture(input.value);
  }
});
byId("summarize").addEventListener("click", () => processCapture(input.value));
byId("erase").addEventListener("click", () => reset());
byId("new").addEventListener("click", () => reset());
byId("try-own").addEventListener("click", () => reset());
byId("example").addEventListener("click", loadExample);
byId("preview").addEventListener("click", loadExample);
byId("open-file").addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", async () => {
  const file = fileInput.files[0];
  if (!file) return;
  reset(false);
  const revision = inputRevision;
  if (file.size > config.limit) {
    showError("large");
    return;
  }
  try {
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (revision === inputRevision) processCapture(decodeCapture(bytes), true);
  } catch {
    if (revision === inputRevision) showError("file");
  }
});

for (const button of views) {
  button.addEventListener("click", () => showView(button.dataset.view));
}

async function copy(text, command) {
  try {
    await navigator.clipboard.writeText(text);
    notify(command ? "Command copied." : "Report copied.");
  } catch {
    // Local files can have clipboard access disabled. Let the user copy manually.
    const range = document.createRange();
    if (!command) showView(view === "json" ? "json" : "text");
    range.selectNodeContents(command ? document.querySelector(".command code") : byId("raw-report"));
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    notify("Text selected. Use your browser’s Copy command.");
  }
}

byId("copy-command").addEventListener("click", () => copy("ipconfig /all", true));
byId("copy-report").addEventListener("click", () => copy(exported(), false));
byId("save").addEventListener("click", () => {
  const json = view === "json";
  const file = new Blob([exported() + "\n"], {type: json ? "application/json" : "text/plain;charset=utf-8"});
  const link = document.createElement("a");
  link.download = (isExample ? "leasebrief-example" : "leasebrief") + (json ? ".json" : ".txt");
  link.href = URL.createObjectURL(file);
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});

const dialog = byId("details");
function showHelp(privacy) {
  byId("instructions").hidden = privacy;
  byId("help-title").textContent = privacy ? "Privacy & limits" : "Using Leasebrief";
  byId("privacy-title").hidden = privacy;
  dialog.showModal();
  dialog.scrollTop = 0;
}

byId("help").addEventListener("click", () => showHelp(false));
byId("privacy").addEventListener("click", () => showHelp(true));
byId("close").addEventListener("click", () => dialog.close());
window.addEventListener("pagehide", () => reset(false));
reset(false);
