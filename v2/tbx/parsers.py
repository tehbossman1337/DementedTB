"""Order-email parsing. One pure function, `parse(sender, subject, body, date)`, turns an email into a structured event or returns
why it couldn't. No database, no network — so it can be proven against a big corpus of sample emails (see tests/corpus.py).

This was the buggiest part of the old app. The rebuild keeps it honest in a few ways:
  - every retailer is a small declarative spec, not scattered special-casing;
  - status is chosen by one ordered rule list (most specific wins), so "shipped" can't be mistaken for "placed";
  - nothing becomes an order without an order number or tracking, which keeps newsletters and promos out;
  - the body is normalized (HTML stripped, entities decoded) before anything looks at it.
"""
import html as _html
import re
from email.utils import parsedate_to_datetime

# Forward-only progression. apply-time uses rank() so an order never moves backwards; the parser just reports what one email says.
STATUS_ORDER = ["placed", "shipped", "out_for_delivery", "delivered"]
# States that sit outside the line (informational or terminal); they don't advance the rank.
SIDE_STATES = {"delayed", "cancelled", "refunded", "returned"}


def rank(status):
    return STATUS_ORDER.index(status) if status in STATUS_ORDER else -1


# Ordered: the first rule that matches wins, so put the most specific/furthest-along first.
STATUS_RULES = [
    ("refunded", r"\b(refund(?:ed)?|been refunded|refund (?:is )?(?:issued|complete|processed)|money back)\b"),
    ("cancelled", r"\b(cancell?ed|cancellation|we(?:'ve| have) cancell?ed|order (?:was |has been )?cancell?ed|canceled!)\b"),
    ("returned", r"\b(return (?:received|processed|complete|accepted)|we(?:'ve| have) received your return)\b"),
    ("delivered", r"\b(delivered|was delivered|has been delivered|left (?:at|near|in) your|delivered to|your (?:package|order|item).{0,20}delivered)\b"),
    ("out_for_delivery", r"\b(out for delivery|arriving today|will be delivered today|on the (?:truck|way) (?:for delivery )?today|today by \d)\b"),
    ("delayed", r"\b(delay(?:ed)?|running late|is delayed|has been delayed|new (?:estimated )?delivery date|delivery (?:has been )?rescheduled|taking longer)\b"),
    ("shipped", r"\b(shipped|has shipped|have shipped|on (?:its|the) way|shipment|tracking number|track your package|label (?:has been )?created|package (?:is )?(?:on its way|arriving)|your order is on)\b"),
    ("placed", r"\b(order (?:confirmed|placed|received)|thank(?:s| you)[^.\n]{0,30}(?:order|purchase)|we(?:'ve| have) (?:received|got) your order|order confirmation|confirming your (?:order|purchase)|pre-?order (?:confirmed|received|placed)|your order is being prepared|payment (?:received|confirmed))\b"),
]
STATUS_RE = [(s, re.compile(p, re.I)) for s, p in STATUS_RULES]

MONEY = re.compile(r"\$\s?([\d,]+\.\d{2})")
TOTAL_KEYS = re.compile(r"\b(order total|grand total|total due|amount (?:charged|paid)|balance due|you paid|total)\b\s*[:\-]?\s*\$?\s?([\d,]+\.\d{2})", re.I)
_TOTAL_SPECIFICITY = {"order total": 3, "grand total": 3, "amount charged": 3, "amount paid": 3, "you paid": 3, "total due": 2, "balance due": 2, "total": 1}


class Retailer:
    def __init__(self, name, domains=(), markers=(), order_patterns=()):
        self.name = name
        self.domains = tuple(domains)
        self.markers = [re.compile(m, re.I) for m in markers]
        self.order_patterns = [re.compile(p, re.I) for p in order_patterns]


# The stores that matter for this workflow (Pokémon sealed product + general resale). Each is a tiny spec; add more freely.
RETAILERS = [
    Retailer("Target", ["target.com", "oe1.target.com", "oe.target.com", "targetnews.com"],
             [r"\btarget\b"], [r"order\s*#\s*(\d{10,})", r"order number[:\s#]+(\d{10,})"]),
    Retailer("Walmart", ["walmart.com", "email.walmart.com", "walmart.ca"],
             [r"\bwalmart\b"], [r"order\s*(?:number|#)[:\s#]*(\d{13,})", r"order\s*#\s*(\d{13,})"]),
    Retailer("Best Buy", ["bestbuy.com", "emailinfo.bestbuy.com", "bestbuyinfo.com"],
             [r"best ?buy"], [r"\b(BBY01-\d{10,})\b", r"order number[:\s#]+([0-9]{7,})"]),
    Retailer("Amazon", ["amazon.com", "amazon.ca", "marketplace.amazon.com"],
             [r"\bamazon\b"], [r"\b(\d{3}-\d{7}-\d{7})\b"]),
    Retailer("Pokémon Center", ["pokemoncenter.com", "pokemon.com"],
             [r"pok[eé]mon center"], [r"order\s*(?:number|#)[:\s#]*([A-Z]{0,3}\d{6,})", r"\b(US-\d{6,})\b"]),
    Retailer("GameStop", ["gamestop.com", "email.gamestop.com"],
             [r"game ?stop"], [r"order\s*(?:number|#)[:\s#]*(\d{7,})"]),
    Retailer("Apple", ["apple.com", "email.apple.com"],
             [r"\bapple store\b|\bapple\.com\b"], [r"\b(W\d{9,11})\b"]),
]

GENERIC_ORDER = re.compile(
    r"(?:order|confirmation|order\s*(?:number|no|#)|conf(?:irmation)?\s*(?:number|#))\s*[:#]?\s*([A-Z0-9][A-Z0-9][A-Z0-9\-]{3,})",
    re.I)

CARRIERS = {
    "UPS": {"domains": ["ups.com"], "markers": [r"\bUPS\b"], "tracking": [r"\b(1Z[0-9A-Z]{16})\b"]},
    "FedEx": {"domains": ["fedex.com"], "markers": [r"\bfedex\b"], "tracking": [r"\b(\d{12}|\d{15})\b"]},
    "USPS": {"domains": ["usps.com", "email.usps.com"], "markers": [r"\bUSPS\b|postal service"], "tracking": [r"\b(9[234]\d{18,24})\b"]},
    "DHL": {"domains": ["dhl.com"], "markers": [r"\bDHL\b"], "tracking": [r"\b(\d{10})\b"]},
}
UPS_RE = re.compile(r"\b(1Z[0-9A-Z]{16})\b")


# ---------------------------------------------------------------------------
def html_to_text(s):
    if not s or "<" not in s:
        return s or ""
    s = re.sub(r"(?is)<(script|style|head)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</(p|div|tr|td|li|h[1-6])>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = _html.unescape(s)
    return s


def normalize(subject, body):
    """One clean text blob (subject first, then de-HTMLed body) with tidy whitespace, for all the detectors to read."""
    text = (subject or "") + "\n" + html_to_text(body or "")
    text = text.replace("\u00a0", " ").replace("\u200c", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def detect_status(text):
    for status, rx in STATUS_RE:
        if rx.search(text):
            return status
    return None


def detect_retailer(sender, text):
    s = (sender or "").lower()
    for r in RETAILERS:
        if any(d in s for d in r.domains):
            return r
    # relayed / forwarded senders (e.g. Apple Hide My Email) lose the domain, so fall back to strong body markers
    head = text[:1200]
    for r in RETAILERS:
        if r.markers and any(m.search(head) for m in r.markers):
            return r
    return None


def extract_order_no(text, patterns):
    for rx in patterns:
        m = rx.search(text)
        if m:
            return m.group(1).strip().upper()
    m = GENERIC_ORDER.search(text)
    if m:
        cand = m.group(1).strip().upper()
        if not cand.isalpha() and len(cand) >= 5:  # must contain a digit and be long enough to be a real order id
            return cand
    return ""


def extract_total(text):
    best = None  # (specificity, amount)
    for m in TOTAL_KEYS.finditer(text):
        key = m.group(1).lower()
        spec = _TOTAL_SPECIFICITY.get(key, 1)
        amt = float(m.group(2).replace(",", ""))
        if best is None or spec > best[0] or (spec == best[0] and amt > best[1]):
            best = (spec, amt)
    return round(best[1], 2) if best else None


def detect_carrier(sender, text):
    s = (sender or "").lower()
    for name, spec in CARRIERS.items():
        if any(d in s for d in spec["domains"]):
            return name
    head = text[:1500]
    for name, spec in CARRIERS.items():
        if any(re.search(m, head, re.I) for m in spec["markers"]):
            return name
    return ""


def extract_tracking(text, carrier=""):
    m = UPS_RE.search(text)  # UPS numbers are unmistakable, grab them regardless of carrier hint
    if m:
        return m.group(1), "UPS"
    if carrier and carrier in CARRIERS:
        for pat in CARRIERS[carrier]["tracking"]:
            m = re.search(pat, text)
            if m:
                return m.group(1), carrier
    return "", carrier


def _when(date):
    try:
        return parsedate_to_datetime(date).replace(tzinfo=None).isoformat(timespec="seconds") if date else ""
    except (TypeError, ValueError):
        return ""


def _event(kind, **kw):
    ev = {"kind": kind, "retailer": "", "order_number": "", "status": "placed", "total": None,
          "tracking": "", "carrier": "", "items": [], "when": ""}
    ev.update(kw)
    return ev


def extract_items(text):
    """Best-effort line items: 'Name ... Qty 2 ... $19.99'. Conservative on purpose — missing an item is better than inventing one."""
    items = []
    for line in text.splitlines():
        line = line.strip()
        if len(line) < 4 or len(line) > 160:
            continue
        qty = re.search(r"\b(?:qty|quantity)\s*[:x]?\s*(\d{1,3})\b", line, re.I)
        price = MONEY.search(line)
        if not (qty or price):
            continue
        name = re.sub(r"\b(?:qty|quantity)\s*[:x]?\s*\d{1,3}\b", "", line, flags=re.I)
        name = MONEY.sub("", name)
        name = re.sub(r"\b(?:x\s*\d{1,3})\b", "", name)
        name = name.strip(" -\u2022\t|:")
        if len(name) < 3 or re.fullmatch(r"[\W\d]+", name) or re.search(r"\b(sub)?total|tax|shipping|discount|order|tracking\b", name, re.I):
            continue
        items.append({"name": name[:120], "qty": int(qty.group(1)) if qty else 1,
                      "price": float(price.group(1).replace(",", "")) if price else None})
    # de-duplicate identical names, keep first
    seen, out = set(), []
    for it in items:
        k = it["name"].lower()
        if k not in seen:
            seen.add(k)
            out.append(it)
    return out[:40]


def parse(sender, subject, body, date=None):
    """Return (event, reason). event is None when this isn't an order email; reason explains why (handy in logs/tests)."""
    text = normalize(subject, body)
    if not text:
        return None, "empty"
    when = _when(date)
    retailer = detect_retailer(sender, text)
    status = detect_status(text)

    if retailer:
        order_no = extract_order_no(text, retailer.order_patterns)
        tracking, carrier = extract_tracking(text, detect_carrier(sender, text))
        if not order_no and not tracking:
            return None, "retailer but no order number or tracking"
        return _event("retailer", retailer=retailer.name, order_number=order_no, status=status or "placed",
                      total=extract_total(text), tracking=tracking, carrier=carrier,
                      items=extract_items(text), when=when), "ok"

    carrier = detect_carrier(sender, text)
    if carrier:
        tracking, carrier = extract_tracking(text, carrier)
        if not tracking:
            return None, "carrier email but no tracking number"
        return _event("carrier", carrier=carrier, tracking=tracking, status=status or "shipped", when=when), "ok"

    # universal: Shopify / unknown stores that still clearly confirm an order
    if status and (re.search(r"\border\s*#?\s*([A-Z]{0,4}\d{3,})\b", subject or "", re.I) or re.search(r"shopify|order confirmation", text, re.I)):
        m = re.search(r"\border\s*#?\s*([A-Z]{0,4}\d{3,})\b", text, re.I)
        if m:
            store = re.sub(r"<[^>]+>|\".*", "", (sender or "").split("<")[0]).strip() or "Unknown store"
            return _event("universal", retailer=store[:60], order_number=m.group(1).upper(), status=status,
                          total=extract_total(text), items=extract_items(text), when=when), "ok"

    return None, "not an order email"
