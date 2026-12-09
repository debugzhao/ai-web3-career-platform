#!/usr/bin/env node
// harness.mjs —— 长时程任务 harness 文档的状态工具（零依赖，Node ≥ 18）
//
// 设计要点：
// - 任务状态只存在每张任务卡的 ```task 块里，这是唯一事实来源；
//   「进度总览」由本脚本根据任务块生成，任何人都不手写计数，避免多处状态互相矛盾。
// - claim / set 在写回文件之前先校验，校验不过就拒绝写入——完成门槛由脚本强制，
//   而不是依赖执行者自觉。
//
// 用法：
//   node harness.mjs check <file> [--git]        校验，有错误时退出码 1
//   node harness.mjs sync  <file>                重新生成进度总览
//   node harness.mjs next  <file> [--limit N]    列出可认领任务（按优先级排序）
//   node harness.mjs claim <file> <id> --owner <名字> [--hours 4]
//   node harness.mjs set   <file> <id> key=value ... --actor <名字> [--note "说明"]

import { readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { pathToFileURL } from 'node:url';

export const STATUSES = ['todo', 'doing', 'blocked', 'verifying', 'done', 'dropped'];
export const STATUS_LABELS = {
  todo: '未开始',
  doing: '进行中',
  blocked: '阻塞',
  verifying: '待验证',
  done: '已完成',
  dropped: '已取消',
};
export const PRIORITIES = ['P0', 'P1', 'P2', 'P3'];
const REQUIRED_KEYS = ['id', 'priority', 'deps', 'status', 'attempts', 'max_attempts', 'timebox'];
const TASK_ID = /^[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+$/;
const EMPTY_TEXT = new Set(['', '-', '—', '待填', '（待填）', '(待填)']);

export const OVERVIEW_START = '<!-- harness:overview:start -->';
export const OVERVIEW_END = '<!-- harness:overview:end -->';
export const LOG_END = '<!-- harness:log:end -->';

// ---------- 解析 ----------

export function parseValue(raw) {
  const v = raw.trim();
  if (v === '' || v === '-' || v === '~' || v === 'null') return null;
  if (v.startsWith('[') && v.endsWith(']')) {
    const inner = v.slice(1, -1).trim();
    return inner === '' ? [] : inner.split(',').map((s) => s.trim()).filter(Boolean);
  }
  if (v === 'true') return true;
  if (v === 'false') return false;
  if (/^-?\d+$/.test(v)) return Number(v);
  return v.replace(/^(['"])(.*)\1$/, '$2');
}

// 行内注释必须是「空白 + # + 空白」，这样 `等待 #123 修复` 这类值不会被误删
function stripComment(line) {
  return line.replace(/\s+#\s.*$/, '').replace(/\s+#$/, '').trimEnd();
}

export function parseBlock(body) {
  const data = {};
  const errors = [];
  body.split('\n').forEach((line, i) => {
    const s = stripComment(line);
    if (!s.trim() || s.trim().startsWith('#')) return;
    const m = s.match(/^\s*([a-z_][a-z0-9_]*)\s*:\s*(.*)$/);
    if (!m) {
      errors.push(`第 ${i + 1} 行无法解析：${line.trim()}`);
      return;
    }
    data[m[1]] = parseValue(m[2]);
  });
  return { data, errors };
}

const asList = (v) => (v == null ? [] : Array.isArray(v) ? v : [String(v)]);

export function parseHarness(text) {
  const lines = text.split('\n');
  const errors = [];
  const headings = [];
  const blocks = [];
  let fence = null;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (fence) {
      if (/^\s*```+\s*$/.test(line)) {
        blocks.push({ ...fence, end: i, body: lines.slice(fence.start + 1, i).join('\n') });
        fence = null;
      }
      continue;
    }
    const open = line.match(/^\s*```+\s*([\w-]*)\s*$/);
    if (open) {
      fence = { lang: open[1], start: i, heading: headings.length - 1 };
      continue;
    }
    const h = line.match(/^(#{1,6})\s+(.*)$/);
    if (h) headings.push({ level: h[1].length, text: h[2].trim(), line: i });
  }
  if (fence) errors.push(`第 ${fence.start + 1} 行的代码块没有闭合`);

  const metaBlock = blocks.find((b) => b.lang === 'harness');
  const meta = metaBlock ? parseBlock(metaBlock.body).data : {};

  const tasks = [];
  for (const b of blocks.filter((x) => x.lang === 'task')) {
    const { data, errors: blockErrors } = parseBlock(b.body);
    const h = headings[b.heading];
    const headingId = h ? h.text.split(/\s+/)[0] : null;
    if (!h || !TASK_ID.test(headingId)) {
      errors.push(`第 ${b.start + 1} 行的 task 块上方没有「#### <任务ID> 标题」形式的任务标题`);
      continue;
    }
    // 任务卡范围：从标题到下一个同级或更高级标题
    const next = headings.slice(b.heading + 1).find((x) => x.level <= h.level);
    const cardEnd = next ? next.line : lines.length;
    tasks.push({
      id: headingId,
      title: h.text.slice(headingId.length).trim(),
      headingLine: h.line,
      cardEnd,
      blockStart: b.start,
      blockEnd: b.end,
      fields: data,
      blockErrors,
      cardText: lines.slice(h.line, cardEnd).join('\n'),
    });
  }

  const overviewStart = lines.findIndex((l) => l.trim() === OVERVIEW_START);
  const overviewEnd = lines.findIndex((l) => l.trim() === OVERVIEW_END);
  const overview =
    overviewStart >= 0 && overviewEnd > overviewStart
      ? lines.slice(overviewStart + 1, overviewEnd).join('\n')
      : null;

  return { lines, meta, tasks, errors, overview, hasLogEnd: lines.some((l) => l.trim() === LOG_END) };
}

// 从任务卡正文里取某个「- **标签**：」字段的文字（到下一个加粗标签为止）
export function cardSection(cardText, label) {
  const lines = cardText.split('\n');
  const start = lines.findIndex((l) => new RegExp(`^\\s*-\\s*\\*\\*${label}\\*\\*`).test(l));
  if (start < 0) return null;
  const first = lines[start].replace(new RegExp(`^\\s*-\\s*\\*\\*${label}\\*\\*\\s*[:：]?\\s*`), '');
  const rest = [];
  for (const l of lines.slice(start + 1)) {
    if (/^\s*-\s*\*\*[^*]+\*\*/.test(l) || /^#{1,6}\s/.test(l)) break;
    rest.push(l);
  }
  return [first, ...rest].join('\n').trim();
}

export function parseMilestones(meta) {
  return asList(meta.milestones).map((s) => {
    const [id, w] = String(s).split(':').map((x) => x.trim());
    return { id, weight: Number(w) || 0 };
  });
}

// ---------- 校验 ----------

function findCycle(byId) {
  const state = new Map();
  const stack = [];
  const visit = (id) => {
    if (state.get(id) === 'done') return null;
    if (state.get(id) === 'visiting') return [...stack.slice(stack.indexOf(id)), id];
    state.set(id, 'visiting');
    stack.push(id);
    for (const d of asList(byId.get(id)?.fields.deps)) {
      if (!byId.has(d)) continue;
      const c = visit(d);
      if (c) return c;
    }
    stack.pop();
    state.set(id, 'done');
    return null;
  };
  for (const id of byId.keys()) {
    const c = visit(id);
    if (c) return c;
  }
  return null;
}

const isDate = (v) => v != null && !Number.isNaN(new Date(String(v)).getTime());

export function validate(model, { now = new Date(), gitCheck = null } = {}) {
  const errors = [...model.errors];
  const warnings = [];
  const byId = new Map();
  const allowSelfVerify = model.meta.allow_self_verify === true;
  const milestoneIds = new Set(parseMilestones(model.meta).map((m) => m.id));

  if (!Object.keys(model.meta).length) errors.push('缺少 ```harness 元信息块');
  if (model.overview == null) errors.push(`缺少进度总览标记 ${OVERVIEW_START} / ${OVERVIEW_END}`);
  if (!model.hasLogEnd) errors.push(`缺少执行日志结束标记 ${LOG_END}`);
  if (!model.tasks.length) errors.push('文档里没有任何任务卡');

  for (const t of model.tasks) {
    if (byId.has(t.id)) errors.push(`${t.id}：任务 ID 重复`);
    byId.set(t.id, t);
  }

  for (const t of model.tasks) {
    const f = t.fields;
    const e = (msg) => errors.push(`${t.id}：${msg}`);
    t.blockErrors.forEach((x) => e(`task 块${x}`));
    for (const k of REQUIRED_KEYS) if (!(k in f)) e(`task 块缺少字段 ${k}`);
    if (f.id != null && f.id !== t.id) e(`task 块里的 id（${f.id}）与标题不一致`);
    if (f.priority != null && !PRIORITIES.includes(f.priority)) e(`priority 只能是 ${PRIORITIES.join(' / ')}`);
    if (!STATUSES.includes(f.status)) e(`status 只能是 ${STATUSES.join(' / ')}`);
    if (f.milestone != null && milestoneIds.size && !milestoneIds.has(f.milestone))
      e(`里程碑 ${f.milestone} 没有在元信息 milestones 中定义`);

    const deps = asList(f.deps);
    for (const d of deps) if (!byId.has(d)) e(`依赖的任务 ${d} 不存在`);

    const acceptance = cardSection(t.cardText, '验收标准');
    if (acceptance == null || !/^\s*\d+\.\s+\S/m.test(acceptance)) e('缺少编号列出的「验收标准」');
    if (cardSection(t.cardText, '验证方式') == null) e('缺少「验证方式」');
    if (cardSection(t.cardText, '完成证据') == null) e('缺少「完成证据」');

    const depsDone = deps.every((d) => byId.get(d)?.fields.status === 'done');
    const pendingDeps = deps.filter((d) => byId.get(d)?.fields.status !== 'done');
    const commits = asList(f.commit);
    const attempts = Number(f.attempts ?? 0);
    const maxAttempts = Number(f.max_attempts ?? 0);

    if (['doing', 'verifying'].includes(f.status) && !depsDone && f.start_with_mock !== true)
      e(`状态为 ${f.status}，但依赖未完成：${pendingDeps.join('、')}（只有标了 start_with_mock: true 的任务能先行）`);

    if (f.status === 'doing') {
      if (!f.owner) e('进行中的任务必须填 owner');
      if (!isDate(f.lease_until)) e('进行中的任务必须填有效的 lease_until');
      else if (new Date(f.lease_until) < now)
        warnings.push(`${t.id}：租约已于 ${f.lease_until} 过期，其他执行者可以重新认领`);
    }
    if (f.status === 'verifying' && !commits.length) e('待验证的任务必须填 commit');
    if (f.status === 'done') {
      if (!depsDone) e(`标为已完成，但依赖未完成：${pendingDeps.join('、')}`);
      if (!commits.length) e('已完成的任务必须填 commit');
      if (!f.verified_by) e('已完成的任务必须填 verified_by（谁执行了验收）');
      else if (!allowSelfVerify && f.owner && f.verified_by === f.owner)
        e('verified_by 不能与 owner 相同：验收必须由执行者以外的一方完成（单人项目可在元信息里设 allow_self_verify: true）');
      const evidence = cardSection(t.cardText, '完成证据');
      if (evidence != null && EMPTY_TEXT.has(evidence)) e('已完成的任务必须在「完成证据」写明执行的命令、退出码和关键输出');
    }
    if (f.status === 'blocked') {
      for (const k of ['blocked_reason', 'blocker_owner', 'unblock_by'])
        if (!f[k]) e(`阻塞的任务必须填 ${k}`);
    }
    if (f.status === 'dropped' && !f.drop_reason) e('取消的任务必须填 drop_reason');
    if (maxAttempts > 0 && attempts > maxAttempts && !['blocked', 'done', 'dropped'].includes(f.status))
      e(`已尝试 ${attempts} 次，超过预算 ${maxAttempts} 次，必须转为 blocked 并上报`);

    if (gitCheck && commits.length) {
      for (const c of commits) if (!gitCheck(c)) e(`提交 ${c} 在 git 历史中不存在`);
    }
  }

  const cycle = findCycle(byId);
  if (cycle) errors.push(`依赖存在环：${cycle.join(' → ')}`);

  if (model.overview != null && errors.length === 0) {
    if (model.overview.trim() !== renderOverview(model).trim())
      errors.push('进度总览与任务卡不一致：运行 `node harness.mjs sync <file>` 重新生成，不要手改总览');
  }
  return { errors, warnings };
}

// ---------- 总览 ----------

const cell = (v) => String(v ?? '—').replace(/\|/g, '\\|').replace(/\n/g, ' ');

export function formatTime(value, timeZone) {
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', {
      timeZone: timeZone || undefined,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
    })
      .formatToParts(d)
      .map((p) => [p.type, p.value]),
  );
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`;
}

function table(header, rows) {
  if (!rows.length) return '无';
  return [
    `| ${header.join(' | ')} |`,
    `|${header.map(() => '---').join('|')}|`,
    ...rows.map((r) => `| ${r.map(cell).join(' | ')} |`),
  ].join('\n');
}

// 总览只包含由任务块直接决定的内容（不含生成时间、不含随当前时间变化的列表），
// 因此可以逐字比对来发现「有人手改了状态却没同步总览」
export function renderOverview(model) {
  const tz = model.meta.timezone;
  const tasks = model.tasks;
  const counted = tasks.filter((t) => t.fields.status !== 'dropped');
  const done = counted.filter((t) => t.fields.status === 'done').length;
  const pct = counted.length ? Math.round((done / counted.length) * 100) : 0;
  const out = [];

  out.push('> 本节由 `harness.mjs sync` 根据任务卡的 task 块生成，不要手改。状态以任务卡为准。', '');
  out.push(
    table(
      ['状态', '数量'],
      STATUSES.map((s) => [`${STATUS_LABELS[s]} \`${s}\``, tasks.filter((t) => t.fields.status === s).length]),
    ),
  );
  out.push('', `**任务完成率**：${done} / ${counted.length}（${pct}%，不含已取消任务）`);

  const milestones = parseMilestones(model.meta);
  if (milestones.length) {
    let achieved = 0;
    const total = milestones.reduce((s, m) => s + m.weight, 0);
    const rows = milestones.map((m) => {
      const mt = counted.filter((t) => t.fields.milestone === m.id);
      const mDone = mt.filter((t) => t.fields.status === 'done').length;
      const ok = mt.length > 0 && mDone === mt.length;
      if (ok) achieved += m.weight;
      return [m.id, m.weight, mt.length, mDone, ok ? '✅' : '—'];
    });
    out.push('', '### 里程碑', '', table(['里程碑', '权重', '任务数', '已完成', '达成'], rows));
    out.push('', `**里程碑完成度**：${achieved} / ${total}（里程碑下任务全部完成才计入权重，不计部分分）`);
  }

  const pick = (s) => tasks.filter((t) => t.fields.status === s);
  out.push(
    '',
    '### 进行中',
    '',
    table(
      ['任务', '标题', '负责人', '租约到期', '尝试'],
      pick('doing').map((t) => [
        t.id,
        t.title,
        t.fields.owner,
        t.fields.lease_until ? formatTime(t.fields.lease_until, tz) : null,
        `${t.fields.attempts ?? 0} / ${t.fields.max_attempts ?? '—'}`,
      ]),
    ),
  );
  out.push(
    '',
    '### 待验证',
    '',
    table(['任务', '标题', '负责人', '提交'], pick('verifying').map((t) => [t.id, t.title, t.fields.owner, asList(t.fields.commit).join(', ')])),
  );
  out.push(
    '',
    '### 阻塞',
    '',
    table(
      ['任务', '标题', '原因', '需谁处理', '最迟解决'],
      pick('blocked').map((t) => [t.id, t.title, t.fields.blocked_reason, t.fields.blocker_owner, t.fields.unblock_by]),
    ),
  );
  return out.join('\n');
}

export function syncOverview(text) {
  const model = parseHarness(text);
  if (model.overview == null) throw new Error(`缺少进度总览标记 ${OVERVIEW_START} / ${OVERVIEW_END}`);
  const lines = model.lines;
  const s = lines.findIndex((l) => l.trim() === OVERVIEW_START);
  const e = lines.findIndex((l) => l.trim() === OVERVIEW_END);
  return [...lines.slice(0, s + 1), renderOverview(model), ...lines.slice(e)].join('\n');
}

// ---------- 可认领任务 ----------

const PRIORITY_RANK = Object.fromEntries(PRIORITIES.map((p, i) => [p, i]));

export function readyTasks(model, now = new Date()) {
  const byId = new Map(model.tasks.map((t) => [t.id, t]));
  // 被多少任务直接依赖：同优先级时先做能解锁更多任务的
  const dependents = new Map();
  for (const t of model.tasks) for (const d of asList(t.fields.deps)) dependents.set(d, (dependents.get(d) ?? 0) + 1);
  return model.tasks
    .map((t, order) => ({ t, order }))
    .filter(({ t }) => {
      const f = t.fields;
      const claimable =
        f.status === 'todo' || (f.status === 'doing' && isDate(f.lease_until) && new Date(f.lease_until) < now);
      const depsDone = asList(f.deps).every((d) => byId.get(d)?.fields.status === 'done');
      const underBudget = !(Number(f.max_attempts) > 0 && Number(f.attempts ?? 0) >= Number(f.max_attempts));
      return claimable && (depsDone || f.start_with_mock === true) && underBudget;
    })
    .sort(
      (a, b) =>
        (PRIORITY_RANK[a.t.fields.priority] ?? 9) - (PRIORITY_RANK[b.t.fields.priority] ?? 9) ||
        (dependents.get(b.t.id) ?? 0) - (dependents.get(a.t.id) ?? 0) ||
        a.order - b.order,
    )
    .map(({ t }) => t);
}

// ---------- 修改任务块与日志 ----------

export function serializeValue(v) {
  if (v == null) return '-';
  if (Array.isArray(v)) return `[${v.join(', ')}]`;
  return String(v);
}

export function updateTaskBlock(text, id, changes) {
  const model = parseHarness(text);
  const t = model.tasks.find((x) => x.id === id);
  if (!t) throw new Error(`找不到任务 ${id}`);
  const lines = [...model.lines];
  const pending = new Map(Object.entries(changes));
  for (let i = t.blockStart + 1; i < t.blockEnd; i++) {
    const m = lines[i].match(/^(\s*)([a-z_][a-z0-9_]*)(\s*:\s*)(.*)$/);
    if (!m || !pending.has(m[2])) continue;
    const comment = (m[4].match(/(\s+#\s.*)$/) || [''])[0];
    const head = `${m[1]}${m[2]}${m[3]}${serializeValue(pending.get(m[2]))}`;
    // 尽量保持行内注释的对齐
    lines[i] = comment ? head.padEnd(Math.max(head.length, lines[i].length - comment.length)) + comment : head;
    pending.delete(m[2]);
  }
  const added = [...pending].map(([k, v]) => `${k}: ${serializeValue(v)}`);
  lines.splice(t.blockEnd, 0, ...added);
  return lines.join('\n');
}

export function appendLog(text, entry) {
  const lines = text.split('\n');
  const i = lines.findIndex((l) => l.trim() === LOG_END);
  if (i < 0) throw new Error(`缺少执行日志结束标记 ${LOG_END}`);
  lines.splice(i, 0, entry);
  return lines.join('\n');
}

export function logEntry({ now = new Date(), timeZone, actor, id, from, to, note }) {
  const change = from === to ? `状态不变（${from}）` : `${from} → ${to}`;
  return `- ${formatTime(now, timeZone)} · ${actor} · ${id} · ${change}${note ? ` · ${note}` : ''}`;
}

const isoNoMs = (d) => d.toISOString().replace(/\.\d{3}Z$/, 'Z');

// 改动后只看与本任务相关的错误：别的任务原本的问题不应挡住这次合法的修改
function errorsFor(text, id, opts) {
  const { errors } = validate(parseHarness(text), opts);
  return errors.filter((e) => e.startsWith(`${id}：`) || e.startsWith('依赖存在环'));
}

export function applyClaim(text, id, { owner, hours = 4, now = new Date(), actor } = {}) {
  if (!owner) return { errors: ['必须用 --owner 指明认领人'] };
  const model = parseHarness(text);
  const t = model.tasks.find((x) => x.id === id);
  if (!t) return { errors: [`找不到任务 ${id}`] };
  if (!readyTasks(model, now).some((x) => x.id === id)) {
    const f = t.fields;
    const byId = new Map(model.tasks.map((x) => [x.id, x]));
    const pendingDeps = asList(f.deps).filter((d) => byId.get(d)?.fields.status !== 'done');
    const why =
      Number(f.max_attempts) > 0 && Number(f.attempts ?? 0) >= Number(f.max_attempts)
        ? `已用完尝试预算（${f.attempts} / ${f.max_attempts}），应转为 blocked 并上报`
        : f.status === 'doing'
          ? `已被 ${f.owner} 认领，租约到 ${f.lease_until}`
          : f.status !== 'todo'
            ? `当前状态为 ${f.status}，只有 todo 或租约过期的 doing 可以认领`
            : `依赖尚未完成：${pendingDeps.join('、')}`;
    return { errors: [`${id} 不可认领：${why}`] };
  }
  const from = t.fields.status;
  const lease = new Date(now.getTime() + hours * 3600_000);
  let next = updateTaskBlock(text, id, {
    status: 'doing',
    owner,
    lease_until: isoNoMs(lease),
    attempts: Number(t.fields.attempts ?? 0) + 1,
  });
  const errors = errorsFor(next, id, { now });
  if (errors.length) return { errors };
  next = appendLog(
    next,
    logEntry({ now, timeZone: model.meta.timezone, actor: actor || owner, id, from, to: 'doing', note: `认领，租约 ${hours} 小时` }),
  );
  return { text: syncOverview(next), errors: [] };
}

export function applySet(text, id, changes, { actor, note, now = new Date(), gitCheck = null } = {}) {
  if (!actor) return { errors: ['必须用 --actor 指明是谁做的修改'] };
  const model = parseHarness(text);
  const t = model.tasks.find((x) => x.id === id);
  if (!t) return { errors: [`找不到任务 ${id}`] };
  if ('id' in changes) return { errors: ['不能修改任务 ID'] };
  let next = updateTaskBlock(text, id, changes);
  const errors = errorsFor(next, id, { now, gitCheck });
  if (errors.length) return { errors };
  const from = t.fields.status;
  const to = changes.status ?? from;
  const extra = Object.entries(changes)
    .filter(([k]) => k !== 'status')
    .map(([k, v]) => `${k}=${serializeValue(v)}`)
    .join(' ');
  next = appendLog(
    next,
    logEntry({ now, timeZone: model.meta.timezone, actor, id, from, to, note: [note, extra].filter(Boolean).join(' · ') }),
  );
  return { text: syncOverview(next), errors: [] };
}

// ---------- CLI ----------

function parseArgs(argv) {
  const pos = [];
  const opts = {};
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a.startsWith('--')) {
      const key = a.slice(2);
      const val = argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : true;
      opts[key] = val;
    } else pos.push(a);
  }
  return { pos, opts };
}

const gitCommitExists = (hash) => {
  try {
    execFileSync('git', ['cat-file', '-e', `${hash}^{commit}`], { stdio: 'ignore' });
    return true;
  } catch {
    return false;
  }
};

export function main(argv = process.argv.slice(2)) {
  const { pos, opts } = parseArgs(argv);
  const [cmd, file, id, ...rest] = pos;
  const usage =
    '用法：harness.mjs <check|sync|next|claim|set> <file> ...\n' +
    '  check <file> [--git]\n  sync <file>\n  next <file> [--limit N]\n' +
    '  claim <file> <id> --owner <名字> [--hours 4]\n  set <file> <id> key=value ... --actor <名字> [--note "说明"]';
  if (!cmd || !file) {
    console.error(usage);
    return 2;
  }
  const text = readFileSync(file, 'utf8');
  const now = opts.now ? new Date(opts.now) : new Date();
  if (opts.git) {
    try {
      execFileSync('git', ['rev-parse', '--git-dir'], { stdio: 'ignore' });
    } catch {
      console.error('--git 需要在 git 仓库目录内运行，否则无法核对提交哈希');
      return 2;
    }
  }

  if (cmd === 'check') {
    const { errors, warnings } = validate(parseHarness(text), { now, gitCheck: opts.git ? gitCommitExists : null });
    warnings.forEach((w) => console.log(`⚠️  ${w}`));
    errors.forEach((e) => console.log(`❌ ${e}`));
    const model = parseHarness(text);
    console.log(`\n任务 ${model.tasks.length} 个，错误 ${errors.length} 个，警告 ${warnings.length} 个`);
    return errors.length ? 1 : 0;
  }
  if (cmd === 'sync') {
    writeFileSync(file, syncOverview(text));
    console.log('进度总览已重新生成');
    return 0;
  }
  if (cmd === 'next') {
    const ready = readyTasks(parseHarness(text), now).slice(0, Number(opts.limit) || 10);
    if (!ready.length) console.log('当前没有可认领的任务（看看「阻塞」和「待验证」是否需要处理）');
    ready.forEach((t) => console.log(`${t.id}\t${t.fields.priority}\t${t.title}`));
    return 0;
  }
  if (cmd === 'claim' || cmd === 'set') {
    if (!id) {
      console.error(usage);
      return 2;
    }
    let result;
    if (cmd === 'claim') {
      result = applyClaim(text, id, { owner: opts.owner, hours: Number(opts.hours) || 4, now, actor: opts.actor });
    } else {
      const changes = {};
      for (const kv of rest) {
        const eq = kv.indexOf('=');
        if (eq < 1) {
          console.error(`无法解析 ${kv}，应为 key=value`);
          return 2;
        }
        changes[kv.slice(0, eq)] = parseValue(kv.slice(eq + 1));
      }
      result = applySet(text, id, changes, {
        actor: opts.actor,
        note: typeof opts.note === 'string' ? opts.note : undefined,
        now,
        gitCheck: opts.git ? gitCommitExists : null,
      });
    }
    if (result.errors.length) {
      result.errors.forEach((e) => console.log(`❌ ${e}`));
      console.log('\n未写入任何改动。');
      return 1;
    }
    writeFileSync(file, result.text);
    console.log(`${id} 已更新，日志与进度总览已同步`);
    return 0;
  }
  console.error(usage);
  return 2;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exitCode = main();
}
