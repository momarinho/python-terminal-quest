export type LessonStatus = 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED';
export type LessonMode =
  | 'PYTHON_CORE'
  | 'PYTEST_TDD'
  | 'BUG_FIX'
  | 'BUG_HUNT'
  | 'LEGACY_REFACTOR'
  | 'WRITE_THE_TEST'
  | 'PERF_BUDGET'
  | 'FASTAPI'
  | 'AI_SYSTEMS'
  | 'BRIEFING'
  | 'TRADE_OFF_QUIZ'
  | 'PR_REVIEW';
export type LessonKind = 'STANDARD' | 'BOSS';
export type LessonRuntime = 'STANDARD' | 'WEB_INTEGRATION';

export const ASSESSMENT_MODES = new Set<LessonMode>([
  'BRIEFING',
  'TRADE_OFF_QUIZ',
  'PR_REVIEW',
]);

export const PRODUCTION_MODE_BADGES: Partial<
  Record<LessonMode, { label: string; className: string }>
> = {
  BUG_HUNT: {
    label: 'Bug Hunt',
    className: 'bg-[#F45D78]/15 text-[#FDA4AF] border border-[#F45D78]/30',
  },
  LEGACY_REFACTOR: {
    label: 'Legacy Refactor',
    className: 'bg-[#F5B942]/15 text-[#F5B942] border border-[#F5B942]/30',
  },
  WRITE_THE_TEST: {
    label: 'Write the Test',
    className: 'bg-[#A78BFA]/15 text-[#DDD6FE] border border-[#A78BFA]/30',
  },
  PERF_BUDGET: {
    label: 'Perf Budget',
    className: 'bg-[#38BDF8]/15 text-[#BAE6FD] border border-[#38BDF8]/30',
  },
  BRIEFING: {
    label: 'Briefing',
    className: 'bg-[#2DD4A0]/15 text-[#A7F3D0] border border-[#2DD4A0]/30',
  },
  TRADE_OFF_QUIZ: {
    label: 'Trade-Off Quiz',
    className: 'bg-[#F5B942]/15 text-[#FDE68A] border border-[#F5B942]/30',
  },
  PR_REVIEW: {
    label: 'PR Review',
    className: 'bg-[#F45D78]/15 text-[#FECDD3] border border-[#F45D78]/30',
  },
};

export type ShareMode = 'linkedin' | 'field_notes';

export interface LinkedinAngle {
  hook: string;
  pythonInsight: string;
  codeComparison: string;
  shareMode?: ShareMode;
}

export interface ModuleInsight {
  moduleId: string;
  shareMode?: ShareMode;
  linkedinAngle: LinkedinAngle;
  bossLinkedinAngle?: LinkedinAngle | null;
  reflectionPrompts: string[];
}

export interface StreakStats {
  currentStreakDays: number;
  longestStreakDays: number;
  activeToday: boolean;
  activeDaysTotal: number;
}

export interface HeroStatus {
  tier: number;
  title: string;
  subtitle: string;
  completedModules: number;
  completedLessons: number;
  earnedXp: number;
  nextTier: number | null;
  nextTierTitle: string | null;
  modulesForNextTier: number;
}

export interface LessonSummary {
  id: string;
  moduleId: string;
  moduleTitle: string;
  title: string;
  objective: string;
  mode: LessonMode;
  kind: LessonKind;
  runtime: LessonRuntime;
  xp: number;
  tags: string[];
  entryFile: string;
  status: LessonStatus;
  attempts: number;
  hintsRevealed: number;
  totalHints: number;
  flagged: boolean;
  hasNotes: boolean;
  solutionRevealed?: boolean;
  needsReview?: boolean;
}

export interface ModuleGroup {
  id: string;
  order?: number;
  phase?: number;
  subtitle?: string;
  track?: string | null;
  optional?: boolean;
  badge?: string | null;
  cardTags?: string[];
  title: string;
  totalLessons: number;
  completedLessons: number;
  totalXp: number;
  earnedXp: number;
  lessons: LessonSummary[];
  insight?: ModuleInsight | null;
}

export interface CurriculumResponse {
  totalLessons: number;
  completedLessons: number;
  inProgressLessons: number;
  notStartedLessons: number;
  totalXp: number;
  earnedXp: number;
  streak: StreakStats;
  hero: HeroStatus;
  modules: ModuleGroup[];
}

export interface LessonProgress {
  lessonId: string;
  status: LessonStatus;
  attempts: number;
  hintsRevealed: number;
  lastDiagnostics: string;
  notes: string;
  flagged: boolean;
  solutionRevealed?: boolean;
  completedAt?: string;
  needsReview?: boolean;
  updatedAt: string;
}

export interface PublicAssessmentOption {
  id: string;
  label: string;
}

export interface PublicAssessmentQuestion {
  id: string;
  prompt: string;
  multiSelect: boolean;
  options: PublicAssessmentOption[];
}

export interface PublicLessonAssessment {
  scenario?: string | null;
  codeDiff?: string | null;
  diffFilename?: string | null;
  questions: PublicAssessmentQuestion[];
}

export interface LessonDetail {
  id: string;
  moduleId: string;
  moduleTitle: string;
  title: string;
  objective: string;
  mode: LessonMode;
  kind: LessonKind;
  runtime: LessonRuntime;
  xp: number;
  tags: string[];
  entryFile: string;
  conceptMarkdown: string;
  files: Record<string, string>;
  testFiles: Record<string, string>;
  assessment?: PublicLessonAssessment | null;
  unlockedHints: string[];
  totalHints: number;
  progress: LessonProgress;
  prevLessonId: string | null;
  nextLessonId: string | null;
}

export interface TestCaseResult {
  name: string;
  passed: boolean;
  message: string;
}

export interface Diagnostic {
  file: string;
  line: number;
  column?: number | null;
  severity: string;
  message: string;
}

export interface LintDiagnostic {
  file: string;
  line: number;
  col: number;
  code: string;
  message: string;
}

export interface GradeResult {
  passed: boolean;
  stage: 'SYNTAX' | 'EXECUTION' | 'TEST' | 'PASSED';
  exitCode: number;
  stdout: string;
  stderr: string;
  testCases: TestCaseResult[];
  diagnostics: Diagnostic[];
  lintDiagnostics?: LintDiagnostic[];
  summary: string;
}

export interface RunResponse {
  result: GradeResult;
  progress: LessonProgress;
  hero: HeroStatus;
}

export interface AssessmentSubmission {
  answers: Record<string, string[]>;
}

export interface AssessmentOptionFeedback {
  id: string;
  label: string;
  isCorrect: boolean;
  selected: boolean;
  explanation: string;
}

export interface AssessmentQuestionFeedback {
  questionId: string;
  correct: boolean;
  selectedOptionIds: string[];
  correctOptionIds: string[];
  options: AssessmentOptionFeedback[];
}

export interface AssessmentResult {
  passed: boolean;
  score: number;
  total: number;
  xpAwarded: number;
  questions: AssessmentQuestionFeedback[];
  progress: LessonProgress;
  hero: HeroStatus;
}

export interface HintResponse {
  lessonId: string;
  unlockedHints: string[];
  totalHints: number;
  progress: LessonProgress;
}

export interface OracleCitation {
  lessonId: string;
  title: string;
  snippet: string;
  score: number;
}

export interface OracleResponse {
  answer: string;
  provider: string;
  mode: 'stub' | 'offline-rag' | 'live-llm';
  citations: OracleCitation[];
  citedSources: string[];
  reasoningSteps?: string[];
  guardrailTriggered: boolean;
  latencyMs: number;
}

export type ProjectStatus = 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED';

export interface ChecklistItemSpec {
  id: string;
  text: string;
}

export interface SprintSpec {
  id: string;
  title: string;
  items: ChecklistItemSpec[];
}

export interface ProjectProgress {
  projectId: string;
  status: ProjectStatus;
  completedChecklistIds: string[];
  repoUrl: string;
  updatedAt: string;
}

export interface PortfolioProject {
  id: string;
  order: number;
  title: string;
  milestoneLabel: string;
  requiredModulesCompleted: number;
  prerequisiteModuleIds: string[];
  completedPrerequisiteModules: number;
  milestoneUnlocked: boolean;
  techStack: string[];
  businessContext: string;
  packageLayout: string;
  sprints: SprintSpec[];
  reviewCriteria: string[];
  showcaseTips: string[];
  aiReviewPrompts: string[];
  progress: ProjectProgress;
}

export interface ProjectsResponse {
  totalProjects: number;
  completedProjects: number;
  unlockedProjects: number;
  projects: PortfolioProject[];
}

export interface ProgressBackupPayload {
  version: string;
  exportedAt: string;
  lessons: LessonProgress[];
  drafts: Record<string, Record<string, string>>;
  activityDays: string[];
  projects: ProjectProgress[];
}
