"""Country parsing and work-mode refinement (pipelines/geo.py)."""

import pytest

from pipelines.enrich import enrich
from pipelines.geo import extra_locations, parse_countries, refine_work_mode, work_mode_from_text


@pytest.mark.parametrize(
    "location, expected",
    [
        ("San Jose, CA / Bellevue, WA", ["US"]),
        ("San Francisco, CA | New York City, NY | Seattle, WA", ["US"]),
        ("Hong Kong, Hong Kong SAR; Singapore, Singapore", ["HK", "SG"]),
        ("Hong Kong; Singapore; Taiwan", ["HK", "SG", "TW"]),
        ("Abu Dhabi, UAE; Kuala Lumpur, Malaysia", ["AE", "MY"]),
        ("London OR Brussels", ["GB", "BE"]),
        ("Munich", ["DE"]),
        ("Bengaluru, Karnataka, India", ["IN"]),
        ("Toronto, Ontario, Canada", ["CA"]),
        ("Washington, D.C. - Remote", ["US"]),
        ("Remote - United Kingdom", ["GB"]),
        ("US - Remote - California", ["US"]),
        ("U.S.", ["US"]),
        ("Cambridge, MA", ["US"]),
        ("Cambridge, UK", ["GB"]),
        ("United States (US)", ["US"]),
        ("San Francisco (Preferred)", ["US"]),
        ("Remote (United Kingdom)", ["GB"]),
        ("United States and Canada", ["US", "CA"]),
        ("Mexico City, MX", ["MX"]),
        # Regions and placeholders name no country.
        ("Remote - Europe", []),
        ("Remote (APAC)", []),
        ("Remote", []),
        ("Headquarters", []),
        (None, []),
    ],
)
def test_parse_countries(location, expected):
    assert parse_countries(location) == expected


def test_two_letter_codes_need_a_city_and_georgia_is_disambiguated():
    assert parse_countries("IN") == []  # not Indiana, not India
    assert parse_countries("Indianapolis, IN") == ["US"]
    assert parse_countries("Atlanta, Georgia") == ["US"]
    assert parse_countries("Tbilisi, Georgia") == ["GE"]
    assert parse_countries("Georgia, Tbilisi") == ["GE"]
    assert parse_countries("Georgia") == []
    assert parse_countries("Georgia", country_hint="GE") == ["GE"]


def test_country_hint_comes_first_and_unknown_hints_are_ignored():
    assert parse_countries("Paris, France", country_hint="us") == ["US", "FR"]
    assert parse_countries("Paris, France", country_hint="Narnia") == ["FR"]


def test_extra_locations_per_source():
    assert extra_locations("greenhouse", {"offices": [{"name": "San Francisco"}, {"name": "Remote - California"}, {}]}) == [
        "San Francisco",
        "Remote - California",
    ]
    ashby = {
        "address": {"postalAddress": {"addressCountry": "United States"}},
        "secondaryLocations": [
            {"location": "Georgia", "address": {"postalAddress": {"addressCountry": "United States"}}},
            {"location": "Remote"},
        ],
    }
    assert extra_locations("ashby", ashby) == ["United States", "Georgia, United States", "Remote"]
    assert extra_locations("lever", {"categories": {"allLocations": ["Berlin", "Remote"]}}) == ["Berlin", "Remote"]
    assert extra_locations("workable", {"locations": [{"city": "Paris", "country": "France"}]}) == ["Paris, France"]
    assert extra_locations("recruitee", {"locations": [{"name": "Georgia, Tbilisi", "country": "Georgia"}]}) == [
        "Georgia, Tbilisi",
        "Georgia",
    ]
    assert extra_locations("greenhouse", None) == []
    assert extra_locations("greenhouse", {"offices": "broken"}) == []


@pytest.mark.parametrize(
    "text, expected",
    [
        ("This role is remote, based out of North America.", "remote"),
        ("This is a remote position based in the United States with periodic travel.", "remote"),
        ("Remote-first, work-from-home arrangement", "remote"),
        ("We love our Hybrid working model, combining onsite collaboration and remote work.", "hybrid"),
        ("You will join us 3 days per week in our office.", "hybrid"),
        ("This position is fully on-site in Austin.", "onsite"),
        ("We work together 5 days a week in the office.", "onsite"),
        # Benefits and unrelated uses of the word are not statements about the role.
        ("Remote work reimbursement: up to $85/month for mobile and internet.", "unknown"),
        ("A remote-friendly culture (with a San Francisco HQ).", "unknown"),
        ("Experience with remote troubleshooting of clusters and remote team management.", "unknown"),
        ("We offer a Hybrid/Remote working policy.", "unknown"),
        (None, "unknown"),
    ],
)
def test_work_mode_from_text(text, expected):
    assert work_mode_from_text(text) == expected


def test_refine_work_mode_only_upgrades_unknown():
    assert refine_work_mode("unknown", ["San Francisco", "Remote - California"], None) == "remote"
    assert refine_work_mode("unknown", ["San Francisco"], "This role is remote.") == "remote"
    assert refine_work_mode("unknown", ["San Francisco"], "Great benefits.") == "unknown"
    assert refine_work_mode("onsite", ["Remote"], "This role is remote.") == "onsite"


def test_enrich_uses_raw_locations_for_work_mode_countries_and_scope():
    raw = {"offices": [{"name": "San Francisco"}, {"name": "Remote - United States"}]}
    e = enrich("Engineer", "<p>Build.</p>", None, "San Francisco, CA", "unknown", "greenhouse", raw)

    assert e.work_mode == "remote"
    assert e.countries == ["US"]
    assert e.remote_scope == "仅限美国"


def test_enrich_without_source_keeps_collector_work_mode():
    e = enrich("Engineer", None, None, "London", "unknown")
    assert (e.work_mode, e.countries, e.remote_scope) == ("unknown", ["GB"], None)
