import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  Eraser,
  FileDiff,
  GitPullRequest,
  Loader2,
  RotateCcw,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { api } from '../api/client';
import { MarkdownRenderer } from './MarkdownRenderer';
import {
  OracleChatPanel,
  type OracleChatMessage,
  type OracleQuickPrompt,
} from './OracleChatPanel';
import { PixelCheckIcon, PixelCoinIcon, PixelTrophyIcon } from './PixelIcons';
import { PrDiffViewer } from './PrDiffViewer';
import { StudyNotesPanel, type NotesSaveState } from './StudyNotesPanel';
import {
  PRODUCTION_MODE_BADGES,
  type AssessmentResult,
  type LessonDetail,
  type LessonMode,
  type PublicAssessmentQuestion,
} from '../types/api';

type AssessmentLeftTab = 'context' | 'diff' | 'notes_oracle';

interface AssessmentWorkspaceProps {
  lesson: LessonDetail;
  onSubmitted: (result: AssessmentResult) => void;
  onNavigateNext: () => void;
  onBackToModule: (moduleId: string) => void;
  notesText: string;
  notesSaveState: NotesSaveState;
  onNotesChange: (value: string) => void;
  onSaveNotesNow: () => void;
  chatHistory: OracleChatMessage[];
  oracleQuestion: string;
  askingOracle: boolean;
  onOracleQuestionChange: (value: string) => void;
  onSubmitOracle: (rawQuestion: string) => Promise<void> | void;
  onClearOracleChat: () => void;
  onNavigateLesson: (lessonId: string) => void;
  oracleJumpNonce?: number;
  onStudyFocusChange?: (active: boolean) => void;
}

const ASSESSMENT_DRAFT_PREFIX = 'pyquest.assessmentDraft.';

function loadAssessmentDraft(
  lessonId: string,
  questions: PublicAssessmentQuestion[]
): Record<string, string[]> {
  try {
    const raw = localStorage.getItem(`${ASSESSMENT_DRAFT_PREFIX}${lessonId}`);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {};

    const validOptionsByQuestion = new Map(
      questions.map((q) => [q.id, new Set(q.options.map((o) => o.id))])
    );
    const cleaned: Record<string, string[]> = {};
    for (const [qId, optIds] of Object.entries(parsed)) {
      const validSet = validOptionsByQuestion.get(qId);
      if (!validSet || !Array.isArray(optIds)) continue;
      const filtered = optIds.filter(
        (id): id is string => typeof id === 'string' && validSet.has(id)
      );
      if (filtered.length > 0) {
        cleaned[qId] = filtered;
      }
    }
    return cleaned;
  } catch {
    return {};
  }
}

function saveAssessmentDraft(lessonId: string, answers: Record<string, string[]>): void {
  try {
    const key = `${ASSESSMENT_DRAFT_PREFIX}${lessonId}`;
    const hasSelections = Object.values(answers).some((arr) => arr.length > 0);
    if (!hasSelections) {
      localStorage.removeItem(key);
    } else {
      localStorage.setItem(key, JSON.stringify(answers));
    }
  } catch {
    // ignore storage quota errors
  }
}

function clearAssessmentDraft(lessonId: string): void {
  try {
    localStorage.removeItem(`${ASSESSMENT_DRAFT_PREFIX}${lessonId}`);
  } catch {
    // ignore storage errors
  }
}

function extractTradeOffConstraints(scenario: string | null | undefined, tags: string[]): string[] {
  const chips: string[] = [];
  if (scenario) {
    const matches = scenario.match(
      /(?:\b\d+(?:[.,]\d+)*\s*(?:req\/sec|qps|rps|ms|mb|gb|kb|%|document chunks|chunks|rows|workers|hours|min)\b|Exit Code \d+|\bp\d{2}\b|PostgreSQL \d+)/gi
    );
    if (matches) {
      for (const m of matches) {
        const trimmed = m.trim();
        if (!chips.some((c) => c.toLowerCase() === trimmed.toLowerCase())) {
          chips.push(trimmed);
        }
      }
    }
  }
  for (const tag of tags) {
    if (chips.length >= 6) break;
    if (!chips.some((c) => c.toLowerCase() === tag.toLowerCase())) {
      chips.push(tag);
    }
  }
  return chips.slice(0, 6);
}

function getSplitColumns(
  mode: LessonMode,
  leftTab: AssessmentLeftTab,
  diffExpanded: boolean,
  hasDiff: boolean
): { left: string; right: string } {
  if (hasDiff && leftTab === 'diff' && diffExpanded) {
    return { left: 'lg:col-span-8', right: 'lg:col-span-4' };
  }
  if (mode === 'TRADE_OFF_QUIZ') {
    return { left: 'lg:col-span-5', right: 'lg:col-span-7' };
  }
  // BRIEFING (wider reading pane) and PR_REVIEW (prominent diff pane)
  return { left: 'lg:col-span-7', right: 'lg:col-span-5' };
}

function getAssessmentQuickPrompts(mode: LessonMode): OracleQuickPrompt[] {
  if (mode === 'PR_REVIEW') {
    return [
      {
        label: 'Spot risk classes in diff',
        prompt: 'What engineering or security risk classes appear in this PR diff without giving away quiz answers?',
      },
      {
        label: 'Explain production hazard',
        prompt: 'What happens in production if the defects in this PR merge as-is?',
      },
      {
        label: 'Prerequisite concepts',
        prompt: 'Which earlier lesson covers the core pattern behind this PR review?',
      },
    ];
  }
  if (mode === 'TRADE_OFF_QUIZ') {
    return [
      {
        label: 'Compare trade-off axes',
        prompt: 'What operational trade-offs and break-even points matter most for this scenario?',
      },
      {
        label: 'Blast radius impact',
        prompt: 'How do failure boundaries and blast radius change across the options here?',
      },
      {
        label: 'Prerequisite concepts',
        prompt: 'Which earlier lesson covers the core pattern needed for these trade-offs?',
      },
    ];
  }
  return [
    {
      label: 'Summarize key invariants',
      prompt: 'Summarize the core production invariants from this briefing without answering the quiz.',
    },
    {
      label: 'Real failure mode',
      prompt: 'What real production failure occurs if these invariants are violated?',
    },
    {
      label: 'Prerequisite concepts',
      prompt: 'Which earlier lesson covers the core pattern needed here?',
    },
  ];
}

export const AssessmentWorkspace: React.FC<AssessmentWorkspaceProps> = ({
  lesson,
  onSubmitted,
  onNavigateNext,
  onBackToModule,
  notesText,
  notesSaveState,
  onNotesChange,
  onSaveNotesNow,
  chatHistory,
  oracleQuestion,
  askingOracle,
  onOracleQuestionChange,
  onSubmitOracle,
  onClearOracleChat,
  onNavigateLesson,
  oracleJumpNonce = 0,
  onStudyFocusChange,
}) => {
  const assessment = lesson.assessment;
  const hasDiff = Boolean(assessment?.codeDiff);

  const [selectedAnswers, setSelectedAnswers] = useState<Record<string, string[]>>(() =>
    assessment ? loadAssessmentDraft(lesson.id, assessment.questions) : {}
  );
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [result, setResult] = useState<AssessmentResult | null>(null);
  const [previousFailedIds, setPreviousFailedIds] = useState<Set<string>>(() => new Set());
  const [hasPreviousAttempt, setHasPreviousAttempt] = useState(false);
  const [leftTab, setLeftTab] = useState<AssessmentLeftTab>(() =>
    lesson.mode === 'PR_REVIEW' && hasDiff ? 'diff' : 'context'
  );
  const [diffExpanded, setDiffExpanded] = useState(false);
  const [flaggedDiffCount, setFlaggedDiffCount] = useState(0);
  const [notesCollapsed, setNotesCollapsed] = useState(false);

  useEffect(() => {
    const questions = lesson.assessment?.questions ?? [];
    setSelectedAnswers(loadAssessmentDraft(lesson.id, questions));
    setResult(null);
    setSubmitError(null);
    setPreviousFailedIds(new Set());
    setHasPreviousAttempt(false);
    setDiffExpanded(false);
    setFlaggedDiffCount(0);
    setLeftTab(
      lesson.mode === 'PR_REVIEW' && Boolean(lesson.assessment?.codeDiff) ? 'diff' : 'context'
    );
  }, [lesson.id, lesson.mode, lesson.assessment]);

  useEffect(() => {
    if (oracleJumpNonce > 0) {
      setLeftTab('notes_oracle');
    }
  }, [oracleJumpNonce]);

  useEffect(() => {
    onStudyFocusChange?.(leftTab === 'notes_oracle');
  }, [leftTab, onStudyFocusChange]);

  useEffect(() => {
    if (!result && assessment) {
      saveAssessmentDraft(lesson.id, selectedAnswers);
    }
  }, [lesson.id, selectedAnswers, result, assessment]);

  const constraintChips = useMemo(
    () => extractTradeOffConstraints(assessment?.scenario, lesson.tags),
    [assessment?.scenario, lesson.tags]
  );

  const oracleQuickPrompts = useMemo(
    () => getAssessmentQuickPrompts(lesson.mode),
    [lesson.mode]
  );

  if (!assessment) {
    return (
      <div className="p-6 text-sm text-[#FDA4AF]">
        Assessment definition is missing for stage #{lesson.id}.
      </div>
    );
  }

  const modeBadge = PRODUCTION_MODE_BADGES[lesson.mode];
  const totalQuestions = assessment.questions.length;
  const answeredCount = assessment.questions.filter(
    (q) => (selectedAnswers[q.id]?.length ?? 0) > 0
  ).length;
  const allAnswered = totalQuestions > 0 && answeredCount === totalQuestions;
  const progressPct = totalQuestions > 0 ? Math.round((answeredCount / totalQuestions) * 100) : 0;

  const { left: leftColClass, right: rightColClass } = getSplitColumns(
    lesson.mode,
    leftTab,
    diffExpanded,
    hasDiff
  );

  const toggleOption = (questionId: string, optionId: string, multiSelect: boolean) => {
    if (submitting || result) return;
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

  const handleClearDraft = () => {
    if (submitting || result) return;
    setSelectedAnswers({});
    clearAssessmentDraft(lesson.id);
  };

  const handleSubmit = async () => {
    if (submitting || !allAnswered) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await api.assessLesson(lesson.id, selectedAnswers);
      clearAssessmentDraft(lesson.id);
      if (res.passed) {
        setPreviousFailedIds(new Set());
        setHasPreviousAttempt(false);
      }
      setResult(res);
      onSubmitted(res);
    } catch (err) {
      setSubmitError((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleRetry = () => {
    const failed = new Set(
      (result?.questions ?? []).filter((q) => !q.correct).map((q) => q.questionId)
    );
    setPreviousFailedIds(failed);
    setHasPreviousAttempt(true);
    setResult(null);
    setSubmitError(null);
  };

  const feedbackByQuestion = new Map(
    (result?.questions ?? []).map((q) => [q.questionId, q])
  );

  const renderBriefingHeaderCard = (pinned = false) => (
    <div className="rpg-panel p-4 space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          {modeBadge && (
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-xs font-semibold shrink-0 ${modeBadge.className}`}
            >
              {lesson.mode === 'PR_REVIEW' && <GitPullRequest className="w-3.5 h-3.5" />}
              {lesson.mode === 'TRADE_OFF_QUIZ' && <SlidersHorizontal className="w-3.5 h-3.5" />}
              {lesson.mode === 'BRIEFING' && <BookOpen className="w-3.5 h-3.5" />}
              <span>{modeBadge.label}</span>
            </span>
          )}
          <span className="text-xs font-medium text-slate-400 truncate">
            {lesson.moduleTitle}
          </span>
        </div>
        <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#F5B942] shrink-0">
          <PixelCoinIcon className="w-3.5 h-3.5" />
          <span>+{lesson.xp} XP</span>
        </span>
      </div>

      <p className="text-xs sm:text-[13px] text-[#F8FAFC] leading-relaxed">
        <span className="text-[#2DD4A0] font-semibold mr-1.5">Objective:</span>
        {lesson.objective}
      </p>

      {pinned && assessment.scenario && (
        <div className="rounded-lg border border-[#F5B942]/35 bg-[#1B1710] p-3.5 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#F5B942]">
              <ShieldAlert className="w-4 h-4 shrink-0" />
              <span>Pinned Constraints &amp; Production Context</span>
            </div>
            <span className="text-[10px] uppercase tracking-wider font-semibold text-[#F5B942]/80">
              Pinned
            </span>
          </div>
          <p className="text-xs text-slate-200 leading-relaxed whitespace-pre-wrap">
            {assessment.scenario}
          </p>
          {constraintChips.length > 0 && (
            <div className="flex flex-wrap gap-1.5 pt-0.5">
              {constraintChips.map((chip) => (
                <span
                  key={chip}
                  className="px-2 py-0.5 rounded bg-[#0D1017]/80 border border-[#F5B942]/30 text-[11px] font-mono text-[#FDE68A]"
                >
                  {chip}
                </span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );

  return (
    <div className="flex-1 min-h-0 flex flex-col overflow-y-auto lg:overflow-hidden bg-[#0D1017]">
      <div
        className={`w-full mx-auto flex-1 min-h-0 p-3 sm:p-4 lg:p-5 grid grid-cols-1 lg:grid-cols-12 gap-4 lg:gap-5 lg:overflow-hidden ${
          diffExpanded && leftTab === 'diff' ? 'max-w-none' : 'max-w-[1600px]'
        }`}
      >
        {/* LEFT PANEL: Tabbed Briefing / PR Diff / Field Notes & AI Oracle */}
        <section
          className={`${leftColClass} flex flex-col lg:h-full lg:min-h-0 lg:overflow-hidden rounded-xl border border-white/[0.08] bg-[#0B0E14]/70`}
        >
          {/* Left Panel Tabs */}
          <div className="h-11 shrink-0 border-b border-white/[0.08] bg-[#121620] px-3 flex items-center gap-1.5 overflow-x-auto whitespace-nowrap">
            <button
              type="button"
              onClick={() => setLeftTab('context')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs sm:text-[13px] font-medium cursor-pointer shrink-0 transition ${
                leftTab === 'context'
                  ? 'bg-[#1C2230] text-[#F5B942]'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
              }`}
            >
              <BookOpen className="w-3.5 h-3.5" />
              <span>Contexto &amp; Briefing</span>
            </button>

            {hasDiff && (
              <button
                type="button"
                onClick={() => setLeftTab('diff')}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs sm:text-[13px] font-medium cursor-pointer shrink-0 transition ${
                  leftTab === 'diff'
                    ? 'bg-[#1C2230] text-[#F45D78]'
                    : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
                }`}
              >
                <FileDiff className="w-3.5 h-3.5" />
                <span>PR Diff</span>
                {flaggedDiffCount > 0 && (
                  <span className="px-1.5 py-0.2 rounded-full bg-[#F5B942]/20 text-[#FDE68A] text-[10px] font-semibold">
                    {flaggedDiffCount}
                  </span>
                )}
              </button>
            )}

            <button
              type="button"
              onClick={() => setLeftTab('notes_oracle')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs sm:text-[13px] font-medium cursor-pointer shrink-0 transition ${
                leftTab === 'notes_oracle'
                  ? 'bg-[#1C2230] text-[#A78BFA]'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
              }`}
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Field Notes &amp; AI Oracle</span>
              {(notesText.trim().length > 0 || chatHistory.length > 0) && (
                <span
                  className="w-1.5 h-1.5 rounded-full bg-[#38BDF8] inline-block"
                  aria-hidden="true"
                />
              )}
            </button>
          </div>

          {/* Left Panel Body */}
          {leftTab === 'context' && (
            <div className="flex-1 min-h-0 flex flex-col lg:overflow-hidden">
              {lesson.mode === 'TRADE_OFF_QUIZ' ? (
                <>
                  <div className="shrink-0 p-4 border-b border-white/[0.08] bg-[#0D1017]/90">
                    {renderBriefingHeaderCard(true)}
                  </div>
                  <div className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-5">
                    <div className="rpg-panel p-5">
                      <MarkdownRenderer markdown={lesson.conceptMarkdown} />
                    </div>
                  </div>
                </>
              ) : (
                <div className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-5 space-y-4">
                  {renderBriefingHeaderCard(false)}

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

                  <div className="rpg-panel p-5">
                    <MarkdownRenderer markdown={lesson.conceptMarkdown} />
                  </div>
                </div>
              )}
            </div>
          )}

          {leftTab === 'diff' && hasDiff && assessment.codeDiff && (
            <div className="flex-1 min-h-0 flex flex-col p-3.5 sm:p-4 gap-3 lg:overflow-hidden">
              {assessment.scenario && (
                <div className="shrink-0 rounded-lg border border-[#F5B942]/30 bg-[#1B1710] px-3.5 py-2.5 flex items-start gap-2.5">
                  <ShieldAlert className="w-4 h-4 text-[#F5B942] shrink-0 mt-0.5" />
                  <p className="text-xs text-slate-200 leading-relaxed">
                    {assessment.scenario}
                  </p>
                </div>
              )}

              <PrDiffViewer
                lessonId={lesson.id}
                codeDiff={assessment.codeDiff}
                diffFilename={assessment.diffFilename}
                expandedWidth={diffExpanded}
                onToggleExpandWidth={() => setDiffExpanded((prev) => !prev)}
                onFlagsCountChange={setFlaggedDiffCount}
              />
            </div>
          )}

          {leftTab === 'notes_oracle' && (
            <div className="flex-1 min-h-0 flex flex-col p-3.5 sm:p-4 gap-3.5 overflow-y-auto lg:overflow-hidden">
              <div className="shrink-0">
                <StudyNotesPanel
                  notesText={notesText}
                  notesSaveState={notesSaveState}
                  onNotesChange={onNotesChange}
                  onSaveNotesNow={onSaveNotesNow}
                  compact={true}
                  collapsible={true}
                  collapsed={notesCollapsed}
                  onToggleCollapse={() => setNotesCollapsed((prev) => !prev)}
                />
              </div>

              <div className="flex-1 min-h-[280px] flex flex-col overflow-hidden">
                <OracleChatPanel
                  lessonId={lesson.id}
                  chatHistory={chatHistory}
                  question={oracleQuestion}
                  askingOracle={askingOracle}
                  onQuestionChange={onOracleQuestionChange}
                  onSubmitOracle={onSubmitOracle}
                  onClearChat={onClearOracleChat}
                  onNavigateLesson={onNavigateLesson}
                  quickPrompts={oracleQuickPrompts}
                  compact={true}
                  placeholder="Ask the Oracle about this scenario, diff, or concept..."
                  introText={
                    <>
                      Ask about architectural trade-offs, PR hazards, or{' '}
                      <code className="bg-slate-400/[0.14] text-[#BAE6FD] px-1 rounded">
                        concept.md
                      </code>
                      . Your scenario, diff, and field notes are available as grounding context.
                    </>
                  }
                />
              </div>
            </div>
          )}
        </section>

        {/* RIGHT PANEL: Progress Header + Independently Scrollable Questions + Action Footer */}
        <section
          className={`${rightColClass} flex flex-col lg:h-full lg:min-h-0 lg:overflow-hidden rounded-xl border border-white/[0.08] bg-[#0B0E14]/70`}
        >
          {/* Sticky Right Header with Progress Bar */}
          <div className="shrink-0 border-b border-white/[0.08] bg-[#121620] px-4 py-3 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-[#F8FAFC]">
                  {lesson.mode === 'PR_REVIEW'
                    ? 'PR Review Checklist'
                    : lesson.mode === 'TRADE_OFF_QUIZ'
                      ? 'Trade-Off Analysis'
                      : 'Architecture Briefing Check'}
                </span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-mono font-semibold ${
                    allAnswered
                      ? 'bg-[#2DD4A0]/15 text-[#2DD4A0] border border-[#2DD4A0]/35'
                      : 'bg-[#F5B942]/15 text-[#FDE68A] border border-[#F5B942]/30'
                  }`}
                >
                  {answeredCount}/{totalQuestions} respondidas
                </span>
              </div>

              {!result && answeredCount > 0 && (
                <button
                  type="button"
                  onClick={handleClearDraft}
                  title="Clear saved draft selections"
                  className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] text-slate-400 hover:text-white hover:bg-white/[0.05] cursor-pointer transition"
                >
                  <Eraser className="w-3 h-3" />
                  <span>Clear draft</span>
                </button>
              )}
            </div>

            <div
              className="rpg-bar-track h-1.5 w-full"
              role="progressbar"
              aria-valuenow={answeredCount}
              aria-valuemin={0}
              aria-valuemax={totalQuestions}
              aria-label={`${answeredCount} of ${totalQuestions} questions answered`}
            >
              <div
                className={`h-full transition-all duration-200 ${
                  allAnswered ? 'rpg-bar-fill' : 'rpg-bar-fill-gold'
                }`}
                style={{ width: `${progressPct}%` }}
              />
            </div>

            {!result && hasPreviousAttempt && previousFailedIds.size > 0 && (
              <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-md bg-[#231219]/80 border border-[#F45D78]/30 text-[11px] text-[#FDA4AF]">
                <AlertCircle className="w-3.5 h-3.5 shrink-0 text-[#F45D78]" />
                <span>
                  Retry attempt — {previousFailedIds.size}{' '}
                  {previousFailedIds.size === 1 ? 'question' : 'questions'} missed in your
                  previous try {previousFailedIds.size === 1 ? 'is' : 'are'} marked below.
                </span>
              </div>
            )}
          </div>

          {/* Scrollable Questions List */}
          <div className="flex-1 min-h-0 overflow-y-auto p-4 space-y-4">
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
              const failedPrevAttempt = !result && hasPreviousAttempt && previousFailedIds.has(question.id);
              const passedPrevAttempt =
                !result && hasPreviousAttempt && !previousFailedIds.has(question.id);

              return (
                <div
                  key={question.id}
                  className={`rpg-panel p-4 sm:p-5 space-y-3 border ${
                    qFeedback
                      ? qFeedback.correct
                        ? 'border-[#2DD4A0]/45'
                        : 'border-[#F45D78]/45'
                      : failedPrevAttempt
                        ? 'border-[#F45D78]/40'
                        : 'border-white/[0.08]'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono font-semibold text-[#F5B942]">
                        Question {qIndex + 1} of {totalQuestions}
                      </span>
                      {failedPrevAttempt && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#F45D78]/12 border border-[#F45D78]/30 text-[10.5px] font-semibold text-[#FDA4AF]">
                          <RotateCcw className="w-2.5 h-2.5" />
                          <span>Missed last try</span>
                        </span>
                      )}
                      {passedPrevAttempt && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-[#2DD4A0]/10 border border-[#2DD4A0]/25 text-[10.5px] font-medium text-[#2DD4A0]/85">
                          <CheckCircle2 className="w-2.5 h-2.5" />
                          <span>Passed last try</span>
                        </span>
                      )}
                    </div>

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
                              onChange={() =>
                                toggleOption(question.id, opt.id, question.multiSelect)
                              }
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
          </div>

          {/* Sticky Right Footer: Submission / Retry CTA */}
          <div className="shrink-0 border-t border-white/[0.08] bg-[#121620] px-4 py-3 flex flex-wrap items-center justify-between gap-3">
            <span className="text-xs text-slate-400">
              {result?.passed
                ? `Completed (${result.score}/${result.total} verified).`
                : result && !result.passed
                  ? `${result.score}/${result.total} verified — click Retry to revise missed checks.`
                  : allAnswered
                    ? 'Ready to evaluate your architectural decisions.'
                    : `Select at least one answer per question (${answeredCount}/${totalQuestions} respondidas).`}
            </span>
            {result && !result.passed ? (
              <button
                type="button"
                onClick={handleRetry}
                className="inline-flex items-center gap-2 px-5 py-2 text-xs font-semibold cursor-pointer rpg-btn-gold shrink-0"
              >
                <RotateCcw className="w-4 h-4" />
                <span>Retry Assessment</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={handleSubmit}
                disabled={!allAnswered || submitting || Boolean(result?.passed)}
                className="inline-flex items-center gap-2 px-5 py-2 disabled:opacity-45 text-xs font-semibold cursor-pointer rpg-btn-emerald shrink-0"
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
        </section>
      </div>
    </div>
  );
};
