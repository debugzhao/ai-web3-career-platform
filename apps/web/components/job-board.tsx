"use client";

// Job table plus the detail drawer. Rows render from server-fetched data; the drawer loads the
// JD text, skills and extra sources from /api/jobs/[id] when opened. Times are relative to `now`
// from the server so server and client renders match.

import { useCallback, useEffect, useState } from "react";

import {
  ago,
  ageShort,
  annualUSD,
  formatDate,
  formatLocation,
  formatSalaryCompact,
  formatUSD,
  logoUrl,
  safeExternalUrl,
  workModeLabel,
} from "@/lib/format";
import type { JobDetail, JobListItem, JobVariant, PayBand } from "@/lib/jobs";
import { STATUS_LABELS, VISA_LABELS, isOfficialSource, outboundRel, sourceKind, sourceLabel } from "@/lib/taxonomy";

import { JobDescription } from "./job-description";

const MAX_PAY = 600000;
const GRID = [100000, 200000, 300000, 400000, 500000];
const FRESH_HOURS = 12;
/** Open jobs published this long ago are still on the official page, but have been listed for a while. */
const LONG_RUNNING_DAYS = 90;
const LONG_RUNNING_TITLE = `发布超过 ${LONG_RUNNING_DAYS} 天，官方页面仍在招。可能是长期招聘的岗位，也可能已经招满但还没下架`;
const SOURCE_KIND_LABELS: Record<string, string> = {
  official: "官方来源",
  platform: "招聘平台 · 第三方未验证",
  community: "社区 · 第三方未验证",
};

export interface SortHeader {
  key: string;
  label: string;
  href: string | null;
  on: boolean;
  dir: "asc" | "desc";
}

function pos(v: number): number {
  return (Math.min(v, MAX_PAY) / MAX_PAY) * 100;
}

function bandLabel(job: JobListItem): string {
  return `${job.industry} · ${job.sub_industry ?? "其他"}`;
}

function modeText(job: Pick<JobListItem, "work_mode" | "remote_scope">): string {
  return `${workModeLabel(job.work_mode)}${job.remote_scope ? ` · ${job.remote_scope}` : ""}`;
}

/** Distinct locations across the postings merged into a row, in list order. */
function variantLocations(variants: JobVariant[]): string[] {
  return [...new Set(variants.map((v) => formatLocation(v)))];
}

/** Location cell text: the single location, or the first one plus how many more there are. */
function locationText(job: JobListItem): string {
  const places = job.variants ? variantLocations(job.variants) : [];
  return places.length > 1 ? `${places[0]} 等 ${places.length} 个地点` : formatLocation(job);
}

function Logo({ job }: { job: JobListItem }) {
  const src = logoUrl(job.company_website);
  const [failed, setFailed] = useState(false);
  return (
    <div className="lg" aria-hidden>
      {src && !failed ? (
        <img src={src} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(true)} />
      ) : (
        job.company_name.slice(0, 1).toUpperCase()
      )}
    </div>
  );
}

function PayCell({ job }: { job: JobListItem }) {
  const v = annualUSD(job);
  const text = formatSalaryCompact(job);
  return (
    <>
      <div className={`track ${v ? "" : "empty"}`}>
        {GRID.map((x) => (
          <i key={x} className="g" style={{ left: `${pos(x)}%` }} />
        ))}
        {v && <i className="seg" style={{ left: `${pos(v[0])}%`, width: `${Math.max(1.5, pos(v[1]) - pos(v[0]))}%` }} />}
      </div>
      <div className={`payv ${text ? "" : "na"}`} title={text && !v ? "非美元或周期不明，不参与年化刻度" : undefined}>
        {text ?? "未公开"}
      </div>
    </>
  );
}

function SortTh({ h, children }: { h: SortHeader; children?: React.ReactNode }) {
  const label = (
    <>
      {h.label}
      {h.on && <span className="arr">{h.dir === "desc" ? "↓" : "↑"}</span>}
    </>
  );
  return (
    <th className={h.on ? "on" : ""} aria-sort={h.on ? (h.dir === "desc" ? "descending" : "ascending") : undefined}>
      {h.href ? <a href={h.href}>{label}</a> : label}
      {children}
    </th>
  );
}

/** Still open, but published more than LONG_RUNNING_DAYS ago. Jobs without a publish date are never marked. */
function isLongRunning(j: Pick<JobListItem, "status" | "published_at">, now: string): boolean {
  if (j.status !== "open" || !j.published_at) return false;
  return new Date(now).getTime() - new Date(j.published_at).getTime() > LONG_RUNNING_DAYS * 86400e3;
}

function subline(j: JobListItem): React.ReactNode {
  if (j.status === "unverified") return <em> · 未确认 · 来自 {sourceLabel(j.source)}</em>;
  if (j.status === "closed") return " · 已关闭";
  const level = j.seniority && j.seniority !== "未标注" ? j.seniority : null;
  return level ? ` · ${level}` : j.department ? ` · ${j.department}` : "";
}

export function JobBoard({
  jobs,
  now,
  headers,
  payBands,
}: {
  jobs: JobListItem[];
  now: string;
  headers: Record<"company" | "pay" | "published" | "seen", SortHeader>;
  payBands: Record<string, PayBand>;
}) {
  const [selId, setSelId] = useState<string | null>(null);
  const sel = jobs.find((j) => j.job_id === selId) ?? null;
  const close = useCallback(() => setSelId(null), []);

  useEffect(() => {
    if (!selId) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selId, close]);

  return (
    <div className={sel ? "open" : ""}>
      <table className="jobs">
        <colgroup>
          <col style={{ width: 44 }} />
          <col />
          <col style={{ width: 128 }} />
          <col style={{ width: "18%" }} />
          <col style={{ width: "22%" }} />
          <col style={{ width: 76 }} />
          <col style={{ width: 76 }} />
        </colgroup>
        <thead>
          <tr>
            <th>
              <span className="sr-only">状态</span>
            </th>
            <SortTh h={headers.company} />
            <th>赛道</th>
            <th>地点 · 办公方式</th>
            <SortTh h={headers.pay}>
              <div className="axis">
                <span>0</span>
                <span>200k</span>
                <span>400k</span>
                <span>600k</span>
              </div>
            </SortTh>
            <SortTh h={headers.published} />
            <SortTh h={headers.seen} />
          </tr>
        </thead>
        <tbody data-testid="job-list">
          {jobs.map((j) => {
            const fresh =
              j.published_at && (new Date(now).getTime() - new Date(j.published_at).getTime()) / 3600e3 < FRESH_HOURS;
            const longRunning = isLongRunning(j, now);
            return (
              <tr
                key={j.job_id}
                className={`r ${j.status} ${selId === j.job_id ? "sel" : ""}`}
                onClick={() => setSelId(j.job_id)}
                data-testid="job-item"
                data-job-id={j.job_id}
                data-industry={j.industry}
                data-variants={j.variant_count}
                data-work-mode={j.work_mode}
                data-countries={(j.countries ?? []).join(",")}
                data-status={j.status}
                data-category={j.job_category ?? ""}
                data-seniority={j.seniority ?? ""}
                data-visa={j.visa_sponsorship}
                data-apply-url={safeExternalUrl(j.apply_url) ?? ""}
                data-published={j.published_at ? formatDate(j.published_at) : "—"}
                data-long-running={longRunning ? "1" : undefined}
              >
                <td className="c-st">
                  <i className={`st ${j.status}`} title={STATUS_LABELS[j.status]} />
                </td>
                <td className="c-role">
                  <div className="role">
                    <Logo job={j} />
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <button type="button" className="role-t" data-testid="job-title" onClick={() => setSelId(j.job_id)}>
                        {j.title}
                      </button>
                      <span className="role-s">
                        <span data-testid="job-company">{j.company_name}</span>
                        {subline(j)}
                        {j.variant_count > 1 && (
                          <b className="merged" title="这家公司用同一个标题发布了多条招聘，已合并显示">
                            {j.variant_count} 条招聘
                          </b>
                        )}
                      </span>
                    </div>
                  </div>
                </td>
                <td className="c-sec">
                  <div className="sec">
                    {j.industry}
                    <small>{j.sub_industry ?? "—"}</small>
                  </div>
                </td>
                <td className="c-loc">
                  <div className="loc" title={j.variants ? variantLocations(j.variants).join("\n") : undefined}>
                    {locationText(j)}
                    <small className={j.work_mode === "remote" ? "rm" : ""}>{modeText(j)}</small>
                  </div>
                </td>
                <td className="c-pay">
                  <PayCell job={j} />
                </td>
                <td className="c-pub">
                  <span className={`t ${fresh ? "fresh" : ""}`} title={formatDate(j.published_at)}>
                    {ageShort(j.published_at, now)}
                  </span>
                  {longRunning && (
                    <small className="long" data-testid="long-running" title={LONG_RUNNING_TITLE}>
                      长期招聘
                    </small>
                  )}
                </td>
                <td className="c-ver">
                  <span className="t" title="最近一次在来源页面看到这个职位">
                    {ageShort(j.last_seen_at, now)}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="scrim" onClick={close} />
      <aside className="drawer" aria-label="职位详情" aria-hidden={!sel} role="dialog">
        {sel && <Detail key={sel.job_id} job={sel} now={now} band={payBands[bandLabel(sel)]} onClose={close} />}
      </aside>
    </div>
  );
}

type DetailState = { status: "loading" } | { status: "error" } | { status: "ready"; data: JobDetail };

function useJobDetail(jobId: string): DetailState {
  const [state, setState] = useState<DetailState>({ status: "loading" });
  useEffect(() => {
    const ctrl = new AbortController();
    fetch(`/api/jobs/${jobId}`, { signal: ctrl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((data: JobDetail) => setState({ status: "ready", data }))
      .catch((err) => {
        if (!ctrl.signal.aborted) setState({ status: "error" });
        return err;
      });
    return () => ctrl.abort();
  }, [jobId]);
  return state;
}

function Detail({ job, now, band, onClose }: { job: JobListItem; now: string; band?: PayBand; onClose: () => void }) {
  const detail = useJobDetail(job.job_id);
  const official = isOfficialSource(job.source);
  const kind = sourceKind(job.source);
  const rel = outboundRel(job.source);
  const srcName = sourceLabel(job.source);
  const href = safeExternalUrl(job.apply_url);
  const me = annualUSD(job);
  const text = formatSalaryCompact(job);
  const hasBand = Boolean(band && band.n >= 3);
  const extra = detail.status === "ready" ? detail.data.sources : [];

  const events = [
    job.published_at && {
      at: job.published_at,
      cls: official ? "" : kind,
      t: official ? `发布在 ${srcName} 官方招聘页` : `发布在 ${srcName}`,
      d: SOURCE_KIND_LABELS[kind],
    },
    ...extra.map((s) => ({
      at: s.first_seen_at,
      cls: s.kind,
      t: `出现在 ${s.label}`,
      d: SOURCE_KIND_LABELS[s.kind],
      href: (s.url && safeExternalUrl(s.url)) || undefined,
      rel: outboundRel(s.source),
    })),
    { at: job.first_seen_at, cls: "seen", t: "首次被本站采集", d: official ? "官方来源每 6 小时完整同步一次" : kind === "platform" ? "招聘平台每 6 小时同步一次" : "社区来源每 6 小时同步一次" },
    job.status === "open"
      ? { at: job.last_seen_at, cls: "", t: "官方页面确认仍在招", d: "最近一次完整同步" }
      : job.status === "unverified"
        ? { at: job.last_seen_at, cls: "community", t: "仍未找到官方来源", d: "官方页面出现后会自动合并" }
        : {
            at: job.updated_at,
            cls: "gone",
            t: official ? "官方页面下架" : kind === "platform" ? "平台岗位长期未更新" : "社区帖子长期未更新",
            d: official ? "连续两次完整同步缺失" : kind === "platform" ? "超过 30 天未再出现" : "超过 60 天未再出现",
          },
  ]
    .filter((e): e is { at: Date; cls: string; t: string; d: string; href?: string; rel?: string } => Boolean(e))
    .sort((a, b) => new Date(b.at).getTime() - new Date(a.at).getTime());

  const applyLabel = official ? `去 ${srcName} 官方页面申请` : "查看原帖";
  const jd = detail.status === "ready" ? detail.data.description_text : null;

  return (
    <>
      <div className="dh">
        <div className="dh-top">
          <Logo job={job} />
          <div>
            <b>{job.company_name}</b>
            <span>
              {job.industry}
              {job.sub_industry ? ` · ${job.sub_industry}` : ""}
              {job.company_open > 0 ? ` · ${job.company_open} 个开放职位` : ""}
            </span>
          </div>
          <button type="button" className="x" onClick={onClose} aria-label="关闭详情">
            ✕
          </button>
        </div>
        <h2>{job.title}</h2>
        <div className="badges">
          <span className={`bd ${job.status}`}>
            <i className={`st ${job.status}`} />
            {STATUS_LABELS[job.status]}
          </span>
          <span className="bd">{official ? "官方来源" : "第三方未验证"}</span>
          {job.seniority && job.seniority !== "未标注" && <span className="bd">{job.seniority}</span>}
          {job.job_category && <span className="bd">{job.job_category}</span>}
          {isLongRunning(job, now) && (
            <span className="bd long" title={LONG_RUNNING_TITLE}>
              长期招聘
            </span>
          )}
        </div>
        <div className="apply">
          {job.status !== "closed" && href ? (
            <a className="go" data-testid="apply-link" href={href} target="_blank" rel={rel}>
              {applyLabel}
            </a>
          ) : (
            <span className="go" aria-disabled="true">
              {job.status === "closed" ? "已停止招聘" : "申请链接无效"}
            </span>
          )}
        </div>
      </div>
      <div className="db">
        {job.status === "unverified" && (
          <div className="alert unv">
            这条职位只出现在 {srcName}，{job.company_name} 的官方招聘页还没找到。投递前先核实发布者，不要预付任何费用或提供证件。
          </div>
        )}
        {job.status === "closed" && <div className="alert">职位已下架，信息保留供参考。</div>}
        <div className="blk">
          <h5>
            薪资
            <span>{hasBand ? "对比同赛道的公开薪资" : ""}</span>
          </h5>
          {me ? (
            <>
              <div className="cmp">
                {hasBand && <i className="band" style={{ left: `${pos(band!.p25)}%`, width: `${pos(band!.p75) - pos(band!.p25)}%` }} />}
                <i className="me" style={{ left: `${pos(me[0])}%`, width: `${Math.max(1.5, pos(me[1]) - pos(me[0]))}%` }} />
                <span className="tip" style={{ left: `${Math.min(86, Math.max(14, (pos(me[0]) + pos(me[1])) / 2))}%` }}>
                  {text}
                </span>
                {[0, 200000, 400000, 600000].map((x) => (
                  <span key={x} className="lab" style={{ left: `${pos(x)}%` }}>
                    {x / 1000}k
                  </span>
                ))}
              </div>
              {hasBand && (
                <div className="cmp-note">
                  <i />
                  {bandLabel(job)} 公开区间 {formatUSD(band!.p25)}–{formatUSD(band!.p75).slice(1)}（中间 50%，样本 {band!.n} 个）
                </div>
              )}
            </>
          ) : (
            <div className="cmp-note">
              {text ? (
                <>
                  <b>{text}</b>　非美元薪资不参与年化对比。
                </>
              ) : (
                "该职位没有公开薪资。"
              )}
              {hasBand &&
                `同赛道 ${bandLabel(job)} 的公开薪资中间 50% 在 ${formatUSD(band!.p25)}–${formatUSD(band!.p75).slice(1)} / 年（样本 ${band!.n} 个）。`}
            </div>
          )}
        </div>
        <div className="blk">
          <h5>关键信息</h5>
          <dl className="kv">
            {[
              ["地点", formatLocation(job)],
              ["办公方式", modeText(job)],
              ["签证支持", VISA_LABELS[job.visa_sponsorship] ?? "未说明"],
              ["雇佣类型", job.employment_type ?? "未注明"],
              ["发布于", formatDate(job.published_at)],
              ["最近确认", ago(job.last_seen_at, now)],
            ].map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd data-testid={k === "最近确认" ? "job-last-seen" : undefined}>{v}</dd>
              </div>
            ))}
          </dl>
        </div>
        {job.variants && job.variants.length > 1 && (
          <div className="blk">
            <h5>
              同名招聘
              <span>{job.company_name} 用这个标题发布了 {job.variants.length} 条，各有独立的申请页</span>
            </h5>
            <ul className="variants" data-testid="job-variants">
              {job.variants.map((v) => {
                const vHref = job.status !== "closed" ? safeExternalUrl(v.apply_url) : null;
                const body = (
                  <>
                    <span className="v-loc">{formatLocation(v)}</span>
                    <small className={v.work_mode === "remote" ? "rm" : ""}>{modeText(v)}</small>
                    <time title={v.published_at ? formatDate(new Date(v.published_at)) : undefined}>
                      {ageShort(v.published_at, now)}
                    </time>
                  </>
                );
                return (
                  <li key={v.job_id} className={v.job_id === job.job_id ? "cur" : ""}>
                    {vHref ? (
                      <a data-testid="variant-link" href={vHref} target="_blank" rel={outboundRel(v.source)}>
                        {body}
                        <i aria-hidden>↗</i>
                      </a>
                    ) : (
                      <span>{body}</span>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        )}
        <div className="blk">
          <h5>
            来源与状态记录
            <span data-testid="job-source">
              {1 + extra.length} 个来源{extra.length ? " · 已合并" : ""}
            </span>
          </h5>
          <div>
            {events.map((e) => (
              <div key={`${e.t}-${String(e.at)}`} className={`ev ${e.cls}`}>
                <time>{ageShort(e.at, now)} 前</time>
                <i className="n" />
                <div>
                  {e.href ? (
                    <a href={e.href} target="_blank" rel={e.rel}>
                      {e.t}
                    </a>
                  ) : (
                    e.t
                  )}
                  <small>{e.d}</small>
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="blk">
          <h5>技能</h5>
          {detail.status === "ready" ? (
            detail.data.skills.length ? (
              <div className="tags" data-testid="job-skills">
                {detail.data.skills.map((s) => (
                  <span key={s}>{s}</span>
                ))}
              </div>
            ) : (
              <p className="muted-note">职位描述里没有识别到常见技术关键词。</p>
            )
          ) : (
            <p className="muted-note">{detail.status === "loading" ? "加载中…" : "暂时无法加载"}</p>
          )}
        </div>
        <div className="blk">
          <h5>
            职位描述<span>来自{official ? `${srcName} 官方页面` : srcName}</span>
          </h5>
          {detail.status === "loading" && <p className="muted-note">加载中…</p>}
          {detail.status === "error" && <p className="muted-note">暂时无法加载职位描述，请到原页面查看。</p>}
          {detail.status === "ready" &&
            (jd ? (
              <JobDescription jobId={job.job_id} text={jd} />
            ) : (
              <p className="muted-note">
                来源没有提供职位描述
                {href && job.status !== "closed" ? (
                  <>
                    ，请到{" "}
                    <a href={href} target="_blank" rel={rel} style={{ color: "var(--open)" }}>
                      {official ? `${srcName} 官方页面` : "原帖"}
                    </a>{" "}
                    查看。
                  </>
                ) : (
                  "。"
                )}
              </p>
            ))}
        </div>
      </div>
    </>
  );
}
