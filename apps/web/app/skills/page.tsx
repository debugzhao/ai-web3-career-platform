import type { Metadata } from "next";

import { Nav } from "@/components/terminal";
import { formatNumber } from "@/lib/format";
import { buildHref, parseSearchParams, type RawSearchParams } from "@/lib/search-params";
import { skillHref, parseSkillParams, type SkillFilters } from "@/lib/skill-params";
import { getSkillProfile, type SkillProfile } from "@/lib/skills";
import { CATEGORIES, CATEGORY_KEYS, SENIORITIES, SENIORITY_KEYS } from "@/lib/taxonomy";

export const metadata: Metadata = {
  title: "技能画像 · AI × Web3 岗位检索",
  description: "按职能、行业和职级统计在招岗位 JD 中最常出现的技术栈，看清一类岗位最常要求什么。",
};

// Shares depend on the query string and on fresh syncs.
export const dynamic = "force-dynamic";

const TOP_N = 30;
/** Below this many roles a share swings a lot with one posting; the page says so. */
const SMALL_SAMPLE = 30;
/** A skill this many times more common than site-wide is marked as distinctive for the scope. */
const DISTINCTIVE_LIFT = 2;

function share(n: number, whole: number): number {
  return whole ? n / whole : 0;
}

function pctText(x: number): string {
  return `${(x * 100).toFixed(1)}%`;
}

/** Link to the job board with the same scope, so users can read the postings behind the numbers. */
function jobsHref(f: SkillFilters): string {
  const base = parseSearchParams({});
  return buildHref(base, {
    q: f.q,
    industry: f.industry,
    categories: f.category ? [f.category] : [],
    seniorities: f.seniority ? [f.seniority] : [],
  });
}

function Pill({ on, href, children, testId }: { on: boolean; href: string; children: React.ReactNode; testId?: string }) {
  return (
    <a className={`pill ${on ? "on" : ""}`} href={href} aria-pressed={on} data-testid={testId}>
      {children}
    </a>
  );
}

function SkillRail({ filters }: { filters: SkillFilters }) {
  return (
    <aside className="rail" aria-label="筛选">
      <div className="rg">
        <h4>职能</h4>
        <div className="pills">
          <Pill on={filters.category === null} href={skillHref(filters, { category: null })} testId="skill-cat-all">
            全部
          </Pill>
          {CATEGORY_KEYS.map((k) => (
            <Pill key={k} on={filters.category === k} href={skillHref(filters, { category: k })} testId={`skill-cat-${k}`}>
              {CATEGORIES[k]}
            </Pill>
          ))}
        </div>
      </div>
      <div className="rg">
        <h4>
          行业
          {filters.industry && <a href={skillHref(filters, { industry: null })}>清除</a>}
        </h4>
        <div className="pills">
          {(["AI", "Web3"] as const).map((ind) => (
            <Pill
              key={ind}
              on={filters.industry === ind}
              href={skillHref(filters, { industry: filters.industry === ind ? null : ind })}
              testId={`skill-industry-${ind}`}
            >
              {ind}
            </Pill>
          ))}
        </div>
      </div>
      <div className="rg">
        <h4>
          职级
          {filters.seniority && <a href={skillHref(filters, { seniority: null })}>清除</a>}
        </h4>
        <div className="pills">
          {SENIORITY_KEYS.map((k) => (
            <Pill
              key={k}
              on={filters.seniority === k}
              href={skillHref(filters, { seniority: filters.seniority === k ? null : k })}
              testId={`skill-level-${k}`}
            >
              {SENIORITIES[k]}
            </Pill>
          ))}
        </div>
      </div>
    </aside>
  );
}

function scopeLabel(f: SkillFilters): string {
  const parts = [f.industry, f.category ? CATEGORIES[f.category] : "全部职能", f.seniority ? SENIORITIES[f.seniority] : null];
  if (f.q) parts.push(`标题含“${f.q}”`);
  return parts.filter(Boolean).join(" · ");
}

function SkillTable({ profile }: { profile: SkillProfile }) {
  const { scope, site } = profile;
  const siteShare = new Map(site.skills.map((s) => [s.skill, share(s.n, site.roles)]));
  const rows = scope.skills.slice(0, TOP_N);
  const maxShare = share(rows[0]?.n ?? 0, scope.roles) || 1;
  return (
    <table className="skills" data-testid="skill-table">
      <thead>
        <tr>
          <th className="c-rank">#</th>
          <th className="c-skill">技能</th>
          <th className="c-share">提到它的岗位占比</th>
          <th className="c-site" title="全站所有在招岗位中的占比">全站</th>
          <th className="c-lift" title="本范围占比 ÷ 全站占比">相对全站</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((s, i) => {
          const mine = share(s.n, scope.roles);
          const base = siteShare.get(s.skill) ?? 0;
          const lift = base ? mine / base : 0;
          const distinctive = lift >= DISTINCTIVE_LIFT;
          return (
            <tr key={s.skill} data-testid="skill-row" data-skill={s.skill} data-n={s.n} data-share={mine.toFixed(4)}>
              <td className="c-rank">{i + 1}</td>
              <td className="c-skill">{s.skill}</td>
              <td className="c-share">
                <div className="share-cell">
                  <div className="sbar">
                    <i style={{ width: `${(mine / maxShare) * 100}%` }} />
                  </div>
                  <span className="sval">
                    {pctText(mine)}
                    <small>{formatNumber(s.n)} 个</small>
                  </span>
                </div>
              </td>
              <td className="c-site">{pctText(base)}</td>
              <td className={`c-lift ${distinctive ? "hi" : ""}`} title={distinctive ? "明显高于全站，是这类岗位的特征技能" : undefined}>
                {lift ? `×${lift.toFixed(1)}` : "—"}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

export default async function SkillsPage({ searchParams }: { searchParams: Promise<RawSearchParams> }) {
  const filters = parseSkillParams(await searchParams);
  const profile = await getSkillProfile(filters).catch((err: unknown): SkillProfile | null => {
    // Log a short reason server-side only; never echo details (or connection info) to the page.
    console.error(`[skills] profile failed: ${err instanceof Error ? `${err.name}: ${err.message}` : String(err)}`);
    return null;
  });

  return (
    <>
      <header className="top">
        <a className="brand" href="/">
          <i />
          <span>AI×WEB3 / JOBS</span>
        </a>
        <Nav current="skills" />
        <form className="cmd" action="/skills" method="get" role="search">
          <span aria-hidden>›</span>
          <input
            type="search"
            name="q"
            defaultValue={filters.q}
            placeholder="按职位标题缩小范围，例如 backend"
            aria-label="职位标题关键词"
            autoComplete="off"
            maxLength={500}
          />
          {filters.category !== "eng" && <input type="hidden" name="cat" value={filters.category ?? "all"} />}
          {filters.industry && <input type="hidden" name="industry" value={filters.industry} />}
          {filters.seniority && <input type="hidden" name="level" value={filters.seniority} />}
          <button type="submit">统计</button>
        </form>
      </header>
      <div className="main">
        <SkillRail filters={filters} />
        <section className="board">
          {profile === null ? (
            <div role="alert" data-testid="db-error" className="notice err">
              <b>暂时无法加载技能数据</b>
              数据库暂不可用，请稍后刷新重试。
            </div>
          ) : (
            <>
              <div className="bar">
                <div className="n" data-testid="skill-roles" data-roles={profile.scope.roles}>
                  {formatNumber(profile.scope.roles)}
                  <small>
                    个岗位 · {scopeLabel(filters)} · {pctText(share(profile.scope.withSkills, profile.scope.roles))} 识别出技能
                  </small>
                </div>
                {filters.q && (
                  <div className="chips">
                    <a className="chip" href={skillHref(filters, { q: "" })} title="移除这个条件">
                      <span>“{filters.q}”</span>
                      <i>×</i>
                    </a>
                  </div>
                )}
                <a className="to-jobs" href={jobsHref(filters)}>
                  查看这些岗位 →
                </a>
              </div>
              {profile.scope.roles === 0 ? (
                <div data-testid="skill-empty" className="notice">
                  <b>这个范围内没有岗位</b>
                  试试放宽筛选条件，或 <a href="/skills">回到默认视图</a>。
                </div>
              ) : (
                <>
                  {profile.scope.roles < SMALL_SAMPLE && (
                    <div className="alert unv skill-alert" data-testid="small-sample">
                      样本只有 {profile.scope.roles} 个岗位，占比会因个别岗位大幅波动，仅供参考。
                    </div>
                  )}
                  {profile.scope.skills.length === 0 ? (
                    <div className="notice">
                      <b>这些岗位的 JD 里没有识别出技术栈</b>
                      非技术岗位通常不列具体技术。
                    </div>
                  ) : (
                    <SkillTable profile={profile} />
                  )}
                </>
              )}
              <div className="method">
                <h5>统计口径</h5>
                <ul>
                  <li>范围：开放和未确认、且有 JD 正文的岗位；同一家公司同一标题的多条招聘算一个岗位。</li>
                  <li>占比 = JD 或标题里提到该技能的岗位数 ÷ 范围内岗位总数。「相对全站」≥ ×{DISTINCTIVE_LIFT} 的标绿，表示是这类岗位的特征技能。</li>
                  <li>技能按关键词词表识别，<b>不区分「必须」和「加分」</b>，每个岗位最多记 8 项，个别词可能误识别。</li>
                </ul>
              </div>
            </>
          )}
        </section>
      </div>
    </>
  );
}
