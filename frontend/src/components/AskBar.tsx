import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { errorMessage, isAbort, postAsk } from "../api";
import { isIsoDate } from "../lib/format";
import type { AskResponse } from "../types";

interface Props {
  company: string;
  asOf: string;
  question: string;
  onQuestionChange: (value: string) => void;
  onResult: (outcome: AskOutcome | null) => void;
  onError: (message: string | null) => void;
}

// 공개 응답에는 질문이 없으므로 사용자가 제출한 질문을 응답과 함께 보관합니다.
export interface AskOutcome {
  response: AskResponse;
  question: string;
}

export function AskBar({ company, asOf, question, onQuestionChange, onResult, onError }: Props) {
  const [loading, setLoading] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => () => controllerRef.current?.abort(), []);

  // 기업이나 기준일이 바뀌면 진행 중인 분석 요청을 취소해 다른 조건의 늦은 응답이 표시되지 않게 합니다.
  useEffect(() => {
    return () => controllerRef.current?.abort();
  }, [company, asOf]);

  useEffect(() => {
    if (!loading) return;
    const startedAt = Date.now();
    setElapsed(0);
    const timer = window.setInterval(() => setElapsed(Math.floor((Date.now() - startedAt) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [loading]);

  const trimmed = question.trim();
  const ready = company !== "" && isIsoDate(asOf) && trimmed.length > 0 && trimmed.length <= 2000;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready || loading) return;
    const controller = new AbortController();
    controllerRef.current = controller;
    setLoading(true);
    onError(null);
    onResult(null);
    try {
      const response = await postAsk({ company, as_of: asOf, question: trimmed }, controller.signal);
      if (!controller.signal.aborted) onResult({ response, question: trimmed });
    } catch (error) {
      if (!isAbort(error) && !controller.signal.aborted) onError(errorMessage(error));
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null;
        setLoading(false);
      }
    }
  }

  return (
    <form
      onSubmit={submit}
      className="sticky bottom-0 z-10 border-t border-line bg-surface px-4 py-3"
      aria-label="근거 분석 질문"
    >
      <div className="flex items-center gap-2">
        <label htmlFor="question-input" className="hidden text-xs font-semibold text-ink-2 md:block">
          질문
        </label>
        <input
          id="question-input"
          className="field h-9 flex-1"
          type="text"
          maxLength={2000}
          value={question}
          placeholder="기준일까지 공개된 공시에서 확인할 관계를 질문하세요"
          onChange={(event) => onQuestionChange(event.target.value)}
          disabled={loading}
        />
        <button type="submit" className="btn btn-primary h-9" disabled={!ready || loading}>
          근거 분석
        </button>
        {loading && (
          <button type="button" className="btn h-9" onClick={() => controllerRef.current?.abort()}>
            취소
          </button>
        )}
      </div>
      <p className="mt-1 text-xs text-muted" role="status" aria-live="polite">
        {loading ? (
          <span className="tnum">기준일까지 공개된 근거를 찾고 있습니다 ({elapsed}초 경과, 수십 초에서 몇 분까지 걸릴 수 있어요)</span>
        ) : (
          <span className="tnum">
            {company || "기업 미선택"}, 기준일 {asOf}. 분석은 기준일 이후 문서를 쓰지 않습니다. 공시 발췌는 OpenAI와
            Qwen에, 질문은 Qwen에 전달되니 개인정보는 입력하지 마세요.
          </span>
        )}
      </p>
    </form>
  );
}
