-- Development fake data for the website (M0-WEB-01). NOT real companies or jobs.
-- Idempotent: removes only its own rows (company slug prefix `dev-`) and re-inserts them.
-- Run: make seed-dev   (or: make sql FILE=database/seed_dev.sql)
-- Local/dev databases only: never run it against the production database.

BEGIN;

DELETE FROM jobs WHERE company_id IN (SELECT id FROM companies WHERE slug LIKE 'dev-%');
DELETE FROM crawl_runs WHERE company_id IN (SELECT id FROM companies WHERE slug LIKE 'dev-%');
DELETE FROM companies WHERE slug LIKE 'dev-%';

INSERT INTO companies (slug, name, industry, sub_industry, website, ats, ats_slug) VALUES
    ('dev-neuralforge',    'NeuralForge (dev)',    'AI',   'LLM Infrastructure', 'https://example.com/neuralforge',    'greenhouse', 'dev-neuralforge'),
    ('dev-visionstack',    'VisionStack (dev)',    'AI',   'Computer Vision',    'https://example.com/visionstack',    'lever',      'dev-visionstack'),
    ('dev-promptworks',    'PromptWorks (dev)',    'AI',   NULL,                 'https://example.com/promptworks',    'ashby',      'dev-promptworks'),
    ('dev-chainbridge',    'ChainBridge (dev)',    'Web3', 'DeFi',               'https://example.com/chainbridge',    'ashby',      'dev-chainbridge'),
    ('dev-ledgerlabs',     'LedgerLabs (dev)',     'Web3', 'Infrastructure',     'https://example.com/ledgerlabs',     'greenhouse', 'dev-ledgerlabs'),
    ('dev-engineers-guild','Engineers Guild (dev)','Web3', 'DAO Tooling',        'https://example.com/engineers-guild','lever',      'dev-engineers-guild');

-- days_ago NULL => published_at NULL (source did not provide it; never backfilled).
INSERT INTO jobs (
    company_id, source, external_job_id, title, department, country, city, location_raw,
    work_mode, employment_type, salary_min, salary_max, currency, salary_period,
    apply_url, published_at, first_seen_at, last_seen_at, status, missing_count
)
SELECT
    c.id,
    c.ats,
    'dev-' || v.ext,
    v.title,
    v.department,
    v.country,
    v.city,
    v.location_raw,
    v.work_mode,
    v.employment_type,
    v.salary_min,
    v.salary_max,
    v.currency,
    v.salary_period,
    'https://example.com/dev-jobs/' || v.ext,
    CASE WHEN v.days_ago IS NULL THEN NULL ELSE now() - make_interval(days => v.days_ago) END,
    now() - make_interval(days => coalesce(v.days_ago, 3)),
    now() - make_interval(hours => v.ext_num % 7),
    v.status,
    CASE WHEN v.status = 'closed' THEN 2 ELSE 0 END
FROM (VALUES
    -- slug,                ext,      ext_num, title,                                              department,      country,          city,            location_raw,                     work_mode, employment_type, salary_min, salary_max, currency, salary_period, days_ago, status
    ('dev-neuralforge',     'nf-001',  1, 'Senior Machine Learning Engineer',                         'Research',      'United States',  'San Francisco', 'San Francisco, CA',              'hybrid',  'full_time', 180000, 240000, 'USD', 'year',  1,    'open'),
    ('dev-neuralforge',     'nf-002',  2, 'LLM Inference Engineer',                                   'Platform',      NULL,             NULL,            'Remote - US',                    'remote',  'full_time', 170000, 230000, 'USD', 'year',  2,    'open'),
    ('dev-neuralforge',     'nf-003',  3, 'Research Scientist, Alignment',                            'Research',      'United Kingdom', 'London',        'London, UK',                     'onsite',  'full_time', NULL,   NULL,   NULL,  NULL,    4,    'open'),
    ('dev-neuralforge',     'nf-004',  4, 'Principal Machine Learning Infrastructure Engineer, Distributed Training & Inference Platforms (LLM Serving, GPU Scheduling, Kubernetes)', 'Platform', 'United States', 'Seattle', 'Seattle, WA', 'hybrid', 'full_time', 250000, 320000, 'USD', 'year', 6, 'open'),
    ('dev-neuralforge',     'nf-005',  5, 'Data Engineer',                                            'Data',          'Germany',        'Berlin',        'Berlin, Germany',                'onsite',  'full_time', 85000,  110000, 'EUR', 'year',  NULL, 'open'),
    ('dev-neuralforge',     'nf-006',  6, 'Technical Recruiter',                                      'People',        NULL,             NULL,            'Remote',                         'remote',  'contract',  NULL,   NULL,   NULL,  NULL,    9,    'open'),
    ('dev-neuralforge',     'nf-007',  7, 'Staff Software Engineer, Training Platform',               'Platform',      'United States',  'New York',      'New York, NY',                   'onsite',  'full_time', NULL,   NULL,   NULL,  NULL,    12,   'open'),
    ('dev-neuralforge',     'nf-008',  8, 'Applied AI Engineer (Closed Dev Role)',                    'Applied',       'United States',  'San Francisco', 'San Francisco, CA',              'onsite',  'full_time', 160000, 200000, 'USD', 'year',  20,   'closed'),
    ('dev-visionstack',     'vs-001',  9, 'Computer Vision Engineer',                                 'Perception',    'Canada',         'Toronto',       'Toronto, Canada',                'hybrid',  'full_time', 140000, 180000, 'CAD', 'year',  1,    'open'),
    ('dev-visionstack',     'vs-002', 10, 'Product Designer',                                         'Design',        NULL,             NULL,            'Remote - Europe',                'remote',  'full_time', NULL,   NULL,   NULL,  NULL,    3,    'open'),
    ('dev-visionstack',     'vs-003', 11, 'Frontend Engineer',                                        'Product',       'Singapore',      'Singapore',     'Singapore',                      'onsite',  'full_time', 8000,   11000,  'SGD', 'month', 5,    'open'),
    ('dev-visionstack',     'vs-004', 12, 'Annotation Operations Lead',                               'Operations',    'Philippines',    'Manila',        'Manila, Philippines',            'onsite',  'full_time', NULL,   NULL,   NULL,  NULL,    NULL, 'open'),
    ('dev-visionstack',     'vs-005', 13, 'Robotics Perception Intern',                               'Perception',    'United States',  'Boston',        'Boston, MA',                     'onsite',  'intern',    45,     55,     'USD', 'hour',  8,    'open'),
    ('dev-visionstack',     'vs-006', 14, 'Edge ML Engineer (Closed Dev Role)',                       'Perception',    NULL,             NULL,            'Remote',                         'remote',  'full_time', NULL,   NULL,   NULL,  NULL,    30,   'closed'),
    ('dev-promptworks',     'pw-001', 15, 'Prompt Engineer',                                          'Applied',       NULL,             NULL,            'Remote - Worldwide',             'remote',  'full_time', 120000, 160000, 'USD', 'year',  2,    'open'),
    ('dev-promptworks',     'pw-002', 16, 'Developer Advocate',                                       'DevRel',        'United States',  'Austin',        'Austin, TX',                     'hybrid',  'full_time', NULL,   NULL,   NULL,  NULL,    7,    'open'),
    ('dev-promptworks',     'pw-003', 17, 'Backend Engineer, Evaluations',                            'Platform',      NULL,             NULL,            'Remote - Americas',              'remote',  'full_time', 150000, NULL,   'USD', 'year',  10,   'open'),
    ('dev-promptworks',     'pw-004', 18, 'Head of Sales',                                            'Sales',         'United Kingdom', 'London',        'London, UK',                     'onsite',  'full_time', NULL,   NULL,   NULL,  NULL,    NULL, 'open'),
    ('dev-chainbridge',     'cb-001', 19, 'Senior Solidity Engineer',                                 'Protocol',      NULL,             NULL,            'Remote',                         'remote',  'full_time', 160000, 220000, 'USD', 'year',  1,    'open'),
    ('dev-chainbridge',     'cb-002', 20, 'Smart Contract Auditor',                                   'Security',      NULL,             NULL,            'Remote - Worldwide',             'remote',  'contract',  NULL,   NULL,   NULL,  NULL,    3,    'open'),
    ('dev-chainbridge',     'cb-003', 21, 'Quantitative Researcher, DeFi',                            'Research',      'Singapore',      'Singapore',     'Singapore',                      'onsite',  'full_time', 15000,  20000,  'SGD', 'month', 4,    'open'),
    ('dev-chainbridge',     'cb-004', 22, 'Full Stack Engineer',                                      'Product',       'Portugal',       'Lisbon',        'Lisbon, Portugal',               'hybrid',  'full_time', 70000,  95000,  'EUR', 'year',  6,    'open'),
    ('dev-chainbridge',     'cb-005', 23, 'Community Manager',                                        'Marketing',     NULL,             NULL,            'Remote - APAC',                  'remote',  'full_time', NULL,   NULL,   NULL,  NULL,    NULL, 'open'),
    ('dev-chainbridge',     'cb-006', 24, 'Staff Rust Engineer (Closed Dev Role)',                    'Protocol',      NULL,             NULL,            'Remote',                         'remote',  'full_time', 200000, 260000, 'USD', 'year',  25,   'closed'),
    ('dev-chainbridge',     'cb-007', 25, 'Business Development Lead',                                'BD',            'United Arab Emirates', 'Dubai',   'Dubai, UAE',                     'onsite',  'full_time', NULL,   NULL,   NULL,  NULL,    11,   'open'),
    ('dev-ledgerlabs',      'll-001', 26, 'Blockchain Infrastructure Engineer',                       'Infrastructure', NULL,            NULL,            'Remote - Europe',                'remote',  'full_time', 110000, 150000, 'EUR', 'year',  2,    'open'),
    ('dev-ledgerlabs',      'll-002', 27, 'Site Reliability Engineer',                                'Infrastructure', 'Switzerland',   'Zug',           'Zug, Switzerland',               'onsite',  'full_time', 140000, 170000, 'CHF', 'year',  5,    'open'),
    ('dev-ledgerlabs',      'll-003', 28, 'Zero-Knowledge Cryptography Researcher',                   'Research',      NULL,             NULL,            'Remote',                         'remote',  'full_time', NULL,   NULL,   NULL,  NULL,    8,    'open'),
    ('dev-ledgerlabs',      'll-004', 29, 'Go Engineer, Node Client',                                 'Core',          'United States',  'New York',      'New York, NY',                   'hybrid',  'full_time', 170000, 210000, 'USD', 'year',  13,   'open'),
    ('dev-ledgerlabs',      'll-005', 30, 'Technical Writer',                                         'DevRel',        NULL,             NULL,            'Remote - Worldwide',             'remote',  'part_time', NULL,   NULL,   NULL,  NULL,    NULL, 'open'),
    ('dev-ledgerlabs',      'll-006', 31, 'Security Engineer',                                        'Security',      'Hong Kong',      'Hong Kong',     'Hong Kong',                      'onsite',  'full_time', NULL,   NULL,   NULL,  NULL,    15,   'open'),
    ('dev-ledgerlabs',      'll-007', 32, 'Validator Operations Engineer (Closed Dev Role)',          'Infrastructure', NULL,            NULL,            'Remote',                         'remote',  'full_time', NULL,   NULL,   NULL,  NULL,    40,   'closed'),
    ('dev-engineers-guild', 'eg-001', 33, 'Community Manager',                                        'Community',     NULL,             NULL,            'Remote',                         'remote',  'full_time', 60000,  80000,  'USD', 'year',  3,    'open'),
    ('dev-engineers-guild', 'eg-002', 34, 'Governance Analyst',                                       'Governance',    NULL,             NULL,            'Remote - Worldwide',             'remote',  'contract',  NULL,   NULL,   NULL,  NULL,    9,    'open'),
    ('dev-engineers-guild', 'eg-003', 35, 'Product Manager, DAO Tooling',                             'Product',       'Germany',        'Berlin',        'Berlin, Germany',                'hybrid',  'full_time', 80000,  100000, 'EUR', 'year',  14,   'open'),
    ('dev-engineers-guild', 'eg-004', 36, 'Marketing Lead',                                           'Marketing',     'United States',  'Miami',         'Miami, FL',                      'onsite',  'full_time', NULL,   NULL,   NULL,  NULL,    NULL, 'open'),
    ('dev-engineers-guild', 'eg-005', 37, 'Treasury Operations Associate (Closed Dev Role)',          'Finance',       NULL,             NULL,            'Remote',                         'remote',  'full_time', NULL,   NULL,   NULL,  NULL,    35,   'closed'),
    ('dev-neuralforge',     'nf-009', 38, 'AI Safety Policy Lead',                                    'Policy',        'United States',  'Washington',    'Washington, DC',                 'onsite',  'full_time', NULL,   NULL,   NULL,  NULL,    16,   'open'),
    ('dev-visionstack',     'vs-007', 39, 'MLOps Engineer',                                           'Platform',      NULL,             NULL,            'Remote - Canada',                'remote',  'full_time', 130000, 165000, 'CAD', 'year',  17,   'open'),
    ('dev-promptworks',     'pw-005', 40, 'Solutions Architect',                                      'Sales',         'Japan',          'Tokyo',         'Tokyo, Japan',                   'onsite',  'full_time', NULL,   NULL,   NULL,  NULL,    18,   'open'),
    ('dev-chainbridge',     'cb-008', 41, 'Mobile Wallet Engineer',                                   'Product',       NULL,             NULL,            'Remote',                         'remote',  'full_time', 140000, 180000, 'USD', 'year',  19,   'open'),
    ('dev-ledgerlabs',      'll-008', 42, 'Developer Relations Engineer',                             'DevRel',        'United Kingdom', 'London',        'London, UK',                     'hybrid',  'full_time', NULL,   NULL,   NULL,  NULL,    21,   'open'),
    ('dev-promptworks',     'pw-006', 43, 'Unknown Mode Generalist',                                  'Operations',    NULL,             NULL,            NULL,                             'unknown', NULL,        NULL,   NULL,   NULL,  NULL,    NULL, 'open'),
    ('dev-engineers-guild', 'eg-006', 44, 'Protocol Engineer',                                        'Protocol',      NULL,             NULL,            'Remote',                         'remote',  'full_time', 150000, 190000, 'USD', 'year',  22,   'open'),
    -- Extra Web3 engineering roles so "engineer + Web3" spans more than one page (20 per page).
    ('dev-chainbridge',     'cb-009', 45, 'Backend Engineer, Matching Engine',                        'Exchange',      'Singapore',      'Singapore',     'Singapore',                      'onsite',  'full_time', 12000,  16000,  'SGD', 'month', 23,   'open'),
    ('dev-chainbridge',     'cb-010', 46, 'Frontend Engineer, Trading UI',                            'Product',       NULL,             NULL,            'Remote - Europe',                'remote',  'full_time', 90000,  120000, 'EUR', 'year',  24,   'open'),
    ('dev-chainbridge',     'cb-011', 47, 'Smart Contract Engineer',                                  'Protocol',      NULL,             NULL,            'Remote',                         'remote',  'full_time', NULL,   NULL,   NULL,  NULL,    NULL, 'open'),
    ('dev-ledgerlabs',      'll-009', 48, 'Staff Platform Engineer',                                  'Infrastructure', 'United States', 'Denver',        'Denver, CO',                     'hybrid',  'full_time', 190000, 230000, 'USD', 'year',  26,   'open'),
    ('dev-ledgerlabs',      'll-010', 49, 'Data Engineer, On-chain Analytics',                        'Data',          NULL,             NULL,            'Remote - Americas',              'remote',  'full_time', 130000, 160000, 'USD', 'year',  27,   'open'),
    ('dev-ledgerlabs',      'll-011', 50, 'Embedded Engineer, Hardware Wallet',                       'Hardware',      'France',         'Paris',         'Paris, France',                  'onsite',  'full_time', 75000,  95000,  'EUR', 'year',  28,   'open'),
    ('dev-engineers-guild', 'eg-007', 51, 'Developer Experience Engineer',                            'DevRel',        NULL,             NULL,            'Remote - Worldwide',             'remote',  'full_time', NULL,   NULL,   NULL,  NULL,    29,   'open'),
    ('dev-engineers-guild', 'eg-008', 52, 'Indexer Engineer',                                         'Data',          'Canada',         'Vancouver',     'Vancouver, Canada',              'hybrid',  'full_time', 120000, 150000, 'CAD', 'year',  NULL, 'open'),
    ('dev-chainbridge',     'cb-012', 53, 'QA Automation Engineer',                                   'Quality',       'Poland',         'Warsaw',        'Warsaw, Poland',                 'onsite',  'full_time', NULL,   NULL,   NULL,  NULL,    31,   'open'),
    ('dev-ledgerlabs',      'll-012', 54, 'Cryptography Engineer',                                    'Research',      NULL,             NULL,            'Remote',                         'remote',  'full_time', 180000, 240000, 'USD', 'year',  32,   'open')
) AS v (
    company_slug, ext, ext_num, title, department, country, city, location_raw,
    work_mode, employment_type, salary_min, salary_max, currency, salary_period, days_ago, status
)
JOIN companies c ON c.slug = v.company_slug;

-- Exercise same-title location variants in the browser suite.
INSERT INTO jobs (
    company_id, source, external_job_id, title, department, country, city, location_raw,
    work_mode, employment_type, salary_min, salary_max, currency, salary_period,
    apply_url, published_at, first_seen_at, last_seen_at, status
)
SELECT company_id, source, 'dev-nf-001-london', title, department, 'United Kingdom', 'London', 'London, UK',
       work_mode, employment_type, salary_min, salary_max, currency, salary_period,
       'https://example.com/dev-jobs/nf-001-london', published_at, first_seen_at, last_seen_at, status
FROM jobs WHERE external_job_id = 'dev-nf-001';

-- Fake descriptions provide deterministic JD, translation, skills and visa test coverage.
UPDATE jobs j SET description = CASE WHEN c.industry = 'AI'
    THEN '<p>Develop AI services using Python, SQL and PyTorch. Visa sponsorship available.</p>'
    ELSE '<p>Build blockchain services using Solidity, TypeScript and Rust. No visa sponsorship.</p>' END
FROM companies c WHERE c.id = j.company_id AND c.slug LIKE 'dev-%';

COMMIT;
