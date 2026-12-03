import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  FileDiff,
  GitPullRequest,
  Loader2,
  RotateCcw,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import { api } from '../api/client';
import { MarkdownRenderer } from './MarkdownRenderer';
import { PixelCheckIcon, PixelCoinIcon, PixelTrophyIcon } from './PixelIcons';
import {
  PRODUCTION_MODE_BADGES,
  type AssessmentResult,
  type LessonDetail,
} from '../types/api';

interface AssessmentWorkspaceProps {
  lesson: LessonDetail;
  onSubmitted: (result: AssessmentResult) => void;
  onNavigateNext: () => void;
  onBackToModule: (moduleId: string) => void;
}

function renderDiffLineClass(line: string): string {
  if (line.startsWith('+') && !line.startsWith('+++')) {
    return 'bg-[#2DD4A0]/12 text-[#A7F3D0]';
  }
  if (line.startsWith('-') && !line.startsWith('---')) {
    return 'bg-[#F45D78]/12 text-[#FECDD3]';
  }
  if (line.startsWith('@@')) {
    return 'bg-[#38BDF8]/10 text-[#38BDF8]';
  }
  return 'text-slate-300';
}

export const AssessmentWorkspace: React.FC<AssessmentWorkspaceProps> = ({
  lesson,
  onSubmitted,
  onNavigateNext,
  onBackToModule,
}) => {
  const assessment = lesson.assessment;
  const [selectedAnswers, setSelectedAnswers] = useState<Record<string, string[]>>({});
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [result, setResult] = useState<AssessmentResult | null>(null);

  useEffect(() => {
    setSelectedAnswers({});
    setResult(null);
    setSubmitError(null);
  }, [lesson.id]);

  if (!assessment) {
    return (
      <div className="p-6 text-sm text-[#FDA4AF]">
        Assessment definition is missing for stage #{lesson.id}.
      </div>
    );
  }

  const modeBadge = PRODUCTION_MODE_BADGES[lesson.mode];
  const allAnswered =
    assessment.questions.length > 0 &&
    assessment.questions.every((q) => (selectedAnswers[q.id]?.length ?? 0) > 0);

  const toggleOption = (questionId: string, optionId: string, multiSelect: boolean) => {
    if (submitting) return;
    setSelectedAnswers((prev) => {
      const current = prev[questionId] ?? [];
      if (!multiSelect) {
        return { ...prev, [questionId]: [optionId] };
      }
      const next = current.includes(optionId)
        ? current.filter((id) => id !== optionId)
        : [...current, optionId];
      return { ...prev, [questionId]: next };
    });
  };

  const handleSubmit = async () => {
    if (submitting || !allAnswered) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await api.assessLesson(lesson.id, selectedAnswers);
      setResult(res);
      onSubmitted(res);
    } catch (err) {
      setSubmitError((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleRetry = () => {
    setResult(null);
    setSubmitError(null);
  };

  const feedbackByQuestion = new Map(
    (result?.questions ?? []).map((q) => [q.questionId, q])
  );

  const diffLines = assessment.codeDiff ? assessment.codeDiff.replace(/\r\n/g, '\n').split('\n') : [];

  return (
    <div className="flex-1 overflow-y-auto bg-[#0D1017]">
      <div className="max-w-7xl mx-auto p-4 sm:p-6 grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Column: Briefing + Scenario + Optional PR Diff */}
        <div className="lg:col-span-5 space-y-5">
          <div className="rpg-panel p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                {modeBadge && (
                  <span
                    className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-xs font-semibold ${modeBadge.className}`}
                  >
                    {lesson.mode === 'PR_REVIEW' && <GitPullRequest className="w-3.5 h-3.5" />}
                    <span>{modeBadge.label}</span>
                  </span>
                )}
                <span className="text-xs font-medium text-slate-400">
                  {lesson.moduleTitle}
                </span>
              </div>
              <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#F5B942]">
                <PixelCoinIcon className="w-3.5 h-3.5" />
                <span>+{lesson.xp} XP</span>
              </span>
            </div>

            <p className="text-sm text-[#F8FAFC] leading-relaxed">
              <span className="text-[#2DD4A0] font-semibold mr-1.5">Objective:</span>
              {lesson.objective}
            </p>
          </div>

          {assessment.scenario && (
            <div className="rounded-lg border border-[#F5B942]/30 bg-[#1B1710] p-4 space-y-1.5">
              <div className="flex items-center gap-2 text-xs font-semibold text-[#F5B942]">
                <ShieldAlert className="w-4 h-4 shrink-0" />
                <span>Production Context</span>
              </div>
              <p className="text-xs sm:text-[13px] text-slate-200 leading-relaxed whitespace-pre-wrap">
                {assessment.scenario}
              </p>
            </div>
          )}

          {assessment.codeDiff && (
            <div className="rounded-lg border border-white/[0.1] bg-[#0B0E14] overflow-hidden">
              <div className="px-3.5 py-2 bg-[#121620] border-b border-white/[0.08] flex items-center justify-between gap-2 text-xs font-mono text-slate-300">
                <span className="inline-flex items-center gap-2">
                  <FileDiff className="w-4 h-4 text-[#F45D78]" />
                  <span>{assessment.diffFilename || 'pull_request.diff'}</span>
                </span>
                <span className="text-[11px] text-slate-500">PR Diff Review</span>
              </div>
              <pre className="p-3 overflow-x-auto font-mono text-xs leading-[1.6]">
                {diffLines.map((line, idx) => (
                  <div key={idx} className={`px-2 -mx-2 rounded-sm ${renderDiffLineClass(line)}`}>
                    {line || ' '}
                  </div>
                ))}
              </pre>
            </div>
          )}

          <div className="rpg-panel p-5">
            <MarkdownRenderer markdown={lesson.conceptMarkdown} />
          </div>
        </div>

        {/* Right Column: Interactive Decision & Review Cards */}
        <div className="lg:col-span-7 space-y-4">
          {submitError && (
            <div className="p-3 rounded-lg bg-[#2B131B] border border-[#F45D78]/40 text-xs text-[#FDA4AF]">
              {submitError}
            </div>
          )}

          {result?.passed && (
            <div className="p-4 rounded-lg border border-[#2DD4A0]/45 bg-[#102620] flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-lg bg-[#0D1017] border border-[#F5B942]/40">
                  <PixelTrophyIcon className="w-5 h-5" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-[#F8FAFC]">
                      Stage Cleared! ({result.score}/{result.total})
                    </span>
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[#F5B942]/15 text-xs font-semibold text-[#F5B942]">
                      <PixelCoinIcon className="w-3 h-3" />
                      <span>+{result.xpAwarded > 0 ? result.xpAwarded : lesson.xp} XP</span>
                    </span>
                  </div>
                  <p className="text-xs text-slate-300 mt-0.5">
                    Every production reasoning check passed. Review the explanations below before advancing.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() =>
                  lesson.nextLessonId ? onNavigateNext() : onBackToModule(lesson.moduleId)
                }
                className="px-4 py-2 text-xs font-semibold cursor-pointer rpg-btn-gold shrink-0"
              >
                {lesson.nextLessonId ? 'Next Stage →' : 'Realm Overview →'}
              </button>
            </div>
          )}

          {result && !result.passed && (
            <div className="p-4 rounded-lg border border-[#F45D78]/40 bg-[#231219] flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="text-sm font-semibold text-[#FECDD3]">
                  Review Failed ({result.score}/{result.total} correct)
                </div>
                <p className="text-xs text-[#FDA4AF] mt-0.5">
                  Read the per-option production notes below, then retry to lock in mastery.
                </p>
              </div>
              <button
                type="button"
                onClick={handleRetry}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-md bg-[#1C2230] hover:bg-[#252D40] border border-white/[0.1] text-xs font-semibold text-white cursor-pointer transition"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Retry</span>
              </button>
            </div>
          )}

          {assessment.questions.map((question, qIndex) => {
            const currentSelected = selectedAnswers[question.id] ?? [];
            const qFeedback = feedbackByQuestion.get(question.id);

            return (
              <div
                key={question.id}
                className={`rpg-panel p-5 space-y-3 border ${
                  qFeedback
                    ? qFeedback.correct
                      ? 'border-[#2DD4A0]/45'
                      : 'border-[#F45D78]/45'
                    : 'border-white/[0.08]'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-mono font-semibold text-[#F5B942]">
                    Question {qIndex + 1} of {assessment.questions.length}
                  </span>
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded bg-white/[0.05] text-[11px] text-slate-300">
                      {question.multiSelect ? 'Select all that apply' : 'Single choice'}
                    </span>
                    {qFeedback && (
                      <span
                        className={`inline-flex items-center gap-1 text-xs font-semibold ${
                          qFeedback.correct ? 'text-[#2DD4A0]' : 'text-[#F45D78]'
                        }`}
                      >
                        {qFeedback.correct ? (
                          <CheckCircle2 className="w-3.5 h-3.5" />
                        ) : (
                          <XCircle className="w-3.5 h-3.5" />
                        )}
                        <span>{qFeedback.correct ? 'Correct' : 'Needs Fix'}</span>
                      </span>
                    )}
                  </div>
                </div>

                <p className="text-sm font-medium text-[#F8FAFC] leading-relaxed">
                  {question.prompt}
                </p>

                <div className="space-y-2.5 pt-1">
                  {question.options.map((opt) => {
                    const isChecked = currentSelected.includes(opt.id);
                    const optFeedback = qFeedback?.options.find((o) => o.id === opt.id);

                    let optionCardClass = isChecked
                      ? 'border-[#F5B942]/60 bg-[#1F1A10]'
                      : 'border-white/[0.08] bg-[#121620] hover:border-white/[0.18]';

                    if (optFeedback) {
                      if (optFeedback.isCorrect && optFeedback.selected) {
                        optionCardClass = 'border-[#2DD4A0]/60 bg-[#0F241F]';
                      } else if (!optFeedback.isCorrect && optFeedback.selected) {
                        optionCardClass = 'border-[#F45D78]/60 bg-[#231219]';
                      } else if (optFeedback.isCorrect && !optFeedback.selected) {
                        optionCardClass = 'border-[#F5B942]/50 bg-[#1B1710]';
                      } else {
                        optionCardClass = 'border-white/[0.06] bg-[#10141D] opacity-85';
                      }
                    }

                    return (
                      <label
                        key={opt.id}
                        className={`block p-3.5 rounded-lg border transition cursor-pointer ${optionCardClass}`}
                      >
                        <div className="flex items-start gap-3">
                          <input
                            type={question.multiSelect ? 'checkbox' : 'radio'}
                            name={`q-${question.id}`}
                            checked={isChecked}
                            disabled={Boolean(result)}
                            onChange={() => toggleOption(question.id, opt.id, question.multiSelect)}
                            className="mt-1 accent-[#F5B942] cursor-pointer"
                          />
                          <div className="flex-1 min-w-0 space-y-1.5">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="text-[13px] font-medium text-[#F8FAFC]">
                                {opt.label}
                              </span>
                              {optFeedback && (
                                <span
                                  className={`text-[11px] font-semibold px-2 py-0.5 rounded ${
                                    optFeedback.isCorrect
                                      ? 'bg-[#2DD4A0]/15 text-[#2DD4A0]'
                                      : optFeedback.selected
                                        ? 'bg-[#F45D78]/15 text-[#FDA4AF]'
                                        : 'bg-white/[0.05] text-slate-400'
                                  }`}
                                >
                                  {optFeedback.isCorrect
                                    ? optFeedback.selected
                                      ? 'Sound Choice'
                                      : 'Correct Answer'
                                    : optFeedback.selected
                                      ? 'Production Hazard'
                                      : 'Distractor'}
                                </span>
                              )}
                            </div>

                            {optFeedback && (
                              <p className="text-xs text-slate-300 leading-relaxed">
                                {optFeedback.explanation}
                              </p>
                            )}
                          </div>
                        </div>
                      </label>
                    );
                  })}
                </div>
              </div>
            );
          })}

          <div className="flex items-center justify-between gap-3 pt-2">
            <span className="text-xs text-slate-400">
              {allAnswered
                ? 'Ready to evaluate your architectural decisions.'
                : 'Select at least one answer per question to submit.'}
            </span>
            {result && !result.passed ? (
              <button
                type="button"
                onClick={handleRetry}
                className="inline-flex items-center gap-2 px-5 py-2.5 text-xs font-semibold cursor-pointer rpg-btn-gold"
              >
                <RotateCcw className="w-4 h-4" />
                <span>Retry Assessment</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={handleSubmit}
                disabled={!allAnswered || submitting || Boolean(result?.passed)}
                className="inline-flex items-center gap-2 px-5 py-2.5 disabled:opacity-45 text-xs font-semibold cursor-pointer rpg-btn-emerald"
              >
                {submitting ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <PixelCheckIcon className="w-4 h-4" />
                )}
                <span>
                  {lesson.mode === 'PR_REVIEW' ? 'Submit Review' : 'Check Decisions'}
                </span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
