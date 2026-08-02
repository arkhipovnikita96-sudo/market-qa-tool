"""
qa_rules.py — shared checks for market landing pages.
Operates on raw HTML text, so it works the same whether the HTML
came from a local file or a live URL fetch.
"""

import re

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
    "januar": 1, "februar": 2, "märz": 3, "mär": 3, "april_de": 4,
    "mai": 5, "juni": 6, "juli": 7, "august_de": 8,
    "september_de": 9, "oktober": 10, "okt": 10, "november_de": 11,
    "dezember": 12, "dez": 12,
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4,
    "mai_fr": 5, "juin": 6, "juillet": 7, "août": 8, "aout": 8,
    "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}
MONTH_ALTS = sorted(set(MONTHS.keys()), key=len, reverse=True)
MONTH_RE = "|".join(re.escape(m) for m in MONTH_ALTS)

DATE_PATTERNS = [
    re.compile(r"\b(\d{1,2})\.?\s*(" + MONTH_RE + r")\.?,?\s*(\d{4})\b", re.IGNORECASE),
    re.compile(r"\b(" + MONTH_RE + r")\.?\s+(\d{1,2}),?\s*(\d{4})\b", re.IGNORECASE),
]

PRICE_TOKEN_RE = re.compile(r"(\$|€|£|AED|PLN|zł)\s?[\d][\d.,]*")
PLACEHOLDER_RE = re.compile(r"\{\{.*?\}\}")
HREF_RE = re.compile(r'href="([^"]*)"')
LANG_RE = re.compile(r'<html[^>]*\blang="([^"]+)"', re.IGNORECASE)


def norm_month(token):
    t = token.lower()
    for suffix in ("_de", "_fr"):
        if t.endswith(suffix):
            t = t[: -len(suffix)]
    return MONTHS.get(t) or MONTHS.get(token.lower())


def extract_dates(text):
    found = []
    for pat in DATE_PATTERNS:
        for m in pat.finditer(text):
            g = m.groups()
            if g[0].isdigit():
                day, month_tok, year = g
            else:
                month_tok, day, year = g
            month = norm_month(month_tok)
            if month:
                found.append((int(year), month, int(day), m.group(0).strip()))
    return found


def check_html(html, market, cfg):
    """Run all rule checks against an HTML string. Returns list of issue dicts."""
    issues = []
    text = re.sub(r"<[^>]+>", " ", html)

    # 1. Currency mismatch
    allowed = set(cfg["currency_symbols"])
    seen_symbols = {m.group(1) for m in PRICE_TOKEN_RE.finditer(html)}
    bad_symbols = seen_symbols - allowed
    if bad_symbols:
        issues.append({
            "type": "currency_mismatch", "severity": "high",
            "detail": f"Found currency symbol(s) {sorted(bad_symbols)} not expected for market "
                      f"'{market}' (expected only {sorted(allowed)})."
        })

    # 2. Unreplaced placeholders
    placeholders = PLACEHOLDER_RE.findall(html)
    if placeholders:
        issues.append({
            "type": "unreplaced_placeholder", "severity": "high",
            "detail": f"Unreplaced template placeholder(s) found: {placeholders}"
        })

    # 3. Date inconsistency / wrong year
    dates = extract_dates(text)
    distinct = sorted(set((y, mo, d) for y, mo, d, _ in dates))
    if len(distinct) > 1:
        issues.append({
            "type": "date_inconsistency", "severity": "high",
            "detail": f"Multiple different dates found on the same page: "
                      f"{[f'{y}-{mo:02d}-{d:02d}' for y, mo, d in distinct]} "
                      f"(raw matches: {[d[3] for d in dates]})"
        })
    off_year = [d for d in distinct if d[0] != cfg["campaign_year"]]
    if off_year:
        issues.append({
            "type": "unexpected_year", "severity": "high",
            "detail": f"Date(s) with year != {cfg['campaign_year']}: "
                      f"{[f'{y}-{mo:02d}-{d:02d}' for y, mo, d in off_year]}"
        })

    # 4. Suspicious / likely-broken links
    for href in HREF_RE.findall(html):
        if href.strip() in ("", "#"):
            issues.append({"type": "broken_link", "severity": "medium",
                            "detail": f'Empty or placeholder href: "{href}"'})
        elif re.search(r"-404\b|/404\b", href):
            issues.append({"type": "broken_link", "severity": "high",
                            "detail": f'Link looks broken/placeholder: "{href}"'})

    # 5. <html lang> mismatch
    lang_match = LANG_RE.search(html)
    if lang_match:
        lang_val = lang_match.group(1).lower()
        if not lang_val.startswith(cfg["expected_lang_prefix"]):
            issues.append({
                "type": "lang_attribute_mismatch", "severity": "medium",
                "detail": f'<html lang="{lang_match.group(1)}"> does not match expected '
                          f'prefix "{cfg["expected_lang_prefix"]}" for market "{market}".'
            })
    else:
        issues.append({"type": "lang_attribute_missing", "severity": "low",
                        "detail": "No <html lang=...> attribute found."})

    # 6. Promo code consistency
    code = cfg["promo_code"]
    if code not in html:
        issues.append({"type": "promo_code_missing", "severity": "high",
                        "detail": f'Expected promo code "{code}" not found anywhere on the page.'})

    return issues
