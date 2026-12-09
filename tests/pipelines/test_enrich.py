"""Rule-based enrichment (pipelines/enrich.py)."""

import pytest

from pipelines.enrich import (
    classify_category,
    classify_remote_scope,
    classify_seniority,
    classify_visa,
    enrich,
    extract_skills,
    html_to_text,
)


def test_html_to_text_keeps_paragraphs_and_bullets():
    html = "<h2>About</h2><p>We build&nbsp;things.</p><ul><li>Rust</li><li>Go</li></ul><script>x()</script>"
    assert html_to_text(html) == "About\n\nWe build things.\n\n• Rust\n\n• Go"


def test_html_to_text_passes_plain_text_through():
    assert html_to_text("Needs <5 years & SQL\n\n\nThanks") == "Needs <5 years & SQL\n\nThanks"
    assert html_to_text("   ") is None


@pytest.mark.parametrize(
    "title, expected",
    [
        ("Senior Software Engineer, Backend", "软件工程"),
        ("Smart Contract Engineer", "软件工程"),
        ("Machine Learning Engineer", "AI / ML 工程"),
        ("Research Engineer, Pretraining Alignment", "AI / ML 工程"),
        ("Research Scientist", "研究"),
        ("Data Engineer", "数据 / 分析"),
        ("Senior Product Designer", "设计"),
        ("Head of Design", "设计"),
        ("ASIC Design Engineer", "软件工程"),
        ("Senior Physical Design Engineer - CPU", "软件工程"),
        ("Product Manager, Wallet", "产品"),
        ("Product Marketing Manager", "市场 / 增长 / BD"),
        ("Enterprise Account Executive", "销售"),
        ("Strategic Account Executive, Financial Services", "销售"),
        ("Solutions Architect", "销售"),
        ("Security Engineer", "安全 / 合规"),
        ("Senior Counsel, Trademark", "财务 / 法务 / 人事"),
        ("Business Recruiter", "财务 / 法务 / 人事"),
        ("Engineering Manager, FinHub - Financial Intelligence", "软件工程"),
        ("Customer Success Manager", "运营"),
        ("Propose Your Dream Job", "其他"),
    ],
)
def test_category(title, expected):
    assert classify_category(title) == expected


def test_category_falls_back_to_department():
    assert classify_category("Member of Staff", "Engineering") == "软件工程"


@pytest.mark.parametrize(
    "title, expected",
    [
        ("Software Engineer Intern", "实习"),
        ("Head of Growth", "管理层"),
        ("Engineering Manager, Payments", "管理层"),
        ("Staff Engineer", "资深 / 专家"),
        ("Principal Architect", "资深 / 专家"),
        ("Senior Product Designer", "高级"),
        ("Sr. Data Analyst", "高级"),
        ("Junior Developer", "初级"),
        ("Software Engineer II", "中级"),
        ("Account Executive", "未标注"),
    ],
)
def test_seniority(title, expected):
    assert classify_seniority(title) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("We are not able to provide visa sponsorship for this position.", "no"),
        ("We are not currently able to sponsor visas for fellows.", "no"),
        ("Candidates must be authorized to work without sponsorship.", "no"),
        ("Visa sponsorship: We do sponsor visas!", "yes"),
        ("We provide visa sponsorship support.", "yes"),
        ("Relocation support and visa sponsorship where applicable", "yes"),
        ("Customers include Visa and Mastercard.", "unknown"),
        (None, "unknown"),
    ],
)
def test_visa(text, expected):
    assert classify_visa(text) == expected


def test_remote_scope_only_for_remote_jobs():
    assert classify_remote_scope("remote", "Remote - US", None) == "仅限美国"
    assert classify_remote_scope("remote", None, "This role is remote worldwide.") == "全球"
    assert classify_remote_scope("remote", "Remote (EMEA)", None) == "欧洲时区"
    assert classify_remote_scope("onsite", "Remote - US", None) is None
    assert classify_remote_scope("remote", "Remote", "Join us.") is None


def test_skills_in_order_of_appearance_and_capped():
    skills = extract_skills("Senior Rust Engineer", "You know Solidity, Python, Kubernetes and PostgreSQL. Go is a plus.")
    assert skills[:4] == ["Rust", "Solidity", "Python", "Kubernetes"]
    assert "Go" in skills
    assert extract_skills("Engineer", "let's go to the office") == []
    assert len(extract_skills("x", " ".join(["Python Rust TypeScript Kafka Redis Docker AWS GCP Azure SQL"]))) == 8


@pytest.mark.parametrize(
    ("text", "skill"),
    [
        # Ordinary words
        ("In pursuit of this mission, our Go To Market (GTM) team owns revenue.", "Go"),
        ("Go from first discovery to a tailored demo.", "Go"),
        ("Take 12 weeks of paid leave. Go travel, write a book.", "Go"),
        ("Go-to-market lead for EMEA.", "Go"),
        ("A team of Forward Deployed Engineers, Go to Market professionals and PMs.", "Go"),
        ("Teams in Go To Market, Core and G&A.", "Go"),
        ("Prioritize tasks and react quickly to customer needs.", "React"),
        # Same name, different thing
        ("Connect to market infrastructure, including SWIFT, Euroclear and Clearstream.", "Swift"),
        ("Connect to market infrastructure, including Swift, Euroclear and Clearstream.", "Swift"),
        ("Build agents on Microsoft Azure Foundry and Copilot Studio.", "Foundry"),
        ("Work with design, foundry, assembly and test teams.", "Foundry"),
        ("Research with Isaac Lab, Cosmos, Omniverse and GR00T.", "Cosmos"),
        ("Data stores: RDS, Aurora, Cosmos DB, BigQuery.", "Cosmos"),
        ("Architect crypto payment Rails for institutions.", "Rails"),
        ("Maintain substations, transformers, switchgear and UPS systems.", "Transformers"),
        ("Manage power density, airflow, containment and cooling.", "Airflow"),
        ("Manage power density, Airflow, containment and cooling.", "Airflow"),
        # Company names
        ("Backed by Ali Ghodsi (CEO of Databricks), and Frank Slootman (Former CEO of Snowflake).", "Snowflake"),
        ("We raised $100M from leading investors like Sequoia, a16z, Snowflake and Amplify.", "Snowflake"),
        ("Experience with competitive platforms (Snowflake, Azure Synapse) is a plus.", "Snowflake"),
        ("Prior experience at Databricks, Snowflake, AWS, Google, or Microsoft.", "AWS"),
        ("Co-selling with AWS, Azure and Google Cloud teams.", "Azure"),
        ("Owns hyperscaler relationships (AWS, Google Cloud, Azure).", "GCP"),
        ("Our investors include OpenAI, Redpoint Ventures and Spark Capital.", "Spark"),
        ("Grow Databricks' data platform powered by Apache Spark™ and Delta Lake.", "Spark"),
    ],
)
def test_skills_ignore_non_technical_mentions(text, skill):
    assert skill not in extract_skills("Account Executive", text)


@pytest.mark.parametrize(
    ("text", "skill"),
    [
        ("Languages: Python, Go, Rust.", "Go"),
        ("You write Go and TypeScript.", "Go"),
        ("Backend in Go (gRPC, Postgres).", "Go"),
        ("Strong Go programming skills.", "Go"),
        ("We use Go.", "Go"),
        ("Frontend: React and TypeScript.", "React"),
        ("Build features using Swift, SwiftUI and Combine.", "Swift"),
        ("Contracts: Solidity, Foundry, Hardhat.", "Foundry"),
        ("Experience with Ethereum, Cosmos and Solana.", "Cosmos"),
        ("Stack: Ruby on Rails, PostgreSQL.", "Rails"),
        ("Training large transformer models in PyTorch.", "Transformers"),
        ("Orchestration with Airflow and dbt.", "Airflow"),
        ("Data platforms (Snowflake, BigQuery).", "Snowflake"),
        ("Deploy on AWS, Azure, or GCP.", "AWS"),
        ("Deploy on AWS, Azure, or GCP.", "GCP"),
        ("Hands-on with Apache Spark and Kafka.", "Spark"),
        # A rejected mention doesn't hide a real one later in the posting.
        ("Components in Rust, C++, or Go for the DEX engine.", "Go"),
        ("Backend experience (Go preferred).", "Go"),
        ("Experience in Go desired.", "Go"),
        ("Fluent with Foundry, fuzzing and invariant testing.", "Foundry"),
        ("Our Go To Market team sells to devs. You will write services in Go.", "Go"),
        ("Investors include Spark Capital. You know Spark and Delta Lake.", "Spark"),
    ],
)
def test_skills_keep_technical_mentions(text, skill):
    assert skill in extract_skills("Engineer", text)


def test_enrich_end_to_end():
    e = enrich("Staff ML Engineer", "<p>Remote (US). We can't sponsor visas.</p><p>PyTorch, CUDA</p>", None, "Remote", "remote")
    assert (e.job_category, e.seniority, e.visa_sponsorship, e.remote_scope) == ("AI / ML 工程", "资深 / 专家", "no", "仅限美国")
    assert e.skills == ["PyTorch", "CUDA"]
    assert e.description_text.startswith("Remote (US).")
