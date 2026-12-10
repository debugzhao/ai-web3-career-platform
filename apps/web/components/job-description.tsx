"use client";

// Job description block of the detail drawer. The original text shows immediately; the Chinese
// translation is requested once the block mounts (i.e. when the drawer is opened for this job)
// and replaces it when ready. If translation is unavailable the original simply stays.

import { useEffect, useState } from "react";

const LONG_TEXT_CHARS = 1400;

type Translation =
  | { status: "loading" }
  | { status: "ready"; text: string; provider: string }
  | { status: "none" } // nothing to translate (already Chinese)
  | { status: "failed" };

type Result = Exclude<Translation, { status: "loading" }>;

// One request per job for the page's lifetime: reopening a drawer (or React mounting the block twice in
// development) reuses it instead of translating again. Failures are dropped so the next open retries.
const requests = new Map<string, Promise<Result>>();

function requestTranslation(jobId: string): Promise<Result> {
  let p = requests.get(jobId);
  if (!p) {
    p = fetch(`/api/jobs/${jobId}/translation`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((data: { text: string | null; provider?: string }): Result =>
        data.text ? { status: "ready", text: data.text, provider: data.provider ?? "机器翻译" } : { status: "none" },
      )
      .catch((): Result => {
        requests.delete(jobId);
        return { status: "failed" };
      });
    requests.set(jobId, p);
  }
  return p;
}

function useTranslation(jobId: string, enabled: boolean): Translation {
  const [state, setState] = useState<Translation>({ status: "loading" });
  useEffect(() => {
    if (!enabled) return;
    let active = true;
    requestTranslation(jobId).then((result) => {
      if (active) setState(result);
    });
    return () => {
      active = false;
    };
  }, [jobId, enabled]);
  return state;
}

export function JobDescription({ jobId, text }: { jobId: string; text: string }) {
  const translation = useTranslation(jobId, true);
  const [showOriginal, setShowOriginal] = useState(false);
  const [expanded, setExpanded] = useState(false);

  const translated = translation.status === "ready" && !showOriginal;
  const shown = translated ? translation.text : text;
  const long = shown.length > LONG_TEXT_CHARS;

  return (
    <>
      <div className="jd-bar" data-testid="jd-translation" data-state={translation.status}>
        {translation.status === "loading" && <span>正在翻译成中文…</span>}
        {translation.status === "failed" && <span>暂时无法翻译，显示的是原文。</span>}
        {translation.status === "ready" && (
          <>
            <span>{showOriginal ? "原文" : `机器翻译 · ${translation.provider}，仅供参考`}</span>
            <button type="button" className="jd-switch" onClick={() => setShowOriginal((v) => !v)}>
              {showOriginal ? "看中文" : "看原文"}
            </button>
          </>
        )}
      </div>
      <p className={`jd ${long && !expanded ? "clip" : ""}`} data-testid="job-description" lang={translated ? "zh-CN" : undefined}>
        {shown}
      </p>
      {long && (
        <button type="button" className="more-btn" onClick={() => setExpanded((v) => !v)}>
          {expanded ? "收起" : "展开全部"}
        </button>
      )}
    </>
  );
}
