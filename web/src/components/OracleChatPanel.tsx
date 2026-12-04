import React from 'react';
import { Loader2, Send, Trash2 } from 'lucide-react';
import { MarkdownRenderer } from './MarkdownRenderer';
import { PixelBotIcon } from './PixelIcons';
import type { OracleCitation } from '../types/api';

export interface OracleChatMessage {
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

export interface OracleQuickPrompt {
  label: string;
  prompt: string;
}

const DEFAULT_CODING_PROMPTS: OracleQuickPrompt[] = [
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
];

interface OracleChatPanelProps {
  lessonId: string;
  chatHistory: OracleChatMessage[];
  question: string;
  askingOracle: boolean;
  onQuestionChange: (value: string) => void;
  onSubmitOracle: (rawQuestion: string) => Promise<void> | void;
  onClearChat: () => void;
  onNavigateLesson: (lessonId: string) => void;
  quickPrompts?: OracleQuickPrompt[];
  introText?: React.ReactNode;
  placeholder?: string;
  compact?: boolean;
}

export const OracleChatPanel: React.FC<OracleChatPanelProps> = ({
  lessonId,
  chatHistory,
  question,
  askingOracle,
  onQuestionChange,
  onSubmitOracle,
  onClearChat,
  onNavigateLesson,
  quickPrompts = DEFAULT_CODING_PROMPTS,
  introText,
  placeholder = 'Ask the Oracle about your Python code or error...',
  compact = false,
}) => {
  const handleFormSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await onSubmitOracle(question);
  };

  return (
    <div
      data-lesson-id={lessonId}
      className={`${compact ? 'flex-1 min-h-0' : 'h-full'} flex flex-col justify-between gap-3`}
    >
      <div className="flex-1 min-h-0 space-y-3 overflow-y-auto pr-1">
        <div className="rpg-panel p-3.5 sm:p-4 text-xs text-slate-300 space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <div className="text-xs font-semibold text-[#A78BFA] flex items-center gap-2">
              <PixelBotIcon className="w-4 h-4" />
              <span>RAG Oracle</span>
            </div>
            {chatHistory.length > 0 && (
              <button
                type="button"
                onClick={onClearChat}
                title="Clear chat history for this stage"
                className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] text-slate-400 hover:text-[#F45D78] hover:bg-white/[0.05] cursor-pointer transition"
              >
                <Trash2 className="w-3 h-3" />
                <span>Clear</span>
              </button>
            )}
          </div>
          <p className="text-slate-400 leading-relaxed">
            {introText ?? (
              <>
                Ask about your code or pytest diagnostics. Active files,{' '}
                <code className="bg-slate-400/[0.14] text-[#BAE6FD] px-1 rounded">
                  concept.md
                </code>
                , and the latest test summary are sent automatically.
              </>
            )}
          </p>
        </div>

        {chatHistory.map((msg, i) => (
          <div
            key={i}
            className={`p-3.5 sm:p-4 text-xs space-y-2 rounded-lg border ${
              msg.role === 'user'
                ? 'bg-[#1C2230] border-[#F5B942]/35 text-[#FDE68A] ml-6'
                : msg.guardrailTriggered
                  ? 'bg-[#231219] border-[#F45D78]/45 text-[#FECDD3] mr-2'
                  : 'bg-[#151923] border-white/[0.08] text-[#F8FAFC] mr-2'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold text-slate-400">
              <span>{msg.role === 'user' ? 'You' : `Oracle · ${msg.provider ?? 'rag'}`}</span>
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

      <div className="shrink-0 pt-2.5 border-t border-white/[0.08] space-y-2.5">
        <div className="flex flex-wrap gap-1.5">
          {quickPrompts.map((chip) => (
            <button
              key={chip.label}
              type="button"
              disabled={askingOracle}
              onClick={() => onSubmitOracle(chip.prompt)}
              className="px-2.5 py-1 rounded-md bg-[#121620] hover:bg-[#1C2230] border border-white/[0.08] hover:border-[#A78BFA]/50 text-[11px] font-medium text-slate-300 hover:text-white disabled:opacity-40 cursor-pointer transition"
            >
              {chip.label}
            </button>
          ))}
        </div>

        <form onSubmit={handleFormSubmit} className="flex gap-2">
          <input
            type="text"
            value={question}
            onChange={(e) => onQuestionChange(e.target.value)}
            placeholder={placeholder}
            className="flex-1 min-w-0 bg-[#0B0E14] border border-white/[0.08] rounded-md px-3 py-2 text-xs text-[#F8FAFC] placeholder-slate-500 focus:outline-none focus:border-[#F5B942]/60"
          />
          <button
            type="submit"
            disabled={askingOracle || !question.trim()}
            className="px-3.5 py-2 disabled:opacity-40 text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer rpg-btn-gold shrink-0"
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
  );
};
