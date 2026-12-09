from pathlib import Path

from collectors.core.base import FetchResult, NormalizedJob, SourceConfig
from collectors.discovery.probe import assess, probe, slug_variants, to_entry
from collectors.discovery.sources import Candidate, community_candidates, defillama_candidates, yc_candidates
from workers.sync import load_all


def _yc(**kw):
    base = {"name": "Acme AI", "website": "https://acme.ai", "team_size": 12, "status": "Active",
            "tags": ["Artificial Intelligence", "B2B"], "industries": ["B2B"], "batch": "Winter 2025",
            "stage": "Early", "slug": "acme-ai"}
    return {**base, **kw}


def test_yc_filters_size_status_and_industry():
    rows = [
        _yc(),
        _yc(name="Big", team_size=51),
        _yc(name="Unknown size", team_size=None),
        _yc(name="Dead", status="Inactive"),
        _yc(name="Shoes", tags=["Consumer", "Retail"]),
        _yc(name="Chain Co", tags=["Crypto / Web3", "DeFi"]),
    ]
    got = {c.name: c for c in yc_candidates(rows, max_team_size=50)}
    assert set(got) == {"Acme AI", "Chain Co"}
    assert got["Acme AI"].industry == "AI" and got["Acme AI"].team_size == 12
    assert got["Acme AI"].stage == "YC Winter 2025 · Early"
    assert (got["Chain Co"].industry, got["Chain Co"].sub_industry) == ("Web3", "DeFi")


def test_defillama_keeps_standalone_protocols_by_tvl():
    rows = [
        {"name": "Big", "url": "https://big.fi", "tvl": 9e9, "category": "Lending"},
        {"name": "Child", "url": "https://c.fi", "tvl": 8e9, "category": "Dexs", "parentProtocol": "p1"},
        {"name": "Tiny", "url": "https://t.fi", "tvl": 10, "category": "Dexs"},
        {"name": "Exchange", "url": "https://x.com", "tvl": 7e9, "category": "CEX"},
        {"name": "Stable", "url": "https://s.fi", "tvl": 2e6, "category": "Algo-Stables"},
    ]
    got = defillama_candidates(rows, min_tvl=1e6, top=10)
    assert [(c.name, c.sub_industry) for c in got] == [("Big", "DeFi"), ("Stable", "支付与稳定币")]


def test_community_candidates_reuse_existing_row():
    got = community_candidates([("hn-mastra", "Mastra", "https://mastra.ai", "AI"), ("hn-x", "X", None, "Other")])
    assert [(c.name, c.existing_slug) for c in got] == [("Mastra", "hn-mastra")]


def test_slug_variants_from_domain_and_name():
    c = Candidate("Pond AI", "https://www.trypond.ai", "AI", "应用", "yc")
    assert slug_variants(c) == ["trypond", "pond", "pondai", "pond-ai"]


def _job(desc="", url="https://jobs.ashbyhq.com/acme/1", raw=None):
    return NormalizedJob(source="ashby", external_job_id="1", title="Engineer", apply_url=url,
                         description=desc, raw=raw or {})


def test_assess_confidence_levels():
    c = Candidate("Acme", "https://acme.ai", "AI", "应用", "yc")
    assert assess(c, "acme", [_job("Apply at acme.ai/careers")])[0] == "high"
    # Name + domain-derived slug + AI-flavoured jobs: medium.
    assert assess(c, "acme", [_job("Acme builds AI agents."), _job("At Acme we ship LLM tools.")])[0] == "medium"
    # A Greenhouse company name alone is not enough (same-name companies are common).
    assert assess(c, "acme", [_job("We sell furniture.", raw={"company_name": "Acme, Inc."})])[0] == "low"
    # Same name but the slug did not come from the company's domain: a lookalike board.
    assert assess(c, "acme-corp", [_job("Acme builds AI agents.")])[0] == "low"
    assert assess(c, "acme", [_job("We are a bakery.")])[0] == "low"


def test_same_name_company_in_another_industry_is_rejected():
    """Review counterexamples (2026-12-09): name and slug match, but the board is someone else's."""
    tempo = Candidate("Tempo", "https://tempo.new", "AI", "应用", "yc")
    storage = [_job("Tempo builds thermochemical energy storage for industrial heat in San Diego.",
                    raw={"company_name": "Tempo"}) for _ in range(3)]
    assert assess(tempo, "tempo", storage)[0] == "low"
    axiom = Candidate("Axiom", "https://axiom.trade", "Web3", "其他", "yc")
    law = [_job("Axiom is the global leader in high-caliber, on-demand legal talent.",
                raw={"company_name": "Axiom"}) for _ in range(4)]
    assert assess(axiom, "axiom", law)[0] == "low"
    crypto = [_job("Axiom builds an on-chain trading terminal for Solana traders.") for _ in range(2)]
    assert assess(axiom, "axiom", crypto)[0] == "medium"
    # Industry words alone can mislead (bioinformatics mentions ML); a namesake's own domain settles it.
    axle = Candidate("Axle", "https://axle.insure", "AI", "应用", "yc")
    bio = [_job("Axle applies machine learning to genomics. Learn more at axleinfo.com.") for _ in range(2)]
    assert assess(axle, "axle", bio) == ("low", "jobs point to axleinfo.com, not axle.insure: a namesake company")
    # The company's own subdomains are not foreign.
    ok = [_job("Axle builds AI for insurance. Docs at docs.axle.insure.") for _ in range(2)]
    assert assess(axle, "axle", ok)[0] == "high"


class FakeCollector:
    def __init__(self, boards):
        self.boards = boards
        self.calls = []

    async def fetch_jobs(self, cfg: SourceConfig) -> FetchResult:
        self.calls.append(cfg.ats_slug)
        jobs = self.boards.get(cfg.ats_slug)
        if jobs is None:
            return FetchResult.failure("HTTP 404", 404)
        return FetchResult(jobs=jobs, succeeded=True, is_full_sync=True)


async def test_probe_prefers_verified_board_and_skips_empty():
    c = Candidate("Acme", "https://acme.ai", "AI", "应用", "yc", team_size=8)
    ashby = FakeCollector({"acme": []})                      # board exists but has no jobs
    greenhouse = FakeCollector({"acme": [_job("See acme.ai")]})
    found = await probe(c, {"ashby": ashby, "greenhouse": greenhouse}, ("ashby", "greenhouse"))
    assert (found.ats, found.ats_slug, found.confidence) == ("greenhouse", "acme", "high")
    entry = to_entry(c, found, "acme")
    assert entry["enabled"] is True and entry["team_size"] == 8 and entry["discovered_via"] == "yc"


async def test_probe_low_confidence_entry_is_disabled():
    c = Candidate("Acme", "https://acme.ai", "AI", "应用", "yc")
    found = await probe(c, {"ashby": FakeCollector({"acme": [_job("We bake bread.")]})}, ("ashby",))
    assert found.confidence == "low"
    assert to_entry(c, found, "acme")["enabled"] is False


async def test_probe_none_when_no_board():
    c = Candidate("Acme", "https://acme.ai", "AI", "应用", "yc")
    assert await probe(c, {"ashby": FakeCollector({})}, ("ashby",)) is None


def test_load_all_first_file_wins_on_duplicates(tmp_path: Path):
    a, b = tmp_path / "a.yaml", tmp_path / "b.yaml"
    a.write_text("companies:\n  - {slug: x, name: X, industry: AI, ats: ashby, ats_slug: x}\n")
    b.write_text(
        "companies:\n"
        "  - {slug: x, name: X2, industry: AI, ats: lever, ats_slug: x2}\n"
        "  - {slug: y, name: Y, industry: AI, ats: ashby, ats_slug: X}\n"
        "  - {slug: z, name: Z, industry: Web3, ats: lever, ats_slug: z, team_size: 9, stage: YC S24,"
        " discovered_via: yc}\n"
    )
    got = load_all([a, b])
    assert [c.slug for c in got] == ["x", "z"]
    assert (got[1].team_size, got[1].stage, got[1].discovered_via) == (9, "YC S24", "yc")
