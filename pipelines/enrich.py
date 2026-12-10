"""Rule-based enrichment of job postings (technical-design.md §7.2: rules first, LLM fallback later).

Derives from title, location and JD text:
- description_text: the JD as clean plain text (ATS bodies are HTML or plain)
- job_category / seniority: Chinese labels used by the website filters
- visa_sponsorship: yes / no / unknown, only from explicit statements
- remote_scope: where a remote job may be done from, e.g. 仅限美国 / 全球
- skills: known technology keywords, in order of first appearance
- work_mode / countries: see pipelines/geo.py (explicit remote signals, ISO country codes)

Everything is a pure function so it can run inside the loader and in the backfill:
    python -m pipelines.enrich            # rows never enriched
    python -m pipelines.enrich --all      # every row (after changing rules)
"""

from __future__ import annotations

import argparse
import html
import os
import re
import sys
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

from pipelines.geo import extra_locations, parse_countries, refine_work_mode

ENRICH_VERSION = 3

# ---------------------------------------------------------------------------
# JD text
# ---------------------------------------------------------------------------

_BLOCK_TAGS = {"p", "div", "br", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "table", "blockquote"}
_SKIP_TAGS = {"script", "style"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag == "li":
            self.parts.append("\n• ")
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK_TAGS or tag == "li":
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


_TAG_RE = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>")


def html_to_text(value: str | None) -> str | None:
    """Plain text with paragraphs and "• " bullets; plain input passes through unchanged in substance."""
    if not value or not value.strip():
        return None
    if _TAG_RE.search(value):
        parser = _TextExtractor()
        parser.feed(value)
        parser.close()
        text = "".join(parser.parts)
    else:
        text = html.unescape(value)
    lines = [re.sub(r"[ \t ]+", " ", line).strip() for line in text.replace("\r", "").split("\n")]
    out: list[str] = []
    for line in lines:
        if line in ("", "•"):
            if out and out[-1] != "":
                out.append("")
            continue
        out.append(line)
    result = "\n".join(out).strip()
    return result or None


# ---------------------------------------------------------------------------
# Category and seniority (from the title, department as a tie-breaker)
# ---------------------------------------------------------------------------

def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# Order matters: the first match wins, so narrow roles come before broad words like "engineer".
CATEGORY_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("市场 / 增长 / BD", _rx(r"product marketing|developer relations|devrel|developer advocate")),
    ("销售", _rx(r"\bsales\b|account executive|acount executive|account manager|account director|strategic accounts?|\bbdr\b|\bsdr\b|solutions? (engineer|architect|consultant)|pre-?sales|customer engineer|deployment strategist|revenue enablement|sales enablement|demand generation")),
    ("财务 / 法务 / 人事", _rx(r"recruit|talent acquisition|talent partner|\bpeople (ops|operations|partner|team|analyst|business)|\bhr\b|human resources|payroll|\baccountant|\baccounting\b|\btax\b|treasury|controller|fp&a|financial (analyst|planning|reporting|controller)|(strategic|corporate) finance|finance (manager|lead|director|analyst|intern|associate|business partner|operations|ops|\(|-)|head of finance|\bcounsel\b|paralegal|attorney|lawyer|legal (ops|operations|counsel|manager|director|specialist|analyst|response|lead)|member of legal|procurement|stock admin|equity admin|\bstaffing\b")),
    # "Design" alone is not enough: hardware titles such as "ASIC Design Engineer" are engineering roles.
    ("设计", _rx(r"designer|\bux\b|\bui\b|user research|illustrat|creative director|(product|graphic|visual|brand|interaction|motion|content|web|game|industrial) design|design (lead|manager|director|intern|researcher|program)|head of design")),
    ("安全 / 合规", _rx(r"security|compliance|\baml\b|\bkyc\b|\brisk\b|trust (&|and) safety|fraud|abuse|investigat|threat|privacy|audit")),
    ("产品", _rx(r"product (manager|lead|owner|director|management|ops|operations|staff)|head of product|\bvp,? product|\bpm\b|\btpm\b|technical program")),
    ("AI / ML 工程", _rx(r"machine learning|\bml\b|\bai\b|\bllm|deep learning|computer vision|\bnlp\b|inference|pre-?training|post-?training|alignment|\brl\b|reinforcement|perception|model (training|behavior)|applied scientist|ai/ml|ml/ai|genai|generative")),
    ("数据 / 分析", _rx(r"\bdata\b|analytics|analyst|business intelligence|\bbi\b|data scien|quant|trader\b")),
    ("研究", _rx(r"research|scientist|\bphd\b|fellow|postdoc")),
    ("软件工程", _rx(r"engineer|developer|\bsre\b|devops|infrastructure|backend|back-end|frontend|front-end|full[- ]?stack|mobile|\bios\b|android|firmware|hardware|architect|\bqa\b|\bsdet\b|smart contract|solidity|protocol|blockchain|platform|software|technical lead|tech lead|\bcto\b|rtl|silicon|asic|fpga|verification")),
    ("市场 / 增长 / BD", _rx(r"marketing|growth|business development|\bbd\b|partner|partnership|community|content|brand|communications|\bpr\b|social media|ecosystem|events|campaign|copywriter|seo|influencer")),
    ("运营", _rx(r"operations|\bops\b|support|customer success|customer experience|program manager|project manager|chief of staff|office|admin|assistant|logistics|supply chain|facilities|workplace|onboarding|implementation|listing|trading|strategy|planning|enablement|delivery|helpdesk|technician|customer service|material handler|warehouse")),
]

CATEGORIES = list(dict.fromkeys(c for c, _ in CATEGORY_RULES)) + ["其他"]


def classify_category(title: str, department: str | None = None) -> str:
    for label, rx in CATEGORY_RULES:
        if rx.search(title):
            return label
    if department:
        for label, rx in CATEGORY_RULES:
            if rx.search(department):
                return label
    return "其他"


SENIORITY_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("实习", _rx(r"\bintern(ship)?\b|\bco-?op\b|working student|apprentice")),
    ("管理层", _rx(r"\bhead of\b|\bhead,|\bdirector\b|\bvp\b|vice president|\bchief\b|\bc[etfoi]o\b|\bpresident\b|engineering manager|manager, engineering|\bgeneral manager\b|\bmanaging\b|\bfounding\b.*\blead\b")),
    ("资深 / 专家", _rx(r"\bstaff\b|\bprincipal\b|\bdistinguished\b|\bfellow\b|\barchitect\b|\bexpert\b|\biii\b|\biv\b|\blevel (4|5)\b")),
    ("高级", _rx(r"\bsenior\b|\bsr\.?\b|\blead\b|\bfounding\b")),
    ("初级", _rx(r"\bjunior\b|\bjr\.?\b|\bentry\b|\bgraduate\b|new grad|\bassociate\b|\bi\b(?!/)")),
    ("中级", _rx(r"\bmid\b|\bii\b|\bintermediate\b")),
]

SENIORITIES = [s for s, _ in SENIORITY_RULES] + ["未标注"]


def classify_seniority(title: str) -> str:
    for label, rx in SENIORITY_RULES:
        if rx.search(title):
            return label
    return "未标注"


# ---------------------------------------------------------------------------
# Visa sponsorship and remote scope (from JD text, only explicit statements)
# ---------------------------------------------------------------------------

_VISA_NO = _rx(
    r"(unable|not|cannot|can't|don't|doesn't|won't|aren't|isn't)"
    r"\s+(currently\s+)?(be\s+)?(able\s+to\s+)?(currently\s+)?(provide|offer|support|sponsor|sponsoring|providing|offering|available)[^.\n]{0,40}"
    r"(visa|sponsorship|work authori[sz]ation)"
    r"|without\s+(the\s+need\s+for\s+)?(current\s+or\s+future\s+)?(visa\s+|employment\s+)?sponsorship"
    r"|sponsorship\s+(is\s+)?(not|un)\s*available"
    r"|no\s+(visa\s+)?sponsorship"
)
_VISA_YES = _rx(
    r"(visa|immigration)\s+(sponsorship|support)\s+(is\s+)?(available|provided|offered)"
    r"|(we|will|can|able to|happy to)\s+(provide|offer|sponsor|support)\s+(visa|visas|immigration|h-?1b)"
    r"|sponsor(ship)?\s+(of\s+)?(work\s+)?visas?\s+(is\s+)?(available|for)"
    r"|offer(s|ing)?\s+visa\s+sponsorship"
    r"|visa\s+sponsorship\s+(and|&)\s+relocation|relocation\s+(support\s+)?(and|&)\s+visa"
    r"|open\s+to\s+sponsoring|we\s+do\s+sponsor"
)


def classify_visa(text: str | None) -> str:
    if not text:
        return "unknown"
    if _VISA_NO.search(text):
        return "no"
    if _VISA_YES.search(text):
        return "yes"
    return "unknown"


REMOTE_SCOPES: list[tuple[str, re.Pattern[str]]] = [
    ("全球", _rx(r"remote[^.\n]{0,20}(worldwide|anywhere|global)|(worldwide|anywhere in the world|fully distributed|global) remote|work from anywhere")),
    ("仅限美国", _rx(r"remote[\s\-–(:,/]{0,4}(us|usa|u\.s\.|united states|north america)\b|(based|located|reside|residing)\s+in\s+the\s+(us|u\.s\.|united states)\b|\bus[- ]remote\b|remote[^.\n]{0,30}\(us\)")),
    ("仅限加拿大", _rx(r"remote[\s\-–(:,/]{0,4}canada|(based|located|reside) in canada")),
    ("仅限英国", _rx(r"remote[\s\-–(:,/]{0,4}(uk|united kingdom|england)|(based|located|reside) in the (uk|united kingdom)")),
    ("欧洲时区", _rx(r"remote[\s\-–(:,/]{0,4}(eu|europe|emea|cet)\b|(based|located) in (the )?(eu|europe)\b|european time ?zones?")),
    ("美洲时区", _rx(r"remote[\s\-–(:,/]{0,4}(americas|latam|latin america)|(est|pst|et|pt) time ?zones?")),
    ("亚太时区", _rx(r"remote[\s\-–(:,/]{0,4}(apac|asia|asia-pacific|sea|singapore|india|japan|australia)|apac time ?zones?")),
]


def classify_remote_scope(work_mode: str, location: str | None, text: str | None) -> str | None:
    if work_mode != "remote":
        return None
    for source in (location, (text or "")[:4000]):
        if not source:
            continue
        for label, rx in REMOTE_SCOPES:
            if rx.search(source):
                return label
    return None


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------

# "Go" is also an English verb ("Go To Market", "Go deep with customers"): count it only in a list of languages
# ("Python, Go", "Rust or Go", "(Go preferred)", "in Go") or followed by a technical word.
_GO = re.compile(
    r"\bGolang\b"
    r"|(?:(?<=, )|(?<=or )|(?<=in )|(?<=\())Go\b(?![- ][Tt]o[- ][Mm]arket)"
    r"|\bGo\b(?=\s*[,/)]|\.(?!\w)|\s+\(|\s+(?:and|or|is|preferred|programming|language|lang|developer|engineer"
    r"|services?|backend|microservices|code|experience|ecosystem|stack|runtime|modules?)\b)"
)
# (display name, pattern). Case-sensitive patterns are used where the lowercase word is ambiguous.
SKILLS: list[tuple[str, re.Pattern[str]]] = [
    ("Python", _rx(r"\bpython\b")), ("Go", _GO), ("Rust", re.compile(r"\bRust\b")),
    ("TypeScript", _rx(r"\btypescript\b")), ("JavaScript", _rx(r"\bjavascript\b")), ("Java", re.compile(r"\bJava\b(?!Script)")),
    ("Kotlin", _rx(r"\bkotlin\b")), ("Swift", re.compile(r"\bSwift\b")), ("C++", _rx(r"\bc\+\+")), ("C#", _rx(r"\bc#")),
    ("Scala", _rx(r"\bscala\b")), ("Ruby", re.compile(r"\bRuby\b")), ("Elixir", _rx(r"\belixir\b")), ("Haskell", _rx(r"\bhaskell\b")),
    ("Solidity", _rx(r"\bsolidity\b")), ("Move", re.compile(r"\bMove\b(?= language| \(|,)")), ("EVM", re.compile(r"\bEVM\b")),
    ("Foundry", re.compile(r"\bFoundry\b")), ("Hardhat", _rx(r"\bhardhat\b")), ("ZK", _rx(r"\bzk[- ]?(proof|snark|stark|rollup)s?\b|zero[- ]knowledge")),
    ("Ethereum", _rx(r"\bethereum\b")), ("Solana", _rx(r"\bsolana\b")), ("Bitcoin", _rx(r"\bbitcoin\b")), ("Cosmos", re.compile(r"\bCosmos\b")),
    ("React", re.compile(r"\bReact(?:\.js|JS)?\b(?! [Nn]ative)")), ("React Native", _rx(r"\breact native\b")), ("Next.js", _rx(r"\bnext\.js\b")),
    ("Vue", re.compile(r"\bVue(\.js)?\b")), ("Node.js", _rx(r"\bnode(\.js|js)\b")), ("GraphQL", _rx(r"\bgraphql\b")), ("gRPC", _rx(r"\bgrpc\b")),
    ("Django", _rx(r"\bdjango\b")), ("FastAPI", _rx(r"\bfastapi\b")), ("Rails", re.compile(r"\bRails\b")), ("Flutter", _rx(r"\bflutter\b")),
    ("PyTorch", _rx(r"\bpytorch\b")), ("TensorFlow", _rx(r"\btensorflow\b")), ("JAX", re.compile(r"\bJAX\b")), ("CUDA", re.compile(r"\bCUDA\b")),
    ("Triton", re.compile(r"\bTriton\b")), ("vLLM", _rx(r"\bvllm\b")), ("LLM", re.compile(r"\bLLMs?\b")), ("RAG", re.compile(r"\bRAG\b")),
    ("LangChain", _rx(r"\blangchain\b")), ("RLHF", re.compile(r"\bRLHF\b")), ("Transformers", re.compile(r"\b[Tt]ransformers?\b(?= model| architecture|,)")),
    ("Kubernetes", _rx(r"\bkubernetes\b|\bk8s\b")), ("Docker", _rx(r"\bdocker\b")), ("Terraform", _rx(r"\bterraform\b")),
    ("AWS", re.compile(r"\bAWS\b")), ("GCP", re.compile(r"\bGCP\b|Google Cloud")), ("Azure", re.compile(r"\bAzure\b")),
    ("PostgreSQL", _rx(r"\bpostgres(ql)?\b")), ("MySQL", _rx(r"\bmysql\b")), ("Redis", _rx(r"\bredis\b")), ("Kafka", _rx(r"\bkafka\b")),
    ("Spark", re.compile(r"\bSpark\b")), ("Airflow", re.compile(r"\bAirflow\b")), ("dbt", re.compile(r"\bdbt\b")), ("Snowflake", re.compile(r"\bSnowflake\b")),
    ("BigQuery", _rx(r"\bbigquery\b")), ("ClickHouse", _rx(r"\bclickhouse\b")), ("SQL", re.compile(r"\bSQL\b")),
    ("Linux", re.compile(r"\bLinux\b")), ("Verilog", _rx(r"\b(system)?verilog\b")), ("Figma", _rx(r"\bfigma\b")),
]
MAX_SKILLS = 8


@dataclass(frozen=True)
class SkillContext:
    """Context checks for keywords that are also company names or ordinary words.

    before / after: reject a match when the text right before it (same sentence) or right after it matches.
    near: reject a match when the text around it matches. require: accept only when the text around it matches.
    A rejected match doesn't drop the skill: a later mention in the same posting can still count.
    """

    before: re.Pattern[str] | None = None
    after: re.Pattern[str] | None = None
    near: re.Pattern[str] | None = None
    require: re.Pattern[str] | None = None

    def accepts(self, haystack: str, m: re.Match[str]) -> bool:
        before = haystack[max(0, m.start() - 80) : m.start()]
        after = haystack[m.end() : m.end() + 60]
        around = f"{before}{m.group(0)}{after}"
        if self.before and self.before.search(before):
            return False
        if self.after and self.after.match(after):
            return False
        if self.near and self.near.search(around):
            return False
        return not self.require or bool(self.require.search(around))


def _cue_before(*cues: str) -> re.Pattern[str]:
    """Any cue earlier in the same sentence (no `.`, `;` or line break between the cue and the match)."""
    return re.compile(r"(?:" + "|".join(cues) + r")[^.;\n]*$")


# "Former CEO of Snowflake", "investors like Sequoia, a16z, Snowflake", "Prior experience at Databricks, AWS":
# the name refers to a company, not a skill.
_COMPANY_CUE = (
    r"\b(?i:CEO|CTO|COO|founders?|co-founders?|investors?|backed by|alumni|veterans? of|formerly"
    r"|engineers and researchers from|customers include|clients include)\b"
    r"|\b(?i:experience|worked|working|time) at [A-Z]|\bex-[A-Z]"
)
# "co-selling with AWS, Azure and Google Cloud teams", "hyperscaler relationships (AWS, ...)": partnerships, not skills.
_PARTNER_CUE = r"\b(?i:co-sell\w*|hyperscalers?|cloud vendors|ecosystem partners|partners such as|alliances?|marketplaces?)\b"
_CLOUD_PARTNER = _cue_before(_COMPANY_CUE, _PARTNER_CUE)
_WEB3_CONTEXT = _rx(
    r"solidity|hardhat|\bforge\b|\banvil\b|smart contracts?|\bevm\b|ethereum|truffle|\breth\b|vyper|web3|blockchain"
    r"|\bsdk\b|tendermint|cometbft|\bibc\b|cosmwasm|\bchains?\b|solana|polkadot|substrate|aptos|\butxo\b|\bmove\b"
    r"|crypto|defi|validators?|staking|layer ?[12]"
)
SKILL_CONTEXT: dict[str, SkillContext] = {
    "AWS": SkillContext(before=_CLOUD_PARTNER),
    "GCP": SkillContext(before=_CLOUD_PARTNER),
    "Azure": SkillContext(before=_CLOUD_PARTNER),
    # Also "experience with competitive platforms (Snowflake, ...)" in sales roles.
    "Snowflake": SkillContext(before=_cue_before(_COMPANY_CUE, _PARTNER_CUE, r"\b(?i:competitive|competitors?|compete)\b")),
    # Databricks boilerplate ("powered by Apache Spark™", "original creators of ... Apache Spark") and Spark Capital (a VC).
    "Spark": SkillContext(
        before=_cue_before(_COMPANY_CUE, r"\b(?i:powered by|creators of|lab behind|team behind|open-source projects)\b"),
        after=re.compile(r"\s*Capital\b"),
    ),
    # SWIFT the interbank network ("including SWIFT, Euroclear").
    "Swift": SkillContext(near=_rx(r"euroclear|clearstream|\bsepa\b|fedwire|\bach\b|correspondent bank|iso 20022|interbank|\bgpi\b")),
    # Ethereum's Foundry, not Azure AI Foundry, Palantir Foundry or a semiconductor foundry.
    "Foundry": SkillContext(require=re.compile(_WEB3_CONTEXT.pattern + r"|fuzz|invariant test", re.IGNORECASE)),
    # The Cosmos SDK / ecosystem, not NVIDIA Cosmos or Azure Cosmos DB.
    "Cosmos": SkillContext(after=re.compile(r"\s*DB\b", re.IGNORECASE), near=_rx(r"omniverse|isaac|nvidia|world models?"), require=_WEB3_CONTEXT),
    # Ruby on Rails, not payment rails.
    "Rails": SkillContext(require=_rx(r"\bruby\b|\bstack\b|backend|\bpostgres|rspec|rails engineer|rails,")),
    # Electrical transformers in data-centre roles.
    "Transformers": SkillContext(near=_rx(r"substations?|switchgear|electrical|voltage|\bups\b|generators?|breakers")),
    # Cooling airflow in data-centre roles.
    "Airflow": SkillContext(near=_rx(r"cooling|containment|thermal|hvac|power density|\bcfm\b")),
}


def extract_skills(title: str, text: str | None) -> list[str]:
    haystack = f"{title}\n{text or ''}"
    found: list[tuple[int, str]] = []
    for name, rx in SKILLS:
        context = SKILL_CONTEXT.get(name)
        for m in rx.finditer(haystack):
            if context is None or context.accepts(haystack, m):
                found.append((m.start(), name))
                break
    found.sort()
    return [name for _, name in found[:MAX_SKILLS]]


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------


@dataclass
class Enrichment:
    description_text: str | None
    job_category: str
    seniority: str
    visa_sponsorship: str
    remote_scope: str | None
    skills: list[str] = field(default_factory=list)
    # Collector work mode, upgraded from unknown only on explicit signals.
    work_mode: str = "unknown"
    # ISO 3166-1 alpha-2 codes of every place the posting names.
    countries: list[str] = field(default_factory=list)


def enrich(
    title: str,
    description: str | None,
    department: str | None = None,
    location: str | None = None,
    work_mode: str = "unknown",
    source: str | None = None,
    raw: dict[str, Any] | None = None,
    country: str | None = None,
) -> Enrichment:
    text = html_to_text(description)
    extras = extra_locations(source, raw) if source else []
    work_mode = refine_work_mode(work_mode, extras, text)
    return Enrichment(
        description_text=text,
        job_category=classify_category(title, department),
        seniority=classify_seniority(title),
        visa_sponsorship=classify_visa(text),
        remote_scope=classify_remote_scope(work_mode, " ; ".join(p for p in (location, *extras) if p) or None, text),
        skills=extract_skills(title, text),
        work_mode=work_mode,
        countries=parse_countries(location, *extras, country_hint=country),
    )


def backfill(conn, only_missing: bool = True, batch: int = 500, log=print) -> int:  # noqa: ANN001
    """Enrich existing rows in batches; returns the number of rows updated."""
    # Slimmed closed jobs (pipelines/retention.py) have no JD left: re-deriving would wipe the skills they kept.
    where = "WHERE NOT (status = 'closed' AND archived_at IS NOT NULL)"
    if only_missing:
        where += " AND enriched_at IS NULL"
    total = 0
    last_id = None
    while True:
        rows = conn.execute(
            f"""
            SELECT job_id, title, description, department, location_raw, work_mode, source, raw, country FROM jobs
            {where} AND (%(last)s::uuid IS NULL OR job_id > %(last)s::uuid)
            ORDER BY job_id LIMIT %(batch)s
            """,
            {"last": last_id, "batch": batch},
        ).fetchall()
        if not rows:
            break
        params = []
        for job_id, title, description, department, location, work_mode, source, raw, country in rows:
            e = enrich(title, description, department, location, work_mode, source, raw, country)
            params.append(
                (e.description_text, e.job_category, e.seniority, e.visa_sponsorship, e.remote_scope, e.skills,
                 e.work_mode, e.countries, job_id)
            )
        with conn.cursor() as cur:
            cur.executemany(
                """
                UPDATE jobs SET description_text = %s, job_category = %s, seniority = %s, visa_sponsorship = %s,
                       remote_scope = %s, skills = %s, work_mode = %s, countries = %s, enriched_at = now()
                WHERE job_id = %s
                """,
                params,
            )
        conn.commit()
        total += len(rows)
        last_id = rows[-1][0]
        log(f"enriched {total}")
    return total


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--all", action="store_true", help="re-enrich every row, not only new ones")
    args = parser.parse_args(argv)
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    import psycopg

    with psycopg.connect(url) as conn:
        n = backfill(conn, only_missing=not args.all)
    print(f"done: {n} rows enriched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
