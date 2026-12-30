// Keep the browser's output schema aligned with summarize() in leasebrief.py.
// The build supplies field names, messages and the example from the Python project.
function parseAddress(literal) {
  if (!literal.includes(":")) {
    const parts = literal.split(".", 5);
    if (parts.length !== 4 || parts.some(p => !/^(?:0|[1-9]\d{0,2})$/.test(p) || Number(p) > 255)) {
      return null;
    }
    let kind = "non-link-local";
    if (literal === "0.0.0.0") kind = "unspecified";
    else if (parts[0] === "127") kind = "loopback";
    else if (parts[0] === "169" && parts[1] === "254") kind = "link-local";
    return { family: "IPv4", kind };
  }

  const [host, zone, extra] = literal.split("%", 3);
  if (extra !== undefined || zone === "" || literal.includes("/") || !/^[a-fA-F0-9:.]+$/.test(host)) {
    return null;
  }
  // The built-in URL parser canonicalizes IPv6 without making a request.
  let canonical;
  try {
    canonical = new URL("http://[" + host + "]/").hostname.slice(1, -1);
  } catch {
    return null;
  }
  let kind = "non-link-local";
  if (canonical === "::") kind = "unspecified";
  else if (canonical === "::1") kind = "loopback";
  else if (/^fe[89ab][0-9a-f]:/.test(canonical)) kind = "link-local";
  else if (canonical === "::ffff:0:0") kind = "unspecified";
  else if (/^::ffff:7f[0-9a-f]{2}:/.test(canonical)) kind = "loopback";
  else if (canonical.startsWith("::ffff:a9fe:")) kind = "link-local";
  return { family: "IPv6", kind };
}

const addressFields = ["ipv4", "ipv6", "gateway", "dns"];

function newAdapter() {
  return {
    media: "unknown", dhcp: "unknown", seen: new Set(),
    ipv4: new Set(), ipv6: new Set(), gateway: new Set(), dns: new Set(),
  };
}

function observe(adapter, key, value) {
  adapter.seen.add(key);
  if (key === "dhcp") {
    const lowered = value.toLowerCase();
    adapter.dhcp = Object.hasOwn(config.dhcp, lowered) ? config.dhcp[lowered] : "unknown";
    return;
  }
  if (key === "media") {
    adapter.media = value.toLowerCase() === "media disconnected" ? "disconnected" : "unknown";
    return;
  }
  if (!value) return;
  const [literal, status = ""] = value.split("(", 2);
  const address = parseAddress(literal.trim());
  if (!address) {
    adapter[key].add("unparsed");
  } else if (key === "dns" || key === "gateway") {
    adapter[key].add(address.family);
  } else if (address.family.toLowerCase() !== key) {
    adapter[key].add("unparsed");
  } else {
    const suffix = status.toLowerCase();
    const state = config.addressStates.find(name => suffix.startsWith(name + ")"));
    adapter[key].add(state || address.kind);
  }
}

function report(adapter, index) {
  const result = { adapter: index + 1, media: adapter.media, dhcp: adapter.dhcp };
  for (const key of addressFields) {
    result[key] = adapter[key].size
      ? [...adapter[key]].sort()
      : [adapter.seen.has(key) ? "empty" : "unlisted"];
  }
  result.checks = [];
  const hasKind = kind => adapter.ipv4.has(kind) || adapter.ipv6.has(kind);
  if (result.media === "disconnected") {
    result.checks.push("check_link");
  } else {
    result.checks.push(...config.addressStates.filter(hasKind));
    if (result.dhcp === "enabled" && result.ipv4.length === 1 && result.ipv4[0] === "link-local") {
      result.checks.push("check_lease");
    }
    if (result.gateway[0] === "empty" && hasKind("non-link-local")) {
      result.checks.push("check_gateway");
    }
  }
  return result;
}

function fieldLabel(prefix) {
  // Strip dotted padding from the right in one pass even for long input lines.
  let end = prefix.length;
  while (end && ". \t".includes(prefix[end - 1])) end--;
  return prefix.slice(0, end).toLowerCase();
}

function summarize(text) {
  const adapters = [];
  let current = null;
  let headerIndent = 0;
  let continuation = null;
  for (const line of text.split(/\r\n|[\n\r\v\f\x1c-\x1e\u0085\u2028\u2029]/u)) {
    const trimmed = line.trim();
    if (!trimmed) {
      continuation = null;
      continue;
    }
    const indent = line.length - line.trimStart().length;
    const colon = trimmed.indexOf(":");
    const prefix = colon < 0 ? "" : trimmed.slice(0, colon);
    if (trimmed.endsWith(":") && /\badapter[ \t]+[^ \t]/i.test(prefix)) {
      current = newAdapter();
      headerIndent = indent;
      adapters.push(current);
      continuation = null;
      continue;
    }
    if (!current) continue;
    if (indent <= headerIndent) {
      current = null;
      continuation = null;
      continue;
    }
    const label = fieldLabel(prefix);
    if (Object.hasOwn(config.labels, label)) {
      const key = config.labels[label];
      observe(current, key, trimmed.slice(colon + 1).trim());
      continuation = key === "dns" || key === "gateway" ? key : null;
    } else if (continuation && /^[0-9a-fA-F:.]+(?:%\d+)?$/.test(trimmed.split("(", 1)[0].trimEnd())) {
      observe(current, continuation, trimmed);
    } else {
      continuation = null;
    }
  }
  if (!adapters.some(item => item.seen.size)) throw new Error("unsupported");
  return adapters.map(report);
}

function asText(reports) {
  return reports.map(item => {
    const media = item.media === "disconnected" ? " (disconnected)" : "";
    return [
      "Adapter " + item.adapter + media + " | DHCP " + item.dhcp,
      "  IPv4     " + item.ipv4.join(", "),
      "  IPv6     " + item.ipv6.join(", "),
      "  Gateway  " + item.gateway.join(", "),
      "  DNS      " + item.dns.join(", "),
      ...item.checks.map(key => "  - " + config.hints[key]),
    ].join("\n");
  }).join("\n\n");
}

function decodeCapture(bytes) {
  if (bytes.length > config.limit) throw new Error("large");
  const encoding = bytes[0] === 255 && bytes[1] === 254 ? "utf-16le"
    : bytes[0] === 254 && bytes[1] === 255 ? "utf-16be" : "utf-8";
  return new TextDecoder(encoding).decode(bytes);
}
