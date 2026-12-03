import React, { useCallback, useEffect, useRef, useState } from 'react';
import Editor, { DiffEditor, type BeforeMount, type OnMount } from '@monaco-editor/react';
import {
  ArrowRight,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Eye,
  FileCheck2,
  FileCode2,
  Loader2,
  RotateCcw,
  Save,
  Search,
  Send,
  Sparkles,
  StickyNote,
  Trash2,
} from 'lucide-react';
import { api } from '../api/client';
import { AssessmentWorkspace } from '../components/AssessmentWorkspace';
import {
  type CompanionCodeEvent,
  type CompanionMood,
  HeroCompanionFloating,
  HeroCompanionSprite,
} from '../components/HeroCompanion';
import { MarkdownRenderer } from '../components/MarkdownRenderer';
import {
  PixelBoltIcon,
  PixelBotIcon,
  PixelCheckIcon,
  PixelCoinIcon,
  PixelCrossIcon,
  PixelCrownIcon,
  PixelFlagIcon,
  PixelPotionIcon,
  PixelPythonIcon,
  PixelScrollIcon,
  PixelSkullIcon,
  PixelSwordIcon,
  PixelTerminalIcon,
  PixelTrophyIcon,
} from '../components/PixelIcons';
import {
  ASSESSMENT_MODES,
  PRODUCTION_MODE_BADGES,
  type AssessmentResult,
  type Diagnostic,
  type GradeResult,
  type HeroStatus,
  type LessonDetail,
  type OracleCitation,
} from '../types/api';

type CodeEditorInstance = Parameters<OnMount>[0];
type MonacoInstance = Parameters<OnMount>[1];

const MONACO_THEME_NAME = 'pyquest-obsidian';

function getEditorLanguage(filePath: string): string {
  const lower = filePath.toLowerCase();
  if (lower.endsWith('.md')) return 'markdown';
  if (lower.endsWith('.py')) return 'python';
  return 'plaintext';
}

let monacoThemeDefined = false;

const definePyQuestTheme: BeforeMount = (monaco) => {
  if (monacoThemeDefined) return;
  monaco.editor.defineTheme(MONACO_THEME_NAME, {
    base: 'vs-dark',
    inherit: true,
    rules: [
      { token: '', foreground: 'F8FAFC', background: '0F131C' },
      { token: 'comment', foreground: '64748B', fontStyle: 'italic' },
      { token: 'keyword', foreground: 'A78BFA', fontStyle: 'bold' },
      { token: 'keyword.control', foreground: 'F45D78', fontStyle: 'bold' },
      { token: 'storage.type', foreground: '38BDF8' },
      { token: 'type', foreground: '38BDF8' },
      { token: 'type.identifier', foreground: '38BDF8' },
      { token: 'string', foreground: '2DD4A0' },
      { token: 'number', foreground: 'F5B942' },
      { token: 'constant', foreground: 'F5B942' },
      { token: 'delimiter', foreground: '94A3B8' },
      { token: 'operator', foreground: 'F5B942' },
    ],
    colors: {
      'editor.background': '#0F131C',
      'editor.foreground': '#F8FAFC',
      'editor.lineHighlightBackground': '#171D2B',
      'editor.lineHighlightBorder': '#1F2739',
      'editorCursor.foreground': '#F5B942',
      'editor.selectionBackground': '#2D3A5988',
      'editor.inactiveSelectionBackground': '#1C223066',
      'editorLineNumber.foreground': '#475569',
      'editorLineNumber.activeForeground': '#F5B942',
      'editorGutter.background': '#0D1017',
      'editorIndentGuide.background': '#1C2230',
      'editorIndentGuide.activeBackground': '#334155',
      'editorWidget.background': '#151923',
      'editorWidget.border': '#293245',
      'editorHoverWidget.background': '#151923',
      'editorHoverWidget.border': '#F5B942',
      'scrollbarSlider.background': '#33415555',
      'scrollbarSlider.hoverBackground': '#47556988',
    },
  });
  monacoThemeDefined = true;
};

interface LessonWorkspacePageProps {
  lessonId: string;
  hero: HeroStatus | null;
  onBackToDashboard: () => void;
  onBackToModule: (moduleId: string) => void;
  onOpenModuleCampfire: (moduleId: string) => void;
  onNavigateLesson: (lessonId: string) => void;
  onOpenCommandPalette?: () => void;
  onProgressUpdated: () => void;
}

interface ChatMessage {
  role: 'user' | 'oracle';
  text: string;
  provider?: string;
  mode?: 'stub' | 'offline-rag' | 'live-llm';
  citations?: OracleCitation[];
  sources?: string[];
  reasoningSteps?: string[];
  guardrailTriggered?: boolean;
  latencyMs?: number;
}

type SaveState = 'SAVED' | 'UNSAVED' | 'SAVING';

const LEFT_PANE_STORAGE_KEY = 'pyquest.leftPaneWidthPct';
const TERMINAL_HEIGHT_STORAGE_KEY = 'pyquest.terminalHeightPx';
const ORACLE_CHAT_PREFIX = 'pyquest.oracleChat.';

function loadOracleChat(lessonId: string): ChatMessage[] {
  try {
    const raw = localStorage.getItem(`${ORACLE_CHAT_PREFIX}${lessonId}`);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is ChatMessage =>
        Boolean(item) &&
        typeof item === 'object' &&
        (item.role === 'user' || item.role === 'oracle') &&
        typeof item.text === 'string'
    );
  } catch {
    return [];
  }
}

function saveOracleChat(lessonId: string, messages: ChatMessage[]): void {
  try {
    const key = `${ORACLE_CHAT_PREFIX}${lessonId}`;
    if (messages.length === 0) {
      localStorage.removeItem(key);
    } else {
      localStorage.setItem(key, JSON.stringify(messages));
    }
  } catch {
    // ignore storage quota errors
  }
}

function loadStoredNumber(key: string, fallback: number, min: number, max: number): number {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return fallback;
    const parsed = Number(raw);
    if (Number.isFinite(parsed)) {
      return Math.min(max, Math.max(min, parsed));
    }
  } catch {
    // ignore storage errors
  }
  return fallback;
}

export const LessonWorkspacePage: React.FC<LessonWorkspacePageProps> = ({
  lessonId,
  hero,
  onBackToDashboard,
  onBackToModule,
  onOpenModuleCampfire,
  onNavigateLesson,
  onOpenCommandPalette,
  onProgressUpdated,
}) => {
  const [lesson, setLesson] = useState<LessonDetail | null>(null);
  const [files, setFiles] = useState<Record<string, string>>({});
  const [activeFile, setActiveFile] = useState<string>('');
  const [leftTab, setLeftTab] = useState<'concept' | 'hints' | 'tests' | 'oracle' | 'notes'>('concept');
  const [mobilePane, setMobilePane] = useState<'guide' | 'code'>('code');
  const [terminalCollapsed, setTerminalCollapsed] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(true);
  const [runningTests, setRunningTests] = useState<boolean>(false);
  const [saveState, setSaveState] = useState<SaveState>('SAVED');
  const [gradeResult, setGradeResult] = useState<GradeResult | null>(null);
  const [assessmentResult, setAssessmentResult] = useState<AssessmentResult | null>(null);
  const [lintCollapsed, setLintCollapsed] = useState<boolean>(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [companionMood, setCompanionMood] = useState<CompanionMood>('idle');
  const [companionCodeEvent, setCompanionCodeEvent] = useState<CompanionCodeEvent | null>(null);
  const [liveHero, setLiveHero] = useState<HeroStatus | null>(hero);
  const [tierUpModal, setTierUpModal] = useState<{
    previousTier: number;
    nextHero: HeroStatus;
  } | null>(null);

  const [notesText, setNotesText] = useState<string>('');
  const [notesSaveState, setNotesSaveState] = useState<SaveState>('SAVED');
  const [togglingFlag, setTogglingFlag] = useState<boolean>(false);
  const notesTimerRef = useRef<number | null>(null);

  const editorRef = useRef<CodeEditorInstance | null>(null);
  const monacoRef = useRef<MonacoInstance | null>(null);

  const [solutionFiles, setSolutionFiles] = useState<Record<string, string> | null>(null);
  const [showSolutionConfirm, setShowSolutionConfirm] = useState<boolean>(false);
  const [editorMode, setEditorMode] = useState<'CODE' | 'SOLUTION_DIFF' | 'SOLUTION_ONLY'>('CODE');
  const [loadingSolution, setLoadingSolution] = useState<boolean>(false);

  const [leftPanePct, setLeftPanePct] = useState<number>(() =>
    loadStoredNumber(LEFT_PANE_STORAGE_KEY, 42, 24, 66)
  );
  const [terminalHeightPx, setTerminalHeightPx] = useState<number>(() =>
    loadStoredNumber(TERMINAL_HEIGHT_STORAGE_KEY, 250, 130, 520)
  );
  const splitContainerRef = useRef<HTMLDivElement | null>(null);
  const rightPaneRef = useRef<HTMLDivElement | null>(null);

  const [question, setQuestion] = useState<string>('');
  const [askingOracle, setAskingOracle] = useState<boolean>(false);
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([]);

  const filesRef = useRef<Record<string, string>>({});
  filesRef.current = files;
  const initialFilesRef = useRef<Record<string, string>>({});
  const lessonRef = useRef<LessonDetail | null>(null);
  lessonRef.current = lesson;
  const liveHeroRef = useRef<HeroStatus | null>(liveHero);
  liveHeroRef.current = liveHero;
  const autoSaveTimerRef = useRef<number | null>(null);
  const lastTypingEventRef = useRef<number>(0);
  const codeEventSeqRef = useRef<number>(0);
  const emitCodeEvent = useCallback(
    (
      payload: CompanionCodeEvent extends infer T
        ? T extends CompanionCodeEvent
          ? Omit<T, 'id'>
          : never
        : never
    ) => {
      codeEventSeqRef.current += 1;
      setCompanionCodeEvent({ ...payload, id: codeEventSeqRef.current } as CompanionCodeEvent);
    },
    []
  );

  useEffect(() => {
    if (leftTab === 'tests' || leftTab === 'notes') {
      emitCodeEvent({ type: 'study_buff', source: leftTab });
    }
  }, [leftTab, emitCodeEvent]);

  useEffect(() => {
    if (hero) {
      setLiveHero(hero);
    }
  }, [hero]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setGradeResult(null);
    setAssessmentResult(null);
    setLintCollapsed(false);
    setErrorBanner(null);
    setSolutionFiles(null);
    setShowSolutionConfirm(false);
    setEditorMode('CODE');
    setSaveState('SAVED');
    setNotesSaveState('SAVED');
    setCompanionMood('idle');
    setChatHistory(loadOracleChat(lessonId));
    if (notesTimerRef.current) {
      window.clearTimeout(notesTimerRef.current);
      notesTimerRef.current = null;
    }
    if (monacoRef.current) {
      for (const model of monacoRef.current.editor.getModels()) {
        monacoRef.current.editor.setModelMarkers(model, 'pyquest-syntax', []);
      }
    }

    api
      .getLesson(lessonId)
      .then((data) => {
        if (cancelled) return;
        setLesson(data);
        setFiles(data.files);
        initialFilesRef.current = { ...data.files };
        setNotesText(data.progress.notes ?? '');
        const fileKeys = Object.keys(data.files);
        const preferred =
          fileKeys.find((k) => k === data.entryFile || k.endsWith(data.entryFile)) ??
          fileKeys[0] ??
          '';
        setActiveFile(preferred);
        setLoading(false);
      })
      .catch((err: Error) => {
        if (cancelled) return;
        setErrorBanner(err.message);
        setLoading(false);
      });

    return () => {
      cancelled = true;
      if (autoSaveTimerRef.current) window.clearTimeout(autoSaveTimerRef.current);
      if (notesTimerRef.current) window.clearTimeout(notesTimerRef.current);
    };
  }, [lessonId]);

  const runningTestsRef = useRef(false);
  runningTestsRef.current = runningTests;

  const handleSave = useCallback(async () => {
    const currentLesson = lessonRef.current;
    if (!currentLesson || ASSESSMENT_MODES.has(currentLesson.mode)) return;
    if (autoSaveTimerRef.current) {
      window.clearTimeout(autoSaveTimerRef.current);
      autoSaveTimerRef.current = null;
    }
    setSaveState('SAVING');
    setErrorBanner(null);
    try {
      await api.saveDraft(currentLesson.id, filesRef.current);
      setSaveState('SAVED');
    } catch (err) {
      setSaveState('UNSAVED');
      setErrorBanner((err as Error).message);
    }
  }, []);

  const handleRunTests = useCallback(async () => {
    const currentLesson = lessonRef.current;
    if (!currentLesson || runningTestsRef.current || ASSESSMENT_MODES.has(currentLesson.mode)) return;
    if (autoSaveTimerRef.current) {
      window.clearTimeout(autoSaveTimerRef.current);
      autoSaveTimerRef.current = null;
    }
    runningTestsRef.current = true;
    setRunningTests(true);
    setTerminalCollapsed(false);
    setCompanionMood('running');
    emitCodeEvent({ type: 'run_start' });
    setSaveState('SAVING');
    setErrorBanner(null);
    const wasCompletedBefore = currentLesson.progress.status === 'COMPLETED';
    try {
      const res = await api.runTests(currentLesson.id, filesRef.current);
      setGradeResult(res.result);
      setSaveState('SAVED');
      setCompanionMood(res.result.passed ? 'victory' : 'fail');
      const totalCount = res.result.testCases.length;
      const passedCount = res.result.testCases.filter((tc) => tc.passed).length;
      const isColdClear =
        res.result.passed &&
        !res.progress.needsReview &&
        res.progress.hintsRevealed === 0 &&
        !res.progress.solutionRevealed;
      emitCodeEvent({
        type: 'grade_result',
        passed: res.result.passed,
        passedCount,
        totalCount,
        stage: res.result.stage,
        firstClear: res.result.passed && !wasCompletedBefore,
        isColdClear,
        isBoss: currentLesson.kind === 'BOSS',
      });
      const prevTier = liveHeroRef.current?.tier ?? 1;
      if (res.hero && res.hero.tier > prevTier) {
        setTierUpModal({ previousTier: prevTier, nextHero: res.hero });
      }
      if (res.hero) {
        setLiveHero(res.hero);
      }
      setLesson((prev) => (prev ? { ...prev, progress: res.progress } : prev));
      onProgressUpdated();
    } catch (err) {
      setSaveState('UNSAVED');
      setCompanionMood('fail');
      setErrorBanner((err as Error).message);
    } finally {
      runningTestsRef.current = false;
      setRunningTests(false);
    }
  }, [onProgressUpdated]);

  const handleSaveRef = useRef(handleSave);
  handleSaveRef.current = handleSave;
  const handleRunTestsRef = useRef(handleRunTests);
  handleRunTestsRef.current = handleRunTests;

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const isCtrlOrMeta = e.ctrlKey || e.metaKey;
      if (!isCtrlOrMeta || e.altKey) return;
      if (e.key === 'Enter' || e.code === 'Enter' || e.code === 'NumpadEnter') {
        e.preventDefault();
        e.stopPropagation();
        handleRunTestsRef.current();
      } else if (e.key === 's' || e.key === 'S') {
        e.preventDefault();
        e.stopPropagation();
        handleSaveRef.current();
      }
    };
    window.addEventListener('keydown', onKeyDown, true);
    return () => window.removeEventListener('keydown', onKeyDown, true);
  }, []);

  const syncMonacoDiagnostics = useCallback(
    (
      monaco: MonacoInstance | null,
      currentLesson: LessonDetail | null,
      currentRun: GradeResult | null,
      mode: string
    ) => {
      if (!monaco) return;
      const models = monaco.editor.getModels();
      for (const model of models) {
        monaco.editor.setModelMarkers(model, 'pyquest-syntax', []);
      }
      if (
        mode !== 'CODE' ||
        !currentLesson ||
        !currentRun ||
        currentRun.passed ||
        !currentRun.diagnostics ||
        currentRun.diagnostics.length === 0
      ) {
        return;
      }

      type MonacoModel = ReturnType<MonacoInstance['editor']['getModels']>[number];
      const markersByModel = new Map<
        MonacoModel,
        Parameters<MonacoInstance['editor']['setModelMarkers']>[2]
      >();

      for (const diag of currentRun.diagnostics) {
        const targetModel =
          models.find(
            (m: MonacoModel) =>
              m.uri.path.endsWith(`/${diag.file}`) || m.uri.path.endsWith(`/${activeFile}`)
          ) ?? editorRef.current?.getModel();
        if (!targetModel) continue;

        const maxLine = targetModel.getLineCount();
        const line = Math.min(Math.max(1, diag.line || 1), maxLine);
        const lineLength = targetModel.getLineLength(line);
        const startCol = diag.column && diag.column > 0 ? Math.min(diag.column, lineLength + 1) : 1;
        const endCol = Math.max(startCol + 1, lineLength + 1);

        const existing = markersByModel.get(targetModel) ?? [];
        existing.push({
          severity: monaco.MarkerSeverity.Error,
          message: diag.message,
          startLineNumber: line,
          startColumn: startCol,
          endLineNumber: line,
          endColumn: endCol,
        });
        markersByModel.set(targetModel, existing);
      }

      for (const [model, markers] of markersByModel.entries()) {
        monaco.editor.setModelMarkers(model, 'pyquest-syntax', markers);
      }
    },
    [activeFile]
  );

  useEffect(() => {
    syncMonacoDiagnostics(monacoRef.current, lesson, gradeResult, editorMode);
  }, [lesson, gradeResult, editorMode, activeFile, syncMonacoDiagnostics]);

  const handleEditorMount: OnMount = (editor, monaco) => {
    editorRef.current = editor;
    monacoRef.current = monaco;
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => {
      handleRunTestsRef.current();
    });
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => {
      handleSaveRef.current();
    });
    syncMonacoDiagnostics(monaco, lessonRef.current, gradeResult, editorMode);
  };

  const handleCodeChange = (value: string | undefined) => {
    const nextValue = value ?? '';
    setFiles((prev) => {
      const updated = { ...prev, [activeFile]: nextValue };
      filesRef.current = updated;
      return updated;
    });
    setSaveState('UNSAVED');
    const now = Date.now();
    if (now - lastTypingEventRef.current >= 1200) {
      lastTypingEventRef.current = now;
      emitCodeEvent({
        type: 'typing',
        hasReturnAnnotation: /->\s*[A-Za-z_[\]]/.test(nextValue),
      });
    }

    if (autoSaveTimerRef.current) {
      window.clearTimeout(autoSaveTimerRef.current);
    }
    autoSaveTimerRef.current = window.setTimeout(() => {
      const currentLesson = lessonRef.current;
      if (!currentLesson) return;
      setSaveState('SAVING');
      api
        .saveDraft(currentLesson.id, filesRef.current)
        .then(() => setSaveState('SAVED'))
        .catch(() => setSaveState('UNSAVED'));
    }, 800);
  };

  const handleRevealHint = async () => {
    if (!lesson) return;
    try {
      const res = await api.revealHint(lesson.id);
      setLesson((prev) =>
        prev ? { ...prev, unlockedHints: res.unlockedHints, progress: res.progress } : prev
      );
    } catch (err) {
      setErrorBanner((err as Error).message);
    }
  };

  const handleToggleFlag = async () => {
    if (!lesson || togglingFlag) return;
    setTogglingFlag(true);
    try {
      const updated = await api.toggleFlag(lesson.id, !lesson.progress.flagged);
      setLesson((prev) => (prev ? { ...prev, progress: updated } : prev));
      onProgressUpdated();
    } catch (err) {
      setErrorBanner((err as Error).message);
    } finally {
      setTogglingFlag(false);
    }
  };

  const persistNotes = useCallback(async (targetId: string, content: string) => {
    setNotesSaveState('SAVING');
    try {
      const updated = await api.saveNotes(targetId, content);
      setLesson((prev) =>
        prev && prev.id === targetId ? { ...prev, progress: updated } : prev
      );
      setNotesSaveState('SAVED');
    } catch (err) {
      setNotesSaveState('UNSAVED');
      setErrorBanner((err as Error).message);
    }
  }, []);

  const handleNotesChange = (value: string) => {
    setNotesText(value);
    setNotesSaveState('UNSAVED');
    if (notesTimerRef.current) window.clearTimeout(notesTimerRef.current);
    const currentId = lesson?.id;
    if (!currentId) return;
    notesTimerRef.current = window.setTimeout(() => {
      persistNotes(currentId, value);
    }, 650);
  };

  const handleSaveNotesNow = () => {
    if (!lesson) return;
    if (notesTimerRef.current) {
      window.clearTimeout(notesTimerRef.current);
      notesTimerRef.current = null;
    }
    persistNotes(lesson.id, notesText);
  };

  const handleReset = async () => {
    if (!lesson) return;
    if (!window.confirm('Reset your code in this lesson back to the starter template?')) return;
    try {
      const res = await api.resetLesson(lesson.id);
      setFiles(res.files);
      initialFilesRef.current = { ...res.files };
      setGradeResult(null);
      setSaveState('SAVED');
      setEditorMode('CODE');
      setCompanionMood('idle');
    } catch (err) {
      setErrorBanner((err as Error).message);
    }
  };

  const loadAndOpenSolution = async (targetMode: 'SOLUTION_DIFF' | 'SOLUTION_ONLY') => {
    if (!lesson) return;
    setLoadingSolution(true);
    try {
      const sol = solutionFiles ?? (await api.getSolution(lesson.id)).files;
      setSolutionFiles(sol);
      setLesson((prev) =>
        prev
          ? {
              ...prev,
              progress: { ...prev.progress, solutionRevealed: true },
            }
          : prev
      );
      setShowSolutionConfirm(false);
      setEditorMode(targetMode);
    } catch (err) {
      setErrorBanner((err as Error).message);
    } finally {
      setLoadingSolution(false);
    }
  };

  const handleApplySolution = async () => {
    if (!lesson || !solutionFiles) return;
    const updated = { ...filesRef.current, ...solutionFiles };
    filesRef.current = updated;
    setFiles(updated);
    setEditorMode('CODE');
    setSaveState('SAVING');
    setErrorBanner(null);
    try {
      await api.saveDraft(lesson.id, updated);
      setSaveState('SAVED');
    } catch (err) {
      setSaveState('UNSAVED');
      setErrorBanner((err as Error).message);
    }
  };

  const handleToggleSolution = () => {
    if (!lesson) return;
    if (editorMode !== 'CODE') {
      setEditorMode('CODE');
      return;
    }
    if (solutionFiles) {
      setEditorMode('SOLUTION_DIFF');
      return;
    }
    if (lesson.progress.status === 'COMPLETED') {
      loadAndOpenSolution('SOLUTION_DIFF');
    } else {
      setShowSolutionConfirm(true);
    }
  };

  const jumpToDiagnostic = (diag: Diagnostic) => {
    setEditorMode('CODE');
    const matchingKey = Object.keys(files).find(
      (k) => k === diag.file || k.endsWith(diag.file)
    );
    if (matchingKey) setActiveFile(matchingKey);

    window.setTimeout(() => {
      const ed = editorRef.current;
      if (!ed) return;
      const line = Math.max(1, diag.line || 1);
      const col = Math.max(1, diag.column || 1);
      ed.revealLineInCenter(line);
      ed.setPosition({ lineNumber: line, column: col });
      ed.focus();
    }, 40);
  };

  const updateChatHistory = (targetLessonId: string, updater: (prev: ChatMessage[]) => ChatMessage[]) => {
    setChatHistory((prev) => {
      const next = updater(prev);
      saveOracleChat(targetLessonId, next);
      return next;
    });
  };

  const submitOracleQuestion = async (rawQuestion: string) => {
    const currentLesson = lessonRef.current;
    const userQ = rawQuestion.trim();
    if (!currentLesson || !userQ || askingOracle) return;
    const activeLessonId = currentLesson.id;
    const historyWindow = chatHistory.slice(-6).map((m) => ({ role: m.role, text: m.text }));
    setQuestion('');
    updateChatHistory(activeLessonId, (prev) => [...prev, { role: 'user', text: userQ }]);
    setAskingOracle(true);
    try {
      const diagSummary = gradeResult?.summary ?? currentLesson.progress.lastDiagnostics ?? '';
      const res = await api.askOracle(
        activeLessonId,
        userQ,
        filesRef.current,
        diagSummary,
        historyWindow
      );
      updateChatHistory(activeLessonId, (prev) => [
        ...prev,
        {
          role: 'oracle',
          text: res.answer,
          provider: res.provider,
          mode: res.mode,
          citations: res.citations,
          sources: res.citedSources,
          reasoningSteps: res.reasoningSteps,
          guardrailTriggered: res.guardrailTriggered,
          latencyMs: res.latencyMs,
        },
      ]);
    } catch (err) {
      updateChatHistory(activeLessonId, (prev) => [
        ...prev,
        { role: 'oracle', text: `Oracle error: ${(err as Error).message}`, provider: 'error' },
      ]);
    } finally {
      setAskingOracle(false);
    }
  };

  const handleAskOracle = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitOracleQuestion(question);
  };

  const startHorizontalResize = (e: React.MouseEvent) => {
    e.preventDefault();
    const container = splitContainerRef.current;
    if (!container) return;
    const onMove = (ev: MouseEvent) => {
      const rect = container.getBoundingClientRect();
      if (rect.width <= 0) return;
      const pct = Math.min(66, Math.max(24, ((ev.clientX - rect.left) / rect.width) * 100));
      setLeftPanePct(pct);
      try {
        localStorage.setItem(LEFT_PANE_STORAGE_KEY, String(Math.round(pct)));
      } catch {
        // ignore
      }
    };
    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  };

  const startVerticalResize = (e: React.MouseEvent) => {
    e.preventDefault();
    const rightPane = rightPaneRef.current;
    if (!rightPane) return;
    const onMove = (ev: MouseEvent) => {
      const rect = rightPane.getBoundingClientRect();
      const nextHeight = Math.min(520, Math.max(130, rect.bottom - ev.clientY));
      setTerminalHeightPx(nextHeight);
      try {
        localStorage.setItem(TERMINAL_HEIGHT_STORAGE_KEY, String(Math.round(nextHeight)));
      } catch {
        // ignore
      }
    };
    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  };

  if (loading || !lesson) {
    return (
      <div className="min-h-screen bg-[#0D1017] text-[#F8FAFC] flex items-center justify-center gap-3">
        {errorBanner ? (
          <div className="text-[#F45D78] text-sm font-medium">{errorBanner}</div>
        ) : (
          <>
            <Loader2 className="w-5 h-5 animate-spin text-[#F5B942]" />
            <span className="text-sm font-medium text-slate-300">Loading stage #{lessonId}...</span>
          </>
        )}
      </div>
    );
  }

  const fileList = Object.keys(files);
  const isBossLesson = lesson.kind === 'BOSS';
  const isWebLesson = lesson.runtime === 'WEB_INTEGRATION';
  const isAssessmentLesson = ASSESSMENT_MODES.has(lesson.mode);
  const isCleared = lesson.progress.status === 'COMPLETED';
  const isFlagged = lesson.progress.flagged;

  let companionSpeech: string | null = null;
  if (runningTests) {
    companionSpeech = 'Running isolated pytest suite...';
  } else if (assessmentResult) {
    companionSpeech = assessmentResult.passed
      ? `Decisions verified (${assessmentResult.score}/${assessmentResult.total}) — stage cleared!`
      : `Scored ${assessmentResult.score}/${assessmentResult.total}. Inspect the per-option explanations and retry.`;
  } else if (gradeResult) {
    if (gradeResult.passed) {
      if (isBossLesson) {
        companionSpeech =
          'Boss defeated! Visit the Realm Campfire to lock in your engineering takeaway.';
      } else if (
        lesson.progress.needsReview ||
        lesson.progress.hintsRevealed > 0 ||
        lesson.progress.solutionRevealed
      ) {
        companionSpeech =
          'Stage cleared (Assisted)! Try Reset later for a Cold Clear without hints.';
      } else {
        companionSpeech = 'Cold Clear! Zero hints, zero solution peeks — pure mastery.';
      }
    } else if (gradeResult.stage === 'SYNTAX' && gradeResult.diagnostics.length > 0) {
      const firstDiag = gradeResult.diagnostics[0];
      companionSpeech = `Syntax error at ${firstDiag.file}:${firstDiag.line} — click Jump in the Battle Log.`;
    } else if (gradeResult.stage === 'EXECUTION') {
      companionSpeech = `Execution halted: ${gradeResult.summary}`;
    } else if (gradeResult.testCases.length > 0) {
      const passedCount = gradeResult.testCases.filter((tc) => tc.passed).length;
      const firstFail = gradeResult.testCases.find((tc) => !tc.passed);
      companionSpeech = `${passedCount}/${gradeResult.testCases.length} tests passing. Inspect ${firstFail?.name ?? 'the failing assertion'} or open the Tests tab.`;
    } else {
      companionSpeech = gradeResult.summary;
    }
  }

  return (
    <div className="h-screen flex flex-col bg-[#0D1017] text-[#F8FAFC] overflow-hidden">
      {/* Slim Workspace Header with Ghost Secondary Actions */}
      <header className="h-14 shrink-0 border-b border-white/[0.08] bg-[#0D1017] px-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <button
            type="button"
            onClick={onBackToDashboard}
            className="hidden sm:inline-flex items-center px-2.5 py-1.5 rounded-md text-xs font-medium text-slate-400 hover:text-white hover:bg-[#1C2230] cursor-pointer shrink-0 transition"
          >
            World Map
          </button>

          <button
            type="button"
            onClick={() => onBackToModule(lesson.moduleId)}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs font-medium text-slate-200 hover:text-[#F5B942] hover:bg-[#1C2230] cursor-pointer shrink-0 transition"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            <span>Realm</span>
          </button>

          <div className="h-4 w-px bg-white/[0.1] hidden sm:block shrink-0" />

          <div className="flex items-center gap-2.5 min-w-0">
            <span
              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-semibold shrink-0 ${
                isBossLesson
                  ? 'bg-[#F45D78]/15 text-[#F45D78]'
                  : 'bg-[#38BDF8]/12 text-[#38BDF8]'
              }`}
            >
              {isBossLesson ? (
                isCleared ? (
                  <PixelCrownIcon className="w-3 h-3" />
                ) : (
                  <PixelSkullIcon className="w-3 h-3" />
                )
              ) : isWebLesson ? (
                <PixelBoltIcon className="w-3 h-3" />
              ) : (
                <PixelPythonIcon className="w-3 h-3" />
              )}
              <span>{isBossLesson ? `Boss #${lesson.id}` : `#${lesson.id}`}</span>
            </span>

            <span className="font-semibold text-sm text-[#F8FAFC] truncate">{lesson.title}</span>

            {isCleared && (
              <span className="hidden md:inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[#2DD4A0]/15 text-[#2DD4A0] text-[11px] font-medium shrink-0">
                <PixelCheckIcon className="w-3 h-3" />
                <span>Cleared</span>
              </span>
            )}
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          {onOpenCommandPalette && (
            <button
              type="button"
              onClick={onOpenCommandPalette}
              title="Quick Jump (Ctrl+K)"
              className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs font-medium text-slate-300 hover:text-white hover:bg-[#1C2230] cursor-pointer transition"
            >
              <Search className="w-3.5 h-3.5 text-[#F5B942]" />
              <span className="hidden xl:inline">Jump</span>
            </button>
          )}
          <div className="hidden md:flex items-center mr-1">
            <button
              type="button"
              disabled={!lesson.prevLessonId}
              onClick={() => lesson.prevLessonId && onNavigateLesson(lesson.prevLessonId)}
              title="Previous stage"
              className="p-1.5 rounded-md text-slate-400 hover:text-white hover:bg-[#1C2230] disabled:opacity-30 cursor-pointer disabled:cursor-not-allowed transition"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              type="button"
              disabled={!lesson.nextLessonId}
              onClick={() => lesson.nextLessonId && onNavigateLesson(lesson.nextLessonId)}
              title="Next stage"
              className="p-1.5 rounded-md text-slate-400 hover:text-white hover:bg-[#1C2230] disabled:opacity-30 cursor-pointer disabled:cursor-not-allowed transition"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>

          {/* Clean Ghost Buttons */}
          <button
            type="button"
            onClick={handleToggleFlag}
            disabled={togglingFlag}
            title="Flag this stage for later review"
            className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs font-medium cursor-pointer transition ${
              isFlagged
                ? 'bg-[#F45D78]/15 text-[#F45D78]'
                : 'text-slate-300 hover:text-white hover:bg-[#1C2230]'
            }`}
          >
            <PixelFlagIcon className="w-3.5 h-3.5" />
            <span className="hidden xl:inline">{isFlagged ? 'Flagged' : 'Flag'}</span>
          </button>

          {!isAssessmentLesson && (
            <>
              <button
                type="button"
                onClick={handleToggleSolution}
                disabled={loadingSolution}
                title="Compare or inspect reference solution"
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs font-medium cursor-pointer transition ${
                  editorMode !== 'CODE'
                    ? 'bg-[#F5B942]/15 text-[#F5B942]'
                    : 'text-slate-300 hover:text-white hover:bg-[#1C2230]'
                }`}
              >
                <Eye className="w-3.5 h-3.5" />
                <span className="hidden xl:inline">
                  {editorMode !== 'CODE' ? 'Back to Code' : 'Solution'}
                </span>
              </button>

              <button
                type="button"
                onClick={handleReset}
                title="Reset starter files"
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-slate-300 hover:text-white hover:bg-[#1C2230] text-xs font-medium cursor-pointer transition"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span className="hidden xl:inline">Reset</span>
              </button>

              <button
                type="button"
                onClick={handleSave}
                title="Save draft (Ctrl+S)"
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-slate-300 hover:text-white hover:bg-[#1C2230] text-xs font-medium cursor-pointer transition"
              >
                <Save className="w-3.5 h-3.5" />
                <span className="hidden xl:inline">Save</span>
              </button>

              <button
                type="button"
                onClick={handleRunTests}
                disabled={runningTests}
                className="ml-1 inline-flex items-center gap-1.5 px-4 py-1.5 disabled:opacity-50 text-xs font-semibold cursor-pointer rpg-btn-emerald"
              >
                {runningTests ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <PixelSwordIcon className="w-3.5 h-3.5" />
                )}
                <span>{runningTests ? 'Grading...' : 'Run & Grade'}</span>
              </button>
            </>
          )}
        </div>
      </header>

      {/* Hero Companion Tier-Up Evolution Modal */}
      {tierUpModal && (
        <div
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-[2px] flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Hero Evolution Unlocked"
        >
          <div className="rpg-panel-gold max-w-md w-full p-6 space-y-5 text-center shadow-2xl">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[#F5B942]/15 text-[#F5B942] text-xs font-semibold">
              <Sparkles className="w-3.5 h-3.5" />
              <span>Hero Evolution Unlocked!</span>
            </div>

            <div className="flex items-center justify-center gap-5 py-2">
              <div className="p-2.5 rounded-xl bg-[#0D1017] border border-white/[0.08] opacity-70">
                <HeroCompanionSprite
                  tier={tierUpModal.previousTier}
                  mood="idle"
                  className="w-14 h-14"
                />
              </div>
              <ArrowRight className="w-5 h-5 text-[#F5B942]" />
              <div className="p-3 rounded-xl bg-[#0D1017] border border-[#F5B942]/60 shadow-lg">
                <HeroCompanionSprite
                  tier={tierUpModal.nextHero.tier}
                  mood="victory"
                  className="w-16 h-16"
                />
              </div>
            </div>

            <div className="space-y-1">
              <h2 className="text-lg font-bold text-[#F8FAFC]">
                Tier {tierUpModal.nextHero.tier}: {tierUpModal.nextHero.title}
              </h2>
              <p className="text-xs text-[#38BDF8] font-medium">
                {tierUpModal.nextHero.subtitle}
              </p>
              <p className="text-xs text-slate-400 pt-1">
                {tierUpModal.nextHero.completedModules} realms mastered •{' '}
                {tierUpModal.nextHero.earnedXp} XP earned
              </p>
            </div>

            <button
              type="button"
              onClick={() => setTierUpModal(null)}
              className="w-full py-2.5 px-4 text-xs font-semibold rpg-btn-gold cursor-pointer"
            >
              Continue Quest
            </button>
          </div>
        </div>
      )}

      {/* Reference Solution Confirmation Modal */}
      {showSolutionConfirm && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-[2px] flex items-center justify-center p-4">
          <div className="rpg-panel-gold max-w-md w-full p-6 space-y-4">
            <div className="flex items-center gap-2.5 text-[#F5B942] text-sm font-semibold">
              <PixelPotionIcon className="w-4 h-4" />
              <span>Reveal Reference Solution?</span>
            </div>
            <p className="text-sm text-slate-300 leading-relaxed">
              You haven&apos;t cleared Stage <strong className="text-[#F5B942]">#{lesson.id}</strong>{' '}
              yet ({lesson.unlockedHints.length}/{lesson.totalHints} progressive hints unlocked). Try
              unlocking hints first before inspecting the reference solution.
            </p>
            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => {
                  setShowSolutionConfirm(false);
                  setLeftTab('hints');
                }}
                className="px-3.5 py-2 rounded-md text-slate-300 hover:text-white hover:bg-[#1C2230] text-xs font-medium cursor-pointer transition"
              >
                Try Hints First
              </button>
              <button
                type="button"
                onClick={() => loadAndOpenSolution('SOLUTION_DIFF')}
                className="px-3.5 py-2 text-xs font-semibold cursor-pointer rpg-btn-gold"
              >
                Reveal Solution
              </button>
            </div>
          </div>
        </div>
      )}

      {errorBanner && (
        <div className="bg-[#2B131B] border-b border-[#F45D78]/40 px-4 py-2 text-xs text-[#FDA4AF] flex items-center justify-between">
          <span>Error: {errorBanner}</span>
          <button
            type="button"
            onClick={() => setErrorBanner(null)}
            className="text-[#F45D78] hover:text-white cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {isAssessmentLesson && lesson.assessment ? (
        <AssessmentWorkspace
          lesson={lesson}
          onSubmitted={(res) => {
            setAssessmentResult(res);
            setCompanionMood(res.passed ? 'victory' : 'fail');
            const prevTier = liveHeroRef.current?.tier ?? 1;
            if (res.hero && res.hero.tier > prevTier) {
              setTierUpModal({ previousTier: prevTier, nextHero: res.hero });
            }
            if (res.hero) {
              setLiveHero(res.hero);
            }
            setLesson((prev) => (prev ? { ...prev, progress: res.progress } : prev));
            onProgressUpdated();
          }}
          onNavigateNext={() => lesson.nextLessonId && onNavigateLesson(lesson.nextLessonId)}
          onBackToModule={onBackToModule}
        />
      ) : (
        <>
          {/* Mobile / Half-Screen Pane Toggle (< 1024px) */}
          <div className="lg:hidden shrink-0 border-b border-white/[0.08] bg-[#121620] px-3 py-2 flex items-center gap-2">
        <button
          type="button"
          onClick={() => setMobilePane('guide')}
          className={`flex-1 py-1.5 rounded-md text-xs font-semibold cursor-pointer transition ${
            mobilePane === 'guide'
              ? 'bg-[#F5B942] text-[#0D1017]'
              : 'bg-[#0D1017] text-slate-300 border border-white/[0.08]'
          }`}
        >
          Guide, Tests &amp; Oracle
        </button>
        <button
          type="button"
          onClick={() => setMobilePane('code')}
          className={`flex-1 py-1.5 rounded-md text-xs font-semibold cursor-pointer transition ${
            mobilePane === 'code'
              ? 'bg-[#2DD4A0] text-[#07130F]'
              : 'bg-[#0D1017] text-slate-300 border border-white/[0.08]'
          }`}
        >
          Code &amp; Battle Log
        </button>
      </div>

      {/* Resizable Split-Screen Workspace */}
      <div ref={splitContainerRef} className="flex-1 flex flex-col lg:flex-row min-h-0">
        {/* LEFT PANE */}
        <div
          style={{ '--left-pane-w': `${leftPanePct}%` } as React.CSSProperties}
          className={`${
            mobilePane === 'guide' ? 'flex flex-1 min-h-0' : 'hidden'
          } lg:flex w-full lg:w-[var(--left-pane-w)] shrink-0 flex-col min-h-0 bg-[#0D1017]`}
        >
          <div className="h-11 shrink-0 border-b border-white/[0.08] bg-[#121620] px-3 flex items-center gap-1 overflow-x-auto whitespace-nowrap">
            <button
              type="button"
              onClick={() => setLeftTab('concept')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[13px] font-medium cursor-pointer shrink-0 transition ${
                leftTab === 'concept'
                  ? 'bg-[#1C2230] text-[#F5B942]'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
              }`}
            >
              <PixelScrollIcon className="w-3.5 h-3.5" />
              <span>Concept</span>
            </button>

            <button
              type="button"
              onClick={() => setLeftTab('hints')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[13px] font-medium cursor-pointer shrink-0 transition ${
                leftTab === 'hints'
                  ? 'bg-[#1C2230] text-[#F5B942]'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
              }`}
            >
              <PixelPotionIcon className="w-3.5 h-3.5" />
              <span>
                Hints ({lesson.unlockedHints.length}/{lesson.totalHints})
              </span>
            </button>

            <button
              type="button"
              onClick={() => setLeftTab('tests')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[13px] font-medium cursor-pointer shrink-0 transition ${
                leftTab === 'tests'
                  ? 'bg-[#1C2230] text-[#2DD4A0]'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
              }`}
            >
              <FileCheck2 className="w-3.5 h-3.5 text-[#2DD4A0]" />
              <span>Tests ({Object.keys(lesson.testFiles ?? {}).length})</span>
            </button>

            <button
              type="button"
              onClick={() => setLeftTab('notes')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[13px] font-medium cursor-pointer shrink-0 transition ${
                leftTab === 'notes'
                  ? 'bg-[#1C2230] text-[#38BDF8]'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
              }`}
            >
              <StickyNote className="w-3.5 h-3.5 text-[#38BDF8]" />
              <span>Notes</span>
              {notesText.trim().length > 0 && (
                <span className="w-1.5 h-1.5 rounded-full bg-[#38BDF8] inline-block" aria-hidden="true" />
              )}
            </button>

            <button
              type="button"
              onClick={() => setLeftTab('oracle')}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[13px] font-medium cursor-pointer shrink-0 transition ${
                leftTab === 'oracle'
                  ? 'bg-[#1C2230] text-[#A78BFA]'
                  : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
              }`}
            >
              <PixelBotIcon className="w-3.5 h-3.5" />
              <span>Oracle</span>
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-6 bg-[#0D1017]">
            {leftTab === 'concept' && (
              <div className="space-y-6">
                <div className="rpg-panel p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-400">
                      {lesson.moduleTitle}
                    </span>
                    <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#F5B942]">
                      <PixelCoinIcon className="w-3.5 h-3.5" />
                      <span>+{lesson.xp} XP</span>
                    </span>
                  </div>

                  <p className="text-sm text-[#F8FAFC] leading-relaxed">
                    <span className="text-[#2DD4A0] font-semibold mr-1.5">Objective:</span>
                    {lesson.objective}
                  </p>

                  <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] bg-white/[0.05] text-slate-300">
                      {isWebLesson ? (
                        <PixelBoltIcon className="w-3 h-3" />
                      ) : (
                        <PixelPythonIcon className="w-3 h-3" />
                      )}
                      <span>{isWebLesson ? 'Web & AI' : 'Python 3.13'}</span>
                    </span>
                    {(() => {
                      const badge = PRODUCTION_MODE_BADGES[lesson.mode];
                      return (
                        <span
                          className={`px-2 py-0.5 rounded-md text-[11px] font-medium ${
                            badge?.className ?? 'bg-white/[0.05] text-slate-300'
                          }`}
                        >
                          {badge?.label ?? lesson.mode}
                        </span>
                      );
                    })()}
                    {lesson.tags.map((tag) => (
                      <span
                        key={tag}
                        className="px-2 py-0.5 rounded-md text-[11px] bg-white/[0.05] text-[#BAE6FD]"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>

                <MarkdownRenderer markdown={lesson.conceptMarkdown} />
              </div>
            )}

            {leftTab === 'hints' && (
              <div className="space-y-4">
                <div className="rpg-panel p-4 flex items-center justify-between gap-3">
                  <div>
                    <h3 className="text-sm font-semibold text-[#F5B942]">Progressive Hints</h3>
                    <p className="text-xs text-slate-400 mt-0.5">
                      Reveal tactical clues one level at a time before inspecting the solution.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={handleRevealHint}
                    disabled={lesson.unlockedHints.length >= lesson.totalHints}
                    className="px-3.5 py-2 disabled:opacity-40 text-xs font-semibold cursor-pointer shrink-0 rpg-btn-gold"
                  >
                    {lesson.unlockedHints.length >= lesson.totalHints
                      ? 'All Unlocked'
                      : `Unlock Hint #${lesson.unlockedHints.length + 1}`}
                  </button>
                </div>

                {lesson.unlockedHints.length === 0 ? (
                  <div className="text-center py-12 border border-dashed border-white/[0.1] rounded-lg text-xs text-slate-400">
                    No hints unlocked yet. Click &quot;Unlock Hint #1&quot; above if you get stuck.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {lesson.unlockedHints.map((hint, idx) => (
                      <div key={idx} className="rpg-panel-gold p-4 space-y-2">
                        <div className="text-xs font-semibold text-[#F5B942]">Hint #{idx + 1}</div>
                        <MarkdownRenderer markdown={hint} />
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {leftTab === 'tests' && (
              <div className="space-y-4">
                <div className="rpg-panel p-4 space-y-1">
                  <div className="text-sm font-semibold text-[#2DD4A0] flex items-center gap-2">
                    <FileCheck2 className="w-4 h-4" />
                    <span>Verification Suite (`pytest`)</span>
                  </div>
                  <p className="text-xs text-slate-400 leading-relaxed">
                    Read-only pytest verification suite executed in the isolated runner. Inspect
                    expected signatures, edge cases, and test doubles.
                  </p>
                </div>

                {Object.entries(lesson.testFiles ?? {}).length === 0 ? (
                  <div className="text-center py-12 border border-dashed border-white/[0.1] rounded-lg text-xs text-slate-400">
                    No test files exposed for this stage.
                  </div>
                ) : (
                  <div className="space-y-4">
                    {Object.entries(lesson.testFiles ?? {}).map(([testPath, content]) => (
                      <div
                        key={testPath}
                        className="rounded-lg border border-white/[0.08] bg-[#0B0E14] overflow-hidden"
                      >
                        <div className="px-3.5 py-2 bg-[#121620] border-b border-white/[0.08] flex items-center justify-between text-xs font-mono text-[#BAE6FD]">
                          <span>tests/{testPath}</span>
                          <span className="text-[11px] text-slate-500">read-only</span>
                        </div>
                        <pre className="p-4 text-[12.5px] leading-[1.6] font-mono text-[#E2E8F0] overflow-x-auto">
                          <code>{content}</code>
                        </pre>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {leftTab === 'notes' && (
              <div className="h-full flex flex-col gap-3">
                <div className="rpg-panel p-4 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h3 className="text-sm font-semibold text-[#38BDF8]">Personal Study Notes</h3>
                    <p className="text-xs text-slate-400 mt-0.5">
                      Capture mental models, Python edge cases, or LinkedIn bullets (saved in SQLite).
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span
                      className={`px-2 py-0.5 rounded text-[11px] font-medium ${
                        notesSaveState === 'SAVED'
                          ? 'bg-[#2DD4A0]/15 text-[#2DD4A0]'
                          : notesSaveState === 'SAVING'
                            ? 'bg-[#F5B942]/15 text-[#F5B942]'
                            : 'bg-white/[0.06] text-slate-300'
                      }`}
                    >
                      {notesSaveState === 'SAVED'
                        ? 'Saved'
                        : notesSaveState === 'SAVING'
                          ? 'Saving...'
                          : 'Unsaved'}
                    </span>
                    <button
                      type="button"
                      onClick={handleSaveNotesNow}
                      disabled={notesSaveState === 'SAVING'}
                      className="px-2.5 py-1 rounded-md text-slate-300 hover:text-white hover:bg-[#1C2230] text-xs font-medium cursor-pointer transition"
                    >
                      Save
                    </button>
                  </div>
                </div>

                <textarea
                  value={notesText}
                  onChange={(e) => handleNotesChange(e.target.value)}
                  placeholder="Jot down takeaways, edge cases, or LinkedIn snippet drafts for this stage..."
                  className="flex-1 min-h-[260px] w-full bg-[#0B0E14] border border-white/[0.08] focus:border-[#F5B942]/60 rounded-lg p-4 text-sm text-[#F8FAFC] placeholder-slate-500 leading-relaxed resize-none focus:outline-none"
                />
              </div>
            )}

            {leftTab === 'oracle' && (
              <div className="h-full flex flex-col justify-between gap-4">
                <div className="space-y-3 overflow-y-auto pr-1">
                  <div className="rpg-panel p-4 text-xs text-slate-300 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <div className="text-xs font-semibold text-[#A78BFA] flex items-center gap-2">
                        <PixelBotIcon className="w-4 h-4" />
                        <span>RAG Oracle</span>
                      </div>
                      {chatHistory.length > 0 && (
                        <button
                          type="button"
                          onClick={() => updateChatHistory(lesson.id, () => [])}
                          title="Clear chat history for this stage"
                          className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] text-slate-400 hover:text-[#F45D78] hover:bg-white/[0.05] cursor-pointer transition"
                        >
                          <Trash2 className="w-3 h-3" />
                          <span>Clear</span>
                        </button>
                      )}
                    </div>
                    <p className="text-slate-400 leading-relaxed">
                      Ask about your code or pytest diagnostics. Active files,{' '}
                      <code className="bg-slate-400/[0.14] text-[#BAE6FD] px-1 rounded">
                        concept.md
                      </code>
                      , and the latest test summary are sent automatically.
                    </p>
                  </div>

                  {chatHistory.map((msg, i) => (
                    <div
                      key={i}
                      className={`p-4 text-xs space-y-2 rounded-lg border ${
                        msg.role === 'user'
                          ? 'bg-[#1C2230] border-[#F5B942]/35 text-[#FDE68A] ml-6'
                          : msg.guardrailTriggered
                            ? 'bg-[#231219] border-[#F45D78]/45 text-[#FECDD3] mr-2'
                            : 'bg-[#151923] border-white/[0.08] text-[#F8FAFC] mr-2'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold text-slate-400">
                        <span>
                          {msg.role === 'user' ? 'You' : `Oracle · ${msg.provider ?? 'rag'}`}
                        </span>
                        {msg.role === 'oracle' && (
                          <div className="flex items-center gap-1.5">
                            {msg.guardrailTriggered ? (
                              <span className="px-2 py-0.5 rounded bg-[#F45D78]/20 text-[#FDA4AF] font-medium">
                                Guardrail Blocked
                              </span>
                            ) : (
                              <span
                                className={`px-2 py-0.5 rounded font-medium ${
                                  msg.mode === 'live-llm'
                                    ? 'bg-[#A78BFA]/20 text-[#DDD6FE]'
                                    : msg.mode === 'stub'
                                      ? 'bg-[#F5B942]/15 text-[#FDE68A]'
                                      : 'bg-[#2DD4A0]/15 text-[#2DD4A0]'
                                }`}
                              >
                                {msg.mode === 'live-llm'
                                  ? 'Live LLM'
                                  : msg.mode === 'stub'
                                    ? 'DIY Capstone Stub'
                                    : 'Offline RAG'}
                              </span>
                            )}
                            {typeof msg.latencyMs === 'number' && (
                              <span className="font-mono text-[10px] text-slate-500">
                                {msg.latencyMs}ms
                              </span>
                            )}
                          </div>
                        )}
                      </div>
                      <MarkdownRenderer markdown={msg.text} />
                      {msg.citations && msg.citations.length > 0 && (
                        <div className="pt-2 border-t border-white/[0.06] space-y-1.5">
                          <div className="text-[11px] font-semibold text-slate-400">
                            Grounded Citations
                          </div>
                          <div className="flex flex-col gap-1.5">
                            {msg.citations.map((c, idx) => (
                              <button
                                key={`${c.lessonId}-${idx}`}
                                type="button"
                                onClick={() => onNavigateLesson(c.lessonId)}
                                className="text-left p-2 rounded-md bg-[#0D1017] border border-white/[0.06] hover:border-[#38BDF8]/40 transition cursor-pointer"
                              >
                                <div className="flex items-center justify-between gap-2 text-[11px]">
                                  <span className="font-mono text-[#38BDF8] font-semibold">
                                    [{c.lessonId}] {c.title}
                                  </span>
                                  <span className="font-mono text-slate-500">
                                    {Math.round(c.score * 100)}%
                                  </span>
                                </div>
                                <p className="text-[11px] text-slate-400 mt-0.5 line-clamp-2">
                                  {c.snippet}
                                </p>
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                      {msg.reasoningSteps && msg.reasoningSteps.length > 0 && (
                        <details className="pt-2 border-t border-white/[0.06] text-[11px] text-slate-400">
                          <summary className="cursor-pointer select-none font-medium text-slate-300 hover:text-white transition">
                            Agentic RAG Trace ({msg.reasoningSteps.length} steps)
                          </summary>
                          <ol className="mt-1.5 space-y-1 pl-4 list-decimal font-mono text-[10.5px] text-slate-400">
                            {msg.reasoningSteps.map((step, stepIdx) => (
                              <li key={stepIdx}>{step}</li>
                            ))}
                          </ol>
                        </details>
                      )}
                      {(!msg.citations || msg.citations.length === 0) &&
                        msg.sources &&
                        msg.sources.length > 0 && (
                          <div className="pt-2 border-t border-white/[0.06] text-[11px] font-mono text-slate-400">
                            Sources: {msg.sources.join(', ')}
                          </div>
                        )}
                    </div>
                  ))}
                </div>

                <div className="pt-3 border-t border-white/[0.08] space-y-2.5">
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      {
                        label: 'Diagnose test failure',
                        prompt: 'Why is my latest pytest check failing? Inspect my code.',
                      },
                      {
                        label: 'Inspect my code gaps',
                        prompt: 'Inspect my current code structure and point out missing steps.',
                      },
                      {
                        label: 'Prerequisite concepts',
                        prompt: 'Which earlier lesson covers the core pattern needed here?',
                      },
                      {
                        label: '3-line syntax example',
                        prompt: 'Show a concise syntax example of the concept for this stage.',
                      },
                    ].map((chip) => (
                      <button
                        key={chip.label}
                        type="button"
                        disabled={askingOracle}
                        onClick={() => submitOracleQuestion(chip.prompt)}
                        className="px-2.5 py-1 rounded-md bg-[#121620] hover:bg-[#1C2230] border border-white/[0.08] hover:border-[#A78BFA]/50 text-[11px] font-medium text-slate-300 hover:text-white disabled:opacity-40 cursor-pointer transition"
                      >
                        {chip.label}
                      </button>
                    ))}
                  </div>

                  <form onSubmit={handleAskOracle} className="flex gap-2">
                    <input
                      type="text"
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      placeholder="Ask the Oracle about your Python code or error..."
                      className="flex-1 bg-[#0B0E14] border border-white/[0.08] rounded-md px-3 py-2 text-xs text-[#F8FAFC] placeholder-slate-500 focus:outline-none focus:border-[#F5B942]/60"
                    />
                    <button
                      type="submit"
                      disabled={askingOracle || !question.trim()}
                      className="px-3.5 py-2 disabled:opacity-40 text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer rpg-btn-gold"
                    >
                      {askingOracle ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <Send className="w-3.5 h-3.5" />
                      )}
                      <span>Ask</span>
                    </button>
                  </form>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Horizontal Draggable Divider */}
        <div
          onMouseDown={startHorizontalResize}
          title="Drag to resize left/right split"
          className="hidden lg:flex w-1.5 shrink-0 bg-[#121620] hover:bg-[#F5B942]/40 border-x border-white/[0.06] cursor-col-resize items-center justify-center transition select-none"
        />

        {/* RIGHT PANE: Obsidian Monaco Editor + Battle Log */}
        <div
          ref={rightPaneRef}
          className={`${
            mobilePane === 'code' ? 'flex' : 'hidden'
          } lg:flex flex-1 flex-col min-h-0 min-w-0 bg-[#0F131C]`}
        >
          <div className="h-11 shrink-0 border-b border-white/[0.08] bg-[#121620] px-3 flex items-center justify-between gap-2 overflow-x-auto">
            <div className="flex items-center gap-1.5">
              {fileList.map((filePath) => {
                const simpleName = filePath.split('/').pop() ?? filePath;
                const isSelected = filePath === activeFile;
                const hasDiag = Boolean(
                  gradeResult &&
                    !gradeResult.passed &&
                    gradeResult.diagnostics?.some(
                      (d) => d.file === filePath || filePath.endsWith(d.file)
                    )
                );
                const differsFromSolution = Boolean(
                  editorMode !== 'CODE' &&
                    solutionFiles &&
                    solutionFiles[filePath] !== undefined &&
                    files[filePath] !== solutionFiles[filePath]
                );
                const isDirty = files[filePath] !== initialFilesRef.current[filePath];
                return (
                  <button
                    key={filePath}
                    type="button"
                    onClick={() => setActiveFile(filePath)}
                    title={
                      differsFromSolution
                        ? `${filePath} (differs from reference solution)`
                        : hasDiag
                          ? `${filePath} (syntax diagnostic)`
                          : isDirty
                            ? `${filePath} (modified)`
                            : filePath
                    }
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-mono cursor-pointer transition ${
                      isSelected
                        ? 'bg-[#1C2230] text-[#F5B942] border border-white/[0.08]'
                        : 'text-slate-400 hover:text-white hover:bg-white/[0.04]'
                    }`}
                  >
                    <FileCode2 className="w-3.5 h-3.5 text-[#F5B942]" />
                    <span>{simpleName}</span>
                    {differsFromSolution ? (
                      <span
                        className="w-2 h-2 rounded-full bg-[#2DD4A0]"
                        aria-label="Differs from reference solution"
                      />
                    ) : hasDiag ? (
                      <span
                        className="w-2 h-2 rounded-full bg-[#F45D78]"
                        aria-label="Syntax diagnostic"
                      />
                    ) : isDirty ? (
                      <span
                        className="w-1.5 h-1.5 rounded-full bg-[#F5B942]"
                        aria-label="Modified from initial"
                      />
                    ) : null}
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-2 shrink-0">
              {editorMode !== 'CODE' && solutionFiles && (
                <>
                  {(() => {
                    const solKeys = Object.keys(solutionFiles);
                    const diffCount = solKeys.filter(
                      (k) => files[k] !== solutionFiles[k]
                    ).length;
                    return (
                      <button
                        type="button"
                        onClick={handleApplySolution}
                        disabled={diffCount === 0}
                        title={
                          solKeys.length > 1
                            ? `Apply all ${solKeys.length} reference solution files into your workspace`
                            : 'Apply reference solution into your workspace'
                        }
                        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-[#2DD4A0]/35 bg-[#2DD4A0]/15 text-[#2DD4A0] hover:bg-[#2DD4A0]/25 disabled:opacity-40 disabled:cursor-not-allowed text-xs font-medium cursor-pointer transition"
                      >
                        <FileCheck2 className="w-3.5 h-3.5" />
                        <span>
                          {diffCount === 0
                            ? 'Applied'
                            : solKeys.length > 1
                              ? `Apply All (${diffCount}/${solKeys.length})`
                              : 'Apply Solution'}
                        </span>
                      </button>
                    );
                  })()}
                  <div className="inline-flex rounded-md border border-white/[0.08] bg-[#0D1017] p-0.5 text-xs font-medium">
                    <button
                      type="button"
                      onClick={() => setEditorMode('SOLUTION_DIFF')}
                      className={`px-2 py-0.5 rounded cursor-pointer transition ${
                        editorMode === 'SOLUTION_DIFF'
                          ? 'bg-[#F5B942] text-[#0D1017] font-semibold'
                          : 'text-slate-300'
                      }`}
                    >
                      Diff
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditorMode('SOLUTION_ONLY')}
                      className={`px-2 py-0.5 rounded cursor-pointer transition ${
                        editorMode === 'SOLUTION_ONLY'
                          ? 'bg-[#F5B942] text-[#0D1017] font-semibold'
                          : 'text-slate-300'
                      }`}
                    >
                      Solution
                    </button>
                  </div>
                </>
              )}

              <span
                className={`px-2 py-0.5 rounded text-[11px] font-medium ${
                  saveState === 'SAVED'
                    ? 'text-[#2DD4A0]'
                    : saveState === 'SAVING'
                      ? 'text-[#F5B942]'
                      : 'text-slate-400'
                }`}
              >
                {saveState === 'SAVED'
                  ? 'Saved'
                  : saveState === 'SAVING'
                    ? 'Saving...'
                    : 'Unsaved'}
              </span>
              <span className="hidden xl:inline text-[11px] font-mono text-slate-500">
                Ctrl+Enter to run
              </span>
            </div>
          </div>

          <div className="flex-1 min-h-[160px] relative">
            {editorMode === 'CODE' && (
              <Editor
                height="100%"
                language={getEditorLanguage(activeFile)}
                theme={MONACO_THEME_NAME}
                beforeMount={definePyQuestTheme}
                path={`inmemory://workspace/${lesson.id}/${activeFile}`}
                value={files[activeFile] ?? ''}
                keepCurrentModel={true}
                onMount={handleEditorMount}
                onChange={handleCodeChange}
                options={{
                  fontSize: 13,
                  lineHeight: 21,
                  fontFamily: '"JetBrains Mono", monospace',
                  minimap: { enabled: false },
                  scrollBeyondLastLine: false,
                  automaticLayout: true,
                  tabSize: 4,
                  insertSpaces: true,
                  padding: { top: 14, bottom: 14 },
                }}
              />
            )}

            {editorMode === 'SOLUTION_DIFF' && solutionFiles && (
              <DiffEditor
                height="100%"
                language={getEditorLanguage(activeFile)}
                theme={MONACO_THEME_NAME}
                beforeMount={definePyQuestTheme}
                original={files[activeFile] ?? ''}
                modified={solutionFiles[activeFile] ?? ''}
                originalModelPath={`inmemory://diff-orig/${lesson.id}/${activeFile}`}
                modifiedModelPath={`inmemory://diff-sol/${lesson.id}/${activeFile}`}
                keepCurrentOriginalModel={true}
                keepCurrentModifiedModel={true}
                options={{
                  readOnly: true,
                  renderSideBySide: true,
                  fontSize: 13,
                  fontFamily: '"JetBrains Mono", monospace',
                  minimap: { enabled: false },
                  scrollBeyondLastLine: false,
                  automaticLayout: true,
                }}
              />
            )}

            {editorMode === 'SOLUTION_ONLY' && solutionFiles && (
              <Editor
                height="100%"
                language={getEditorLanguage(activeFile)}
                theme={MONACO_THEME_NAME}
                beforeMount={definePyQuestTheme}
                path={`inmemory://solution-only/${lesson.id}/${activeFile}`}
                value={solutionFiles[activeFile] ?? ''}
                keepCurrentModel={true}
                options={{
                  readOnly: true,
                  fontSize: 13,
                  lineHeight: 21,
                  fontFamily: '"JetBrains Mono", monospace',
                  minimap: { enabled: false },
                  scrollBeyondLastLine: false,
                  automaticLayout: true,
                  padding: { top: 14, bottom: 14 },
                }}
              />
            )}
          </div>

          {!terminalCollapsed && (
            <div
              onMouseDown={startVerticalResize}
              title="Drag to resize editor / battle log"
              className="h-1.5 shrink-0 bg-[#121620] hover:bg-[#F5B942]/40 border-y border-white/[0.06] cursor-row-resize flex items-center justify-center transition select-none"
            />
          )}

          {/* Battle Log (JetBrains Mono 13px) */}
          <div
            style={terminalCollapsed ? undefined : { height: `${terminalHeightPx}px` }}
            className={`shrink-0 bg-[#0B0E14] flex flex-col ${terminalCollapsed ? 'h-10 border-t border-white/[0.08]' : ''}`}
          >
            <div className="h-10 shrink-0 px-4 bg-[#121620] border-b border-white/[0.08] flex items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 font-mono text-[13px] text-slate-300 min-w-0">
                <PixelTerminalIcon className="w-4 h-4 shrink-0" />
                <span className="truncate">
                  Battle Log — Python 3.13 + pytest (isolated temp workspace)
                </span>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {gradeResult && (
                  <span
                    className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md font-mono text-xs font-medium ${
                      gradeResult.passed
                        ? 'bg-[#2DD4A0]/15 text-[#2DD4A0]'
                        : 'bg-[#F45D78]/15 text-[#F45D78]'
                    }`}
                  >
                    {gradeResult.passed ? (
                      <PixelCheckIcon className="w-3 h-3" />
                    ) : (
                      <PixelCrossIcon className="w-3 h-3" />
                    )}
                    <span className="max-w-[320px] truncate">
                      {gradeResult.stage} — {gradeResult.summary}
                    </span>
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => setTerminalCollapsed((prev) => !prev)}
                  title={terminalCollapsed ? 'Expand Battle Log' : 'Minimize Battle Log'}
                  className="p-1 rounded text-slate-400 hover:text-white hover:bg-[#1C2230] cursor-pointer transition"
                >
                  {terminalCollapsed ? (
                    <ChevronUp className="w-4 h-4" />
                  ) : (
                    <ChevronDown className="w-4 h-4" />
                  )}
                </button>
              </div>
            </div>

            {!terminalCollapsed && (
              <div className="flex-1 overflow-y-auto p-4 font-mono text-[13px] leading-[1.6] space-y-3">
              {!gradeResult && !runningTests && (
                <div className="text-slate-400">
                  Ready. Press <strong className="text-[#F5B942]">Ctrl+Enter</strong> or click{' '}
                  <strong className="text-[#2DD4A0]">Run &amp; Grade</strong> to execute the
                  verification suite.
                </div>
              )}

              {runningTests && (
                <div className="flex items-center gap-2 text-[#F5B942]">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Running isolated pytest verification suite...</span>
                </div>
              )}

              {gradeResult && (
                <>
                  {gradeResult.passed && (
                    <div
                      className={`p-4 rounded-lg border flex flex-wrap items-center justify-between gap-3 font-sans ${
                        isBossLesson
                          ? 'bg-[#21131C] border-[#F5B942]/45'
                          : 'bg-[#102620] border-[#2DD4A0]/45'
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <div className="p-2 rounded-lg bg-[#0D1017] border border-[#F5B942]/40">
                          {isBossLesson ? (
                            <PixelCrownIcon className="w-5 h-5" />
                          ) : (
                            <PixelTrophyIcon className="w-5 h-5" />
                          )}
                        </div>
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold text-[#F8FAFC]">
                              {isBossLesson ? 'Boss Defeated!' : 'Stage Cleared!'}
                            </span>
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[#F5B942]/15 text-xs font-semibold text-[#F5B942]">
                              <PixelCoinIcon className="w-3 h-3" />
                              <span>+{lesson.xp} XP</span>
                            </span>
                          </div>
                          <div className="text-xs text-slate-300 mt-0.5">
                            {isBossLesson
                              ? 'Realm boss defeated — visit the Campfire to review prompts & share your build.'
                              : 'All pytest verification checks passed cleanly.'}
                          </div>
                        </div>
                      </div>

                      <button
                        type="button"
                        onClick={() => {
                          if (isBossLesson) {
                            onOpenModuleCampfire(lesson.moduleId);
                          } else if (lesson.nextLessonId) {
                            onNavigateLesson(lesson.nextLessonId);
                          } else {
                            onBackToModule(lesson.moduleId);
                          }
                        }}
                        className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold cursor-pointer rpg-btn-gold shrink-0"
                      >
                        <span>
                          {isBossLesson
                            ? 'Next Stage: Campfire →'
                            : lesson.nextLessonId
                              ? 'Next Stage →'
                              : 'Realm Overview →'}
                        </span>
                      </button>
                    </div>
                  )}

                  {!gradeResult.passed && (
                    <div className="p-3 rounded-lg bg-[#1A1320] border border-[#A78BFA]/35 flex flex-wrap items-center justify-between gap-2 font-sans">
                      <span className="text-xs text-slate-200">
                        Need a zero-spoiler breakdown of this failure?
                      </span>
                      <button
                        type="button"
                        disabled={askingOracle}
                        onClick={() => {
                          setLeftTab('oracle');
                          setMobilePane('guide');
                          submitOracleQuestion(
                            'Diagnose my latest test failure and inspect my code for the root cause.'
                          );
                        }}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#A78BFA]/15 hover:bg-[#A78BFA]/25 border border-[#A78BFA]/40 text-xs font-semibold text-[#DDD6FE] cursor-pointer transition disabled:opacity-40"
                      >
                        <PixelBotIcon className="w-3.5 h-3.5" />
                        <span>Ask AI Oracle to Diagnose</span>
                      </button>
                    </div>
                  )}

                  {gradeResult.diagnostics && gradeResult.diagnostics.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="text-xs font-sans font-semibold text-[#F45D78]">
                        Syntax Diagnostics ({gradeResult.diagnostics.length}) — Click to jump
                      </div>
                      <div className="space-y-1.5">
                        {gradeResult.diagnostics.map((diag, idx) => (
                          <button
                            key={idx}
                            type="button"
                            onClick={() => jumpToDiagnostic(diag)}
                            className="w-full text-left p-3 rounded-lg bg-[#231219] hover:bg-[#2E1721] border border-[#F45D78]/35 text-[13px] text-[#FECDD3] cursor-pointer transition flex items-start justify-between gap-3"
                          >
                            <div className="space-y-0.5 min-w-0">
                              <div className="font-semibold text-[#FDA4AF]">
                                {diag.file}:{diag.line}
                                {diag.column ? `:${diag.column}` : ''} [{diag.severity}]
                              </div>
                              <div className="text-slate-200 whitespace-pre-wrap break-words">
                                {diag.message}
                              </div>
                            </div>
                            <span className="font-sans text-xs font-medium text-[#F5B942] shrink-0">
                              Jump →
                            </span>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {gradeResult.testCases.length > 0 && (
                    <div className="space-y-2">
                      {gradeResult.testCases.map((tc, idx) => (
                        <div
                          key={idx}
                          className={`p-3 rounded-lg border ${
                            tc.passed
                              ? 'bg-[#0F241F] border-[#2DD4A0]/30 text-[#A7F3D0]'
                              : 'bg-[#231219] border-[#F45D78]/35 text-[#FECDD3]'
                          }`}
                        >
                          <div className="flex items-center gap-2 font-medium">
                            {tc.passed ? (
                              <PixelCheckIcon className="w-3.5 h-3.5 shrink-0" />
                            ) : (
                              <PixelCrossIcon className="w-3.5 h-3.5 shrink-0" />
                            )}
                            <span>{tc.name}</span>
                          </div>
                          {!tc.passed && tc.message && (
                            <pre className="mt-1.5 text-[13px] leading-[1.6] text-[#FDA4AF] whitespace-pre-wrap pl-5">
                              {tc.message}
                            </pre>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  {gradeResult.lintDiagnostics && gradeResult.lintDiagnostics.length > 0 && (
                    <div className="rounded-lg border border-[#F5B942]/35 bg-[#1F1A10] overflow-hidden">
                      <button
                        type="button"
                        onClick={() => setLintCollapsed((prev) => !prev)}
                        className="w-full px-3 py-2 flex items-center justify-between gap-2 text-xs font-sans font-semibold text-[#F5B942] hover:bg-white/[0.03] cursor-pointer transition"
                      >
                        <span>
                          Static Check (ruff) — {gradeResult.lintDiagnostics.length} advisory note
                          {gradeResult.lintDiagnostics.length === 1 ? '' : 's'}
                        </span>
                        {lintCollapsed ? (
                          <ChevronDown className="w-3.5 h-3.5 shrink-0" />
                        ) : (
                          <ChevronUp className="w-3.5 h-3.5 shrink-0" />
                        )}
                      </button>
                      {!lintCollapsed && (
                        <div className="px-3 pb-3 pt-1 border-t border-[#F5B942]/20 space-y-1.5 text-[12px] text-[#FDE68A]">
                          {gradeResult.lintDiagnostics.map((lint, idx) => (
                            <button
                              key={idx}
                              type="button"
                              onClick={() =>
                                jumpToDiagnostic({
                                  file: lint.file,
                                  line: lint.line,
                                  column: lint.col,
                                  severity: 'warning',
                                  message: `[${lint.code}] ${lint.message}`,
                                })
                              }
                              className="w-full text-left flex items-start justify-between gap-3 rounded px-2 py-1 hover:bg-white/[0.05] cursor-pointer transition"
                            >
                              <span className="whitespace-pre-wrap break-words">
                                {lint.file}:{lint.line}:{lint.col} [{lint.code}] {lint.message}
                              </span>
                              <span className="font-sans text-[11px] font-medium text-[#F5B942] shrink-0">
                                Jump →
                              </span>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {gradeResult.stdout && gradeResult.stdout.trim().length > 0 && (
                    <div className="space-y-1">
                      <div className="text-xs font-sans font-semibold text-[#38BDF8]">
                        Standard Output (stdout)
                      </div>
                      <pre className="bg-[#121620] border border-white/[0.08] rounded-lg p-3.5 text-slate-200 whitespace-pre-wrap">
                        {gradeResult.stdout}
                      </pre>
                    </div>
                  )}

                  {gradeResult.stderr && (
                    <div className="space-y-1">
                      <div className="text-xs font-sans font-semibold text-[#F45D78]">
                        Execution / Stderr Summary
                      </div>
                      <pre className="bg-[#231219] border border-[#F45D78]/30 rounded-lg p-3.5 text-[#FECDD3] whitespace-pre-wrap">
                        {gradeResult.stderr}
                      </pre>
                    </div>
                  )}
                </>
              )}
              </div>
            )}
          </div>
        </div>
      </div>
        </>
      )}

      {/* Collapsible Floating 5-Tier Hero Companion */}
      <HeroCompanionFloating
        lessonId={lesson.id}
        tier={liveHero?.tier ?? hero?.tier ?? 1}
        tierTitle={liveHero?.title ?? hero?.title ?? 'Apprentice'}
        mood={companionMood}
        speechText={companionSpeech}
        codeEvent={companionCodeEvent}
        activeStudyBuff={leftTab === 'tests' || leftTab === 'notes'}
        onJumpTests={() => {
          setLeftTab('tests');
          setMobilePane('guide');
        }}
        onJumpHints={() => {
          setLeftTab('hints');
          setMobilePane('guide');
        }}
        onJumpOracle={() => {
          setLeftTab('oracle');
          setMobilePane('guide');
        }}
      />
    </div>
  );
};
