"""Location parsing: countries and work mode from location text (technical-design.md §7.1).

ATS location fields are free text ("San Jose, CA / Bellevue, WA", "Remote - Europe",
"Hong Kong, Hong Kong SAR; Singapore"). This module turns them into ISO 3166-1 alpha-2
country codes for filtering, and upgrades work_mode = unknown only on explicit signals:
- an extra location / office named "Remote ..." on the source posting
- a sentence in the JD about *this role* ("This role is remote", "This is a hybrid position")

Benefit lines such as "remote work reimbursement" or "remote-friendly culture" are not
signals. Pure functions only, shared by the loader and the backfill.
"""

from __future__ import annotations

import re
from typing import Any

from collectors.core.base import infer_work_mode

# ---------------------------------------------------------------------------
# Countries
# ---------------------------------------------------------------------------

# ISO code -> names and common aliases, lowercase.
COUNTRIES: dict[str, tuple[str, ...]] = {
    "US": ("united states", "united states of america", "usa", "us", "u.s", "u.s.a", "america"),
    "CA": ("canada",),
    "MX": ("mexico",),
    "BR": ("brazil", "brasil"),
    "AR": ("argentina",),
    "CL": ("chile",),
    "CO": ("colombia",),
    "PE": ("peru",),
    "UY": ("uruguay",),
    "CR": ("costa rica",),
    "KY": ("cayman islands",),
    "GB": ("united kingdom", "uk", "u.k", "great britain", "england", "scotland", "wales", "northern ireland"),
    "IE": ("ireland",),
    "FR": ("france",),
    "DE": ("germany", "deutschland"),
    "NL": ("netherlands", "the netherlands", "holland"),
    "BE": ("belgium",),
    "LU": ("luxembourg",),
    "CH": ("switzerland",),
    "AT": ("austria",),
    "ES": ("spain",),
    "PT": ("portugal",),
    "IT": ("italy",),
    "SE": ("sweden",),
    "NO": ("norway",),
    "DK": ("denmark",),
    "FI": ("finland",),
    "IS": ("iceland",),
    "PL": ("poland",),
    "CZ": ("czech republic", "czechia"),
    "SK": ("slovakia",),
    "HU": ("hungary",),
    "RO": ("romania",),
    "BG": ("bulgaria",),
    "GR": ("greece",),
    "CY": ("cyprus",),
    "MT": ("malta",),
    "RS": ("serbia",),
    "HR": ("croatia",),
    "SI": ("slovenia",),
    "UA": ("ukraine",),
    "LT": ("lithuania",),
    "LV": ("latvia",),
    "EE": ("estonia",),
    "GE": ("georgia",),
    "KZ": ("kazakhstan",),
    "AM": ("armenia",),
    "TR": ("turkey", "türkiye", "turkiye"),
    "IL": ("israel",),
    "AE": ("united arab emirates", "uae", "u.a.e"),
    "SA": ("saudi arabia", "ksa"),
    "QA": ("qatar",),
    "KW": ("kuwait",),
    "BH": ("bahrain",),
    "EG": ("egypt",),
    "ZA": ("south africa",),
    "NG": ("nigeria",),
    "KE": ("kenya",),
    "IN": ("india",),
    "PK": ("pakistan",),
    "BD": ("bangladesh",),
    "LK": ("sri lanka",),
    "SG": ("singapore",),
    "MY": ("malaysia",),
    "TH": ("thailand",),
    "VN": ("vietnam", "viet nam"),
    "ID": ("indonesia",),
    "PH": ("philippines",),
    "HK": ("hong kong", "hong kong sar", "hong kong s.a.r", "hksar"),
    "TW": ("taiwan",),
    "CN": ("china", "mainland china", "prc"),
    "JP": ("japan",),
    "KR": ("south korea", "korea", "republic of korea"),
    "AU": ("australia",),
    "NZ": ("new zealand",),
}

US_STATES = {
    "al": "alabama", "ak": "alaska", "az": "arizona", "ar": "arkansas", "ca": "california", "co": "colorado",
    "ct": "connecticut", "de": "delaware", "fl": "florida", "ga": "georgia", "hi": "hawaii", "id": "idaho",
    "il": "illinois", "in": "indiana", "ia": "iowa", "ks": "kansas", "ky": "kentucky", "la": "louisiana",
    "me": "maine", "md": "maryland", "ma": "massachusetts", "mi": "michigan", "mn": "minnesota",
    "ms": "mississippi", "mo": "missouri", "mt": "montana", "ne": "nebraska", "nv": "nevada",
    "nh": "new hampshire", "nj": "new jersey", "nm": "new mexico", "ny": "new york", "nc": "north carolina",
    "nd": "north dakota", "oh": "ohio", "ok": "oklahoma", "or": "oregon", "pa": "pennsylvania",
    "ri": "rhode island", "sc": "south carolina", "sd": "south dakota", "tn": "tennessee", "tx": "texas",
    "ut": "utah", "vt": "vermont", "va": "virginia", "wa": "washington", "wv": "west virginia",
    "wi": "wisconsin", "wy": "wyoming", "dc": "district of columbia",
}
CA_PROVINCES = {
    "on": "ontario", "qc": "quebec", "bc": "british columbia", "ab": "alberta", "mb": "manitoba",
    "sk": "saskatchewan", "ns": "nova scotia", "nb": "new brunswick", "nl": "newfoundland", "pe": "prince edward island",
}

# Cities and regions that commonly appear without a country. Lowercase -> ISO code.
CITIES: dict[str, str] = {
    # United States
    **{c: "US" for c in (
        "san francisco", "sf", "san francisco bay area", "bay area", "sf bay area", "silicon valley", "new york city",
        "nyc", "new york", "brooklyn", "manhattan", "los angeles", "seattle", "bellevue", "redmond", "boston",
        "cambridge, ma", "austin", "dallas", "houston", "denver", "boulder", "chicago", "atlanta", "miami",
        "washington", "washington dc", "washington d.c", "d.c", "arlington", "palo alto", "mountain view",
        "menlo park", "sunnyvale", "san jose", "santa clara", "redwood city", "san mateo", "cupertino", "oakland",
        "berkeley", "san diego", "irvine", "portland", "salt lake city", "phoenix", "philadelphia", "pittsburgh",
        "detroit", "minneapolis", "nashville", "raleigh", "durham", "charlotte", "columbus", "st. louis",
        "kansas city", "las vegas", "livingston", "princeton", "jersey city", "hoboken", "stamford", "new haven",
        "baltimore", "reston", "herndon", "mclean", "huntsville", "san antonio", "tampa", "orlando", "sacramento",
    )},
    # Latin America
    "mexico city": "MX", "guadalajara": "MX", "são paulo": "BR", "sao paulo": "BR", "rio de janeiro": "BR",
    "buenos aires": "AR", "santiago": "CL", "bogotá": "CO", "bogota": "CO", "medellín": "CO", "medellin": "CO",
    "lima": "PE", "montevideo": "UY",
    # Canada
    **{c: "CA" for c in ("toronto", "vancouver", "montreal", "montréal", "ottawa", "waterloo", "calgary", "edmonton")},
    # Europe
    **{c: "GB" for c in ("london", "manchester", "edinburgh", "cambridge, uk", "oxford", "bristol", "belfast", "glasgow")},
    **{c: "IE" for c in ("dublin", "cork")},
    **{c: "FR" for c in ("paris", "lyon", "marseille", "toulouse", "nice")},
    **{c: "DE" for c in ("berlin", "munich", "münchen", "hamburg", "frankfurt", "cologne", "köln", "stuttgart", "heidelberg", "tübingen")},
    **{c: "NL" for c in ("amsterdam", "rotterdam", "utrecht", "the hague", "eindhoven", "delft")},
    "brussels": "BE", "antwerp": "BE",
    "zurich": "CH", "zürich": "CH", "geneva": "CH", "zug": "CH", "lausanne": "CH", "basel": "CH",
    "vienna": "AT", "wien": "AT",
    "madrid": "ES", "barcelona": "ES", "valencia": "ES",
    "lisbon": "PT", "porto": "PT",
    "milan": "IT", "rome": "IT", "turin": "IT",
    "stockholm": "SE", "gothenburg": "SE", "oslo": "NO", "copenhagen": "DK", "helsinki": "FI",
    "warsaw": "PL", "krakow": "PL", "kraków": "PL", "wroclaw": "PL", "wrocław": "PL", "gdansk": "PL",
    "prague": "CZ", "budapest": "HU", "bucharest": "RO", "sofia": "BG", "athens": "GR", "limassol": "CY",
    "belgrade": "RS", "novi sad": "RS", "zagreb": "HR", "ljubljana": "SI", "kyiv": "UA", "kiev": "UA",
    "vilnius": "LT", "riga": "LV", "tallinn": "EE", "tbilisi": "GE", "yerevan": "AM", "istanbul": "TR",
    "luxembourg city": "LU", "valletta": "MT",
    # Middle East and Africa
    "tel aviv": "IL", "tel aviv-yafo": "IL", "jerusalem": "IL", "haifa": "IL", "herzliya": "IL",
    "kuwait city": "KW", "almaty": "KZ", "astana": "KZ",
    "dubai": "AE", "abu dhabi": "AE", "riyadh": "SA", "doha": "QA", "manama": "BH", "cairo": "EG",
    "cape town": "ZA", "johannesburg": "ZA", "lagos": "NG", "nairobi": "KE",
    # Asia Pacific
    "bengaluru": "IN", "bangalore": "IN", "mumbai": "IN", "new delhi": "IN", "delhi": "IN", "gurgaon": "IN",
    "gurugram": "IN", "hyderabad": "IN", "pune": "IN", "chennai": "IN", "noida": "IN",
    "kuala lumpur": "MY", "bangkok": "TH", "ho chi minh city": "VN", "hanoi": "VN", "jakarta": "ID",
    "manila": "PH", "taipei": "TW", "shanghai": "CN", "beijing": "CN", "shenzhen": "CN", "hangzhou": "CN",
    "tokyo": "JP", "osaka": "JP", "seoul": "KR", "sydney": "AU", "melbourne": "AU", "brisbane": "AU",
    "perth": "AU", "auckland": "NZ", "wellington": "NZ",
}

_ALIAS_TO_CODE: dict[str, str] = {alias: code for code, aliases in COUNTRIES.items() for alias in aliases}
_STATE_NAMES = {name: "US" for name in US_STATES.values()} | {name: "CA" for name in CA_PROVINCES.values()}
# Collector-provided codes (Lever `country`, Recruitee `country_code`) are already ISO alpha-2.
_KNOWN_CODES = set(COUNTRIES)

# Split one location string into separate places: "A; B", "A | B", "A / B", "A or B".
_PLACE_SPLIT = re.compile(r"\s*(?:;|\||/(?!\w\.)|&|\bor\b|\band\b|\n)\s*", re.IGNORECASE)
_PAREN = re.compile(r"[()\[\]]")
_PAREN_NOTE = re.compile(r"\([^)]*\)|\[[^\]]*\]")


def _country_of_place(place: str) -> str | None:
    """Country of one place like "San Jose, CA", "Munich", "Remote - United Kingdom"; None when unsure."""
    # "United States (US)", "San Francisco (Preferred)": try without the note first, then with its words.
    without_note = _PAREN_NOTE.sub(" ", place)
    if without_note.strip() and without_note != place:
        code = _country_of_words(without_note)
        if code:
            return code
    return _country_of_words(_PAREN.sub(", ", place))


def _country_of_words(place: str) -> str | None:
    text = place.strip().strip(".").lower()
    text = re.sub(r"\s+", " ", text)
    if not text:
        return None
    # "Remote - Europe", "US - Remote", "Remote (APAC)": drop the remote word and check what is left.
    text = re.sub(r"\b(remote|hybrid|on-?site|office|hq|headquarters)\b", ",", text)
    parts = [p.strip(" -–—:.") for p in text.split(",")]
    parts = [p for p in parts if p]
    if not parts:
        return None
    # The country, state or province is usually last: check right to left.
    for part in reversed(parts):
        # "Atlanta, Georgia" is the US state, "Tbilisi, Georgia" the country; alone it is ambiguous.
        if part == "georgia":
            if any(CITIES.get(p) == "GE" for p in parts):
                return "GE"
            if len(parts) == 1:
                return None
            return "US"
        if part in _ALIAS_TO_CODE:
            return _ALIAS_TO_CODE[part]
        if part in _STATE_NAMES:
            return _STATE_NAMES[part]
    # Two-letter state or province codes only count after a city ("Austin, TX"), never alone ("IN").
    if len(parts) >= 2:
        last = parts[-1]
        if last in US_STATES:
            return "US"
        if last in CA_PROVINCES:
            return "CA"
    whole = ", ".join(parts)
    for candidate in (whole, parts[0]):
        if candidate in CITIES:
            return CITIES[candidate]
    return None


def parse_countries(*locations: str | None, country_hint: str | None = None) -> list[str]:
    """ISO alpha-2 codes for every place mentioned, in order of first appearance, de-duplicated."""
    found: list[str] = []
    hint = (country_hint or "").strip().upper()
    if hint in _KNOWN_CODES:
        found.append(hint)
    for location in locations:
        if not location:
            continue
        for place in _PLACE_SPLIT.split(location):
            code = _country_of_place(place)
            if code and code not in found:
                found.append(code)
    return found


# ---------------------------------------------------------------------------
# Extra locations stored in the raw posting
# ---------------------------------------------------------------------------


def extra_locations(source: str, raw: dict[str, Any] | None) -> list[str]:
    """Secondary locations / office names the collector kept in `raw`, as plain strings."""
    if not isinstance(raw, dict):
        return []
    names: list[str] = []

    def add(value: Any) -> None:
        if isinstance(value, str) and value.strip():
            names.append(value.strip())

    if source == "greenhouse":
        for office in raw.get("offices") or []:
            if isinstance(office, dict):
                add(office.get("name"))
    elif source == "ashby":
        # Keep each place next to its country: a bare "Georgia" or "Cambridge" is ambiguous.
        for loc in [raw, *(raw.get("secondaryLocations") or [])]:
            if not isinstance(loc, dict):
                continue
            address = loc.get("address") if isinstance(loc.get("address"), dict) else {}
            postal = address.get("postalAddress") if isinstance(address.get("postalAddress"), dict) else {}
            name = loc.get("location") if isinstance(loc.get("location"), str) else None
            country = postal.get("addressCountry") if isinstance(postal.get("addressCountry"), str) else None
            if loc is raw:
                add(country)
            else:
                add(", ".join(p for p in (name, country) if p))
    elif source == "lever":
        for loc in (raw.get("categories") or {}).get("allLocations") or []:
            add(loc)
    elif source == "recruitee":
        for loc in raw.get("locations") or []:
            if isinstance(loc, dict):
                add(loc.get("name"))
                add(loc.get("country"))
    elif source == "workable":
        for loc in raw.get("locations") or []:
            if isinstance(loc, dict):
                add(", ".join(p for p in (loc.get("city"), loc.get("country")) if p))
    return names


# ---------------------------------------------------------------------------
# Work mode
# ---------------------------------------------------------------------------

_ROLE = r"(?:this|the)\s+(?:role|position|job|opportunity|team)"
_JD_REMOTE = re.compile(
    rf"{_ROLE}\s+(?:is|will be|can be)\s+(?:a\s+)?(?:fully\s+|100%\s+|primarily\s+)?remote\b"
    r"|this\s+is\s+an?\s+(?:fully\s+|100%\s+)?remote\s+(?:role|position|job|opportunity)"
    r"|\b(?:fully|100%)\s+remote\s+(?:role|position|job|opportunity)"
    r"|\bremote[- ]first\b"
    r"|\bwork\s+(?:fully\s+)?remotely\s+from\s+anywhere",
    re.IGNORECASE,
)
_JD_HYBRID = re.compile(
    rf"{_ROLE}\s+(?:is|will be)\s+(?:a\s+)?hybrid\b"
    r"|this\s+is\s+a\s+hybrid\s+(?:role|position|job)"
    r"|\bhybrid\s+(?:role|position|work(?:ing)?\s+(?:model|arrangement|schedule|policy)|schedule)\b"
    r"|\b[1-4]\s+days?\s+(?:a|per)\s+week\s+in\s+(?:the|our|an?)?\s*office",
    re.IGNORECASE,
)
_JD_ONSITE = re.compile(
    rf"{_ROLE}\s+(?:is|will be|requires being)\s+(?:a\s+)?(?:fully\s+|100%\s+)?(?:on-?site|in[- ]person|in[- ]office|office[- ]based)\b"
    r"|this\s+is\s+an?\s+(?:fully\s+)?(?:on-?site|in[- ]person|in[- ]office|office[- ]based)\s+(?:role|position|job)"
    r"|\b(?:5|five)\s+days\s+(?:a|per)\s+week\s+in\s+(?:the|our|an?)?\s*office"
    r"|\b(?:fully|100%)\s+(?:on-?site|in[- ]office|in[- ]person)\b",
    re.IGNORECASE,
)


def work_mode_from_text(text: str | None) -> str:
    """Work mode stated about this role in the JD; "unknown" when nothing explicit is said."""
    if not text:
        return "unknown"
    head = text[:8000]
    for mode, rx in (("remote", _JD_REMOTE), ("hybrid", _JD_HYBRID), ("onsite", _JD_ONSITE)):
        if rx.search(head):
            return mode
    return "unknown"


def refine_work_mode(work_mode: str, extras: list[str], text: str | None) -> str:
    """Upgrade an unknown work mode from extra locations, then from the JD; never overrides a known mode."""
    if work_mode != "unknown":
        return work_mode
    mode = infer_work_mode(*extras)
    if mode != "unknown":
        return mode
    return work_mode_from_text(text)
