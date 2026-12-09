"""Personio XML feed and Teamtailor RSS collectors."""

import httpx
import pytest
import respx

from collectors.ats.personio import PersonioCollector, feed_host
from collectors.ats.teamtailor import FEED_URL, TeamtailorCollector
from collectors.core.base import SourceConfig
from collectors.core.http_client import HttpClient
from collectors.core.xmlfeed import parse_xml

PERSONIO_XML = """<?xml version="1.0" encoding="UTF-8"?>
<workzag-jobs>
<position>
    <id>2001608</id>
    <office>Remote</office>
    <additionalOffices><office>Portugal (Remote)</office></additionalOffices>
    <department>Gnosis Pay</department>
    <recruitingCategory>Contractor</recruitingCategory>
    <name>Senior DevOps Engineer (Remote from Europe)</name>
    <jobDescriptions>
        <jobDescription><name>What you will do</name><value><![CDATA[<p>Run <b>Kubernetes</b>.</p>]]></value></jobDescription>
        <jobDescription><name>Who you are</name><value><![CDATA[<ul><li>Terraform</li></ul>]]></value></jobDescription>
    </jobDescriptions>
    <employmentType>freelance</employmentType>
    <seniority>experienced</seniority>
    <schedule>full-time</schedule>
    <createdAt>2025-03-04T10:28:27+00:00</createdAt>
    <applyUrl>https://gnosis.jobs.personio.de/job/2001608</applyUrl>
</position>
<position>
    <id>2756691</id>
    <office>Berlin</office>
    <name>Founders Associate</name>
    <employmentType>permanent</employmentType>
    <schedule>part-time</schedule>
    <createdAt>not a date</createdAt>
</position>
<position><id>3</id></position>
</workzag-jobs>"""

TEAMTAILOR_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:tt="https://teamtailor.com/locations">
  <channel>
    <title>Bitrefill</title>
    <link>https://bitrefill.teamtailor.com/jobs</link>
    <item>
      <title>Senior SEO &amp; GEO Specialist</title>
      <description>&lt;p&gt;You know Bitrefill.&lt;/p&gt;</description>
      <pubDate>Wed, 02 Dec 2026 20:20:55 +0100</pubDate>
      <link>https://careers.bitrefill.com/jobs/8833729-senior-seo</link>
      <remoteStatus>fully</remoteStatus>
      <guid>9a0b8014-5354-40b9-aea6-78ab8747dc9f</guid>
      <tt:locations>
        <tt:location><tt:name>Remote</tt:name><tt:address/><tt:city>Stockholm</tt:city><tt:country>Sweden</tt:country></tt:location>
      </tt:locations>
      <tt:department>Growth</tt:department>
      <tt:role/>
    </item>
    <item>
      <title>ML Engineer</title>
      <link>https://careers.bitrefill.com/jobs/1-ml</link>
      <remoteStatus>hybrid</remoteStatus>
      <guid>g-2</guid>
      <tt:locations>
        <tt:location><tt:name>HQ</tt:name><tt:city>Stockholm</tt:city><tt:country>Sweden</tt:country></tt:location>
        <tt:location><tt:name>Oslo office</tt:name><tt:city>Oslo</tt:city><tt:country>Norway</tt:country></tt:location>
      </tt:locations>
    </item>
    <item><title>No link</title><guid>g-3</guid></item>
  </channel>
</rss>"""


async def _no_sleep(_: float) -> None:
    return None


def _client() -> HttpClient:
    return HttpClient(sleep=_no_sleep, rate_per_host=0, max_retries=0)


def test_parse_xml_rejects_dtd_and_garbage():
    with pytest.raises(ValueError):
        parse_xml('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')
    with pytest.raises(ValueError):
        parse_xml("<html><body>not closed")


def test_personio_host_from_slug():
    assert feed_host("gnosis") == "gnosis.jobs.personio.de"
    assert feed_host("acme.jobs.personio.com") == "acme.jobs.personio.com"


@respx.mock
async def test_personio_maps_positions():
    route = respx.get("https://gnosis.jobs.personio.de/xml").mock(return_value=httpx.Response(200, text=PERSONIO_XML))
    result = await PersonioCollector(_client()).fetch_jobs(SourceConfig("gnosis", "personio", "gnosis"))

    assert route.calls[0].request.url.params["language"] == "en"
    assert result.succeeded and result.is_full_sync  # the id-only position is skipped, not malformed
    devops, associate = result.jobs
    assert (devops.source, devops.external_job_id) == ("personio", "2001608")
    assert devops.title == "Senior DevOps Engineer (Remote from Europe)"
    assert devops.location_raw == "Remote; Portugal (Remote)"
    assert devops.work_mode == "remote"
    assert devops.department == "Gnosis Pay"
    assert devops.employment_type == "Contract"
    assert devops.published_at.isoformat() == "2025-03-04T10:28:27+00:00"
    assert devops.apply_url == "https://gnosis.jobs.personio.de/job/2001608"
    assert "<h3>What you will do</h3><p>Run <b>Kubernetes</b>.</p>" in devops.description
    assert "Terraform" in devops.description
    assert "description" not in devops.raw and devops.raw["seniority"] == "experienced"

    assert associate.employment_type == "Part-time"
    assert associate.published_at is None  # never guessed
    assert associate.apply_url == "https://gnosis.jobs.personio.de/job/2756691"
    assert associate.description is None


@respx.mock
async def test_personio_failures_are_reported_not_raised():
    respx.get("https://gone.jobs.personio.de/xml").mock(return_value=httpx.Response(404))
    result = await PersonioCollector(_client()).fetch_jobs(SourceConfig("gone", "personio", "gone"))
    assert not result.succeeded and result.status_code == 404 and not result.is_full_sync

    respx.get("https://html.jobs.personio.de/xml").mock(return_value=httpx.Response(200, text="<html><body>Login</body></html>"))
    result = await PersonioCollector(_client()).fetch_jobs(SourceConfig("html", "personio", "html"))
    assert not result.succeeded and "root element" in result.error


@respx.mock
async def test_teamtailor_maps_items():
    respx.get(FEED_URL.format(slug="bitrefill")).mock(return_value=httpx.Response(200, text=TEAMTAILOR_RSS))
    result = await TeamtailorCollector(_client()).fetch_jobs(SourceConfig("bitrefill", "teamtailor", "bitrefill"))

    assert result.succeeded and result.is_full_sync
    seo, ml = result.jobs
    assert (seo.source, seo.external_job_id) == ("teamtailor", "9a0b8014-5354-40b9-aea6-78ab8747dc9f")
    assert seo.title == "Senior SEO & GEO Specialist"
    assert seo.apply_url == "https://careers.bitrefill.com/jobs/8833729-senior-seo"
    assert seo.work_mode == "remote"
    assert (seo.location_raw, seo.city) == ("Stockholm, Sweden", "Stockholm")
    assert seo.department == "Growth"
    assert seo.description == "<p>You know Bitrefill.</p>"
    assert seo.published_at.isoformat() == "2026-12-02T20:20:55+01:00"

    assert ml.work_mode == "hybrid"
    assert ml.location_raw == "Stockholm, Sweden; Oslo, Norway"
    assert ml.city is None  # several places: no single city
    assert ml.published_at is None and ml.description is None


@respx.mock
async def test_teamtailor_rejects_non_rss():
    respx.get(FEED_URL.format(slug="x")).mock(return_value=httpx.Response(200, text="<feed></feed>"))
    result = await TeamtailorCollector(_client()).fetch_jobs(SourceConfig("x", "teamtailor", "x"))
    assert not result.succeeded and "RSS" in result.error
