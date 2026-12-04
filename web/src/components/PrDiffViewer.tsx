import React, { useEffect, useMemo, useState } from 'react';
import {
  FileDiff,
  Flag,
  Maximize2,
  MessageSquarePlus,
  Minimize2,
  Trash2,
  WrapText,
  X,
} from 'lucide-react';

export type DiffRiskTag = 'Security' | 'Correctness' | 'Architecture' | 'Perf';

export interface DiffLineFlag {
  lineIndex: number;
  note: string;
  tag?: DiffRiskTag;
}

interface ParsedDiffLine {
  index: number;
  raw: string;
  kind: 'file-header' | 'hunk' | 'add' | 'remove' | 'context';
  oldLine: number | null;
  newLine: number | null;
}

interface PrDiffViewerProps {
  lessonId: string;
  codeDiff: string;
  diffFilename?: string | null;
  expandedWidth: boolean;
  onToggleExpandWidth: () => void;
  onFlagsCountChange?: (count: number) => void;
}

const DIFF_FLAGS_PREFIX = 'pyquest.prDiffFlags.';
const RISK_TAGS: DiffRiskTag[] = ['Security', 'Correctness', 'Architecture', 'Perf'];

function loadDiffFlags(lessonId: string): Record<number, DiffLineFlag> {
  try {
    const raw = localStorage.getItem(`${DIFF_FLAGS_PREFIX}${lessonId}`);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {};
    const result: Record<number, DiffLineFlag> = {};
    for (const [key, val] of Object.entries(parsed)) {
      const idx = Number(key);
      if (!Number.isInteger(idx) || idx < 0 || !val || typeof val !== 'object') continue;
      const item = val as { note?: unknown; tag?: unknown };
      const tag =
        typeof item.tag === 'string' && RISK_TAGS.includes(item.tag as DiffRiskTag)
          ? (item.tag as DiffRiskTag)
          : undefined;
      result[idx] = {
        lineIndex: idx,
        note: typeof item.note === 'string' ? item.note : '',
        ...(tag ? { tag } : {}),
      };
    }
    return result;
  } catch {
    return {};
  }
}

function saveDiffFlags(lessonId: string, flags: Record<number, DiffLineFlag>): void {
  try {
    const key = `${DIFF_FLAGS_PREFIX}${lessonId}`;
    if (Object.keys(flags).length === 0) {
      localStorage.removeItem(key);
    } else {
      localStorage.setItem(key, JSON.stringify(flags));
    }
  } catch {
    // ignore storage quota errors
  }
}

function parseDiffLines(codeDiff: string): ParsedDiffLine[] {
  const rawLines = codeDiff.replace(/\r\n/g, '\n').split('\n');
  if (rawLines.length > 1 && rawLines[rawLines.length - 1] === '') {
    rawLines.pop();
  }

  let oldCursor = 1;
  let newCursor = 1;

  return rawLines.map((raw, index) => {
    if (raw.startsWith('--- ') || raw.startsWith('+++ ')) {
      return { index, raw, kind: 'file-header', oldLine: null, newLine: null };
    }
    if (raw.startsWith('@@')) {
      const match = raw.match(/^@@\s*-(\d+)(?:,\d+)?\s+\+(\d+)(?:,\d+)?\s*@@/);
      if (match) {
        oldCursor = Number(match[1]);
        newCursor = Number(match[2]);
      }
      return { index, raw, kind: 'hunk', oldLine: null, newLine: null };
    }
    if (raw.startsWith('+')) {
      const currentNew = newCursor;
      newCursor += 1;
      return { index, raw, kind: 'add', oldLine: null, newLine: currentNew };
    }
    if (raw.startsWith('-')) {
      const currentOld = oldCursor;
      oldCursor += 1;
      return { index, raw, kind: 'remove', oldLine: currentOld, newLine: null };
    }
    const currentOld = oldCursor;
    const currentNew = newCursor;
    oldCursor += 1;
    newCursor += 1;
    return { index, raw, kind: 'context', oldLine: currentOld, newLine: currentNew };
  });
}

function getDiffRowClasses(kind: ParsedDiffLine['kind'], isFlagged: boolean): string {
  if (isFlagged) {
    if (kind === 'add') return 'bg-[#F5B942]/15 text-[#FDE68A] border-l-2 border-[#F5B942]';
    if (kind === 'remove') return 'bg-[#F45D78]/18 text-[#FECDD3] border-l-2 border-[#F45D78]';
    return 'bg-[#F5B942]/12 text-[#F8FAFC] border-l-2 border-[#F5B942]';
  }
  switch (kind) {
    case 'file-header':
      return 'bg-[#141A26] text-[#BAE6FD] font-semibold border-y border-white/[0.06]';
    case 'hunk':
      return 'bg-[#38BDF8]/10 text-[#38BDF8]';
    case 'add':
      return 'bg-[#2DD4A0]/10 text-[#A7F3D0] hover:bg-[#2DD4A0]/16';
    case 'remove':
      return 'bg-[#F45D78]/10 text-[#FECDD3] hover:bg-[#F45D78]/16';
    default:
      return 'text-slate-300 hover:bg-white/[0.03]';
  }
}

export const PrDiffViewer: React.FC<PrDiffViewerProps> = ({
  lessonId,
  codeDiff,
  diffFilename,
  expandedWidth,
  onToggleExpandWidth,
  onFlagsCountChange,
}) => {
  const [wrapLines, setWrapLines] = useState<boolean>(false);
  const [flagsByLine, setFlagsByLine] = useState<Record<number, DiffLineFlag>>(() =>
    loadDiffFlags(lessonId)
  );
  const [editingNoteLine, setEditingNoteLine] = useState<number | null>(null);

  useEffect(() => {
    const loaded = loadDiffFlags(lessonId);
    setFlagsByLine(loaded);
    setEditingNoteLine(null);
  }, [lessonId]);

  const parsedLines = useMemo(() => parseDiffLines(codeDiff), [codeDiff]);

  const stats = useMemo(() => {
    let added = 0;
    let removed = 0;
    for (const line of parsedLines) {
      if (line.kind === 'add') added += 1;
      else if (line.kind === 'remove') removed += 1;
    }
    return { added, removed };
  }, [parsedLines]);

  const flaggedCount = Object.keys(flagsByLine).length;

  useEffect(() => {
    onFlagsCountChange?.(flaggedCount);
  }, [flaggedCount, onFlagsCountChange]);

  const updateFlags = (
    updater: (prev: Record<number, DiffLineFlag>) => Record<number, DiffLineFlag>
  ) => {
    setFlagsByLine((prev) => {
      const next = updater(prev);
      saveDiffFlags(lessonId, next);
      return next;
    });
  };

  const toggleFlag = (lineIndex: number) => {
    const alreadyFlagged = Boolean(flagsByLine[lineIndex]);
    updateFlags((prev) => {
      if (prev[lineIndex]) {
        const copy = { ...prev };
        delete copy[lineIndex];
        return copy;
      }
      return {
        ...prev,
        [lineIndex]: { lineIndex, note: '' },
      };
    });
    if (alreadyFlagged && editingNoteLine === lineIndex) {
      setEditingNoteLine(null);
    } else if (!alreadyFlagged) {
      setEditingNoteLine(lineIndex);
    }
  };

  const updateFlagNote = (lineIndex: number, note: string) => {
    updateFlags((prev) => ({
      ...prev,
      [lineIndex]: { ...(prev[lineIndex] ?? { lineIndex, note: '' }), note },
    }));
  };

  const toggleFlagTag = (lineIndex: number, tag: DiffRiskTag) => {
    updateFlags((prev) => {
      const current = prev[lineIndex] ?? { lineIndex, note: '' };
      return {
        ...prev,
        [lineIndex]: {
          ...current,
          tag: current.tag === tag ? undefined : tag,
        },
      };
    });
  };

  const clearAllFlags = () => {
    setFlagsByLine({});
    saveDiffFlags(lessonId, {});
    setEditingNoteLine(null);
  };

  return (
    <div className="flex-1 min-h-0 flex flex-col rounded-lg border border-white/[0.1] bg-[#0B0E14] overflow-hidden">
      {/* Diff Header Toolbar */}
      <div className="shrink-0 px-3.5 py-2 bg-[#121620] border-b border-white/[0.08] flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2.5 min-w-0">
          <span className="inline-flex items-center gap-2 font-mono text-slate-200 truncate">
            <FileDiff className="w-4 h-4 text-[#F45D78] shrink-0" />
            <span className="truncate">{diffFilename || 'pull_request.diff'}</span>
          </span>
          <span className="inline-flex items-center gap-1.5 font-mono text-[11px] shrink-0">
            <span className="text-[#2DD4A0]">+{stats.added}</span>
            <span className="text-[#F45D78]">-{stats.removed}</span>
          </span>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {flaggedCount > 0 && (
            <div className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[#F5B942]/15 border border-[#F5B942]/35 text-[11px] font-medium text-[#FDE68A]">
              <Flag className="w-3 h-3 text-[#F5B942]" />
              <span>{flaggedCount} flagged</span>
              <button
                type="button"
                onClick={clearAllFlags}
                title="Clear all flagged lines"
                className="ml-0.5 text-slate-300 hover:text-[#F45D78] cursor-pointer transition"
              >
                <Trash2 className="w-3 h-3" />
              </button>
            </div>
          )}

          <button
            type="button"
            onClick={() => setWrapLines((prev) => !prev)}
            title={wrapLines ? 'Switch to horizontal scroll' : 'Wrap long lines'}
            className={`inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium border cursor-pointer transition ${
              wrapLines
                ? 'bg-[#38BDF8]/15 border-[#38BDF8]/40 text-[#BAE6FD]'
                : 'bg-[#0D1017] border-white/[0.08] text-slate-300 hover:text-white hover:border-white/[0.18]'
            }`}
          >
            <WrapText className="w-3.5 h-3.5" />
            <span>{wrapLines ? 'Wrapped' : 'Wrap'}</span>
          </button>

          <button
            type="button"
            onClick={onToggleExpandWidth}
            title={expandedWidth ? 'Restore default split width' : 'Widen PR diff pane'}
            className={`hidden lg:inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium border cursor-pointer transition ${
              expandedWidth
                ? 'bg-[#F5B942]/15 border-[#F5B942]/45 text-[#FDE68A]'
                : 'bg-[#0D1017] border-white/[0.08] text-slate-300 hover:text-white hover:border-white/[0.18]'
            }`}
          >
            {expandedWidth ? (
              <>
                <Minimize2 className="w-3.5 h-3.5" />
                <span>Compact</span>
              </>
            ) : (
              <>
                <Maximize2 className="w-3.5 h-3.5" />
                <span>Expand</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Reviewer Tip Strip */}
      <div className="shrink-0 px-3.5 py-1.5 bg-[#0E121B] border-b border-white/[0.06] flex items-center justify-between gap-2 text-[11px] text-slate-400">
        <span>
          Click a line number or flag icon to mark suspicious lines and jot down review notes.
        </span>
      </div>

      {/* Diff Lines Container */}
      <div className="flex-1 min-h-0 overflow-auto font-mono text-xs leading-[1.65]">
        <div className={wrapLines ? 'w-full' : 'min-w-max'}>
          {parsedLines.map((line) => {
            const flag = flagsByLine[line.index];
            const isFlagged = Boolean(flag);
            const isInteractive = line.kind !== 'file-header' && line.kind !== 'hunk';
            const isEditingNote = editingNoteLine === line.index;

            return (
              <React.Fragment key={line.index}>
                <div
                  className={`group flex items-stretch ${getDiffRowClasses(line.kind, isFlagged)}`}
                >
                  {/* Gutter: Flag button + Old Line + New Line */}
                  <div className="shrink-0 flex items-center select-none border-r border-white/[0.06] bg-[#0D1017]/60">
                    {isInteractive ? (
                      <button
                        type="button"
                        onClick={() => toggleFlag(line.index)}
                        title={isFlagged ? 'Unflag suspicious line' : 'Flag suspicious line'}
                        className={`w-7 h-full flex items-center justify-center cursor-pointer transition ${
                          isFlagged
                            ? 'text-[#F5B942] opacity-100'
                            : 'text-slate-500 opacity-0 group-hover:opacity-100 hover:text-[#F5B942]'
                        }`}
                      >
                        <Flag className="w-3 h-3" />
                      </button>
                    ) : (
                      <span className="w-7" aria-hidden="true" />
                    )}

                    <button
                      type="button"
                      disabled={!isInteractive}
                      onClick={() => isInteractive && toggleFlag(line.index)}
                      className={`w-10 px-1.5 text-right tabular-nums text-[11px] ${
                        isInteractive
                          ? 'text-slate-500 hover:text-[#F5B942] cursor-pointer'
                          : 'text-slate-600 cursor-default'
                      }`}
                    >
                      {line.oldLine ?? ''}
                    </button>
                    <button
                      type="button"
                      disabled={!isInteractive}
                      onClick={() => isInteractive && toggleFlag(line.index)}
                      className={`w-10 px-1.5 text-right tabular-nums text-[11px] ${
                        isInteractive
                          ? 'text-slate-500 hover:text-[#F5B942] cursor-pointer'
                          : 'text-slate-600 cursor-default'
                      }`}
                    >
                      {line.newLine ?? ''}
                    </button>
                  </div>

                  {/* Code Content */}
                  <div
                    className={`flex-1 min-w-0 px-3 py-0.5 flex items-start justify-between gap-2 ${
                      wrapLines ? 'whitespace-pre-wrap break-words' : 'whitespace-pre'
                    }`}
                  >
                    <span className="flex-1 min-w-0">{line.raw || ' '}</span>

                    {isFlagged && (
                      <div className="shrink-0 inline-flex items-center gap-1.5 ml-2 font-sans">
                        {flag.tag && (
                          <span className="px-1.5 py-0.2 rounded bg-[#F5B942]/20 border border-[#F5B942]/40 text-[10px] font-semibold text-[#FDE68A]">
                            {flag.tag}
                          </span>
                        )}
                        <button
                          type="button"
                          onClick={() =>
                            setEditingNoteLine((prev) =>
                              prev === line.index ? null : line.index
                            )
                          }
                          title={flag.note ? 'Edit review annotation' : 'Add review annotation'}
                          className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[#1C2230] hover:bg-[#252D40] border border-white/[0.1] text-[10px] text-slate-200 cursor-pointer transition"
                        >
                          <MessageSquarePlus className="w-3 h-3 text-[#F5B942]" />
                          <span>{flag.note ? 'Note' : 'Annotate'}</span>
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                {/* Inline Flagged Annotation Box */}
                {isFlagged && (isEditingNote || flag.note.trim().length > 0 || flag.tag) && (
                  <div className="bg-[#151310] border-l-2 border-[#F5B942] border-y border-white/[0.06] px-4 py-2 font-sans space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1">
                        <span className="text-[11px] font-semibold text-[#F5B942] mr-1">
                          Line {line.newLine ?? line.oldLine ?? line.index + 1} Flag:
                        </span>
                        {RISK_TAGS.map((tag) => {
                          const active = flag.tag === tag;
                          return (
                            <button
                              key={tag}
                              type="button"
                              onClick={() => toggleFlagTag(line.index, tag)}
                              className={`px-2 py-0.5 rounded text-[10px] font-semibold border cursor-pointer transition ${
                                active
                                  ? 'bg-[#F5B942] text-[#0D1017] border-[#F5B942]'
                                  : 'bg-[#0D1017] text-slate-300 border-white/[0.1] hover:border-[#F5B942]/40'
                              }`}
                            >
                              {tag}
                            </button>
                          );
                        })}
                      </div>
                      <button
                        type="button"
                        onClick={() => toggleFlag(line.index)}
                        title="Remove line flag"
                        className="inline-flex items-center gap-1 text-[11px] text-slate-400 hover:text-[#F45D78] cursor-pointer transition"
                      >
                        <X className="w-3.5 h-3.5" />
                        <span>Remove</span>
                      </button>
                    </div>

                    {isEditingNote ? (
                      <div className="flex items-center gap-2">
                        <input
                          type="text"
                          value={flag.note}
                          onChange={(e) => updateFlagNote(line.index, e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') {
                              e.preventDefault();
                              setEditingNoteLine(null);
                            }
                          }}
                          placeholder="Why is this line suspicious? (local review note)"
                          className="flex-1 min-w-0 bg-[#0B0E14] border border-white/[0.12] focus:border-[#F5B942]/60 rounded px-2.5 py-1 text-xs text-[#F8FAFC] placeholder-slate-500 focus:outline-none"
                        />
                        <button
                          type="button"
                          onClick={() => setEditingNoteLine(null)}
                          className="px-2.5 py-1 rounded bg-[#1C2230] hover:bg-[#252D40] text-[11px] font-medium text-slate-200 cursor-pointer transition"
                        >
                          Done
                        </button>
                      </div>
                    ) : (
                      flag.note.trim().length > 0 && (
                        <button
                          type="button"
                          onClick={() => setEditingNoteLine(line.index)}
                          className="text-left text-xs text-slate-200 hover:text-[#FDE68A] cursor-pointer transition"
                        >
                          {flag.note}
                        </button>
                      )
                    )}
                  </div>
                )}
              </React.Fragment>
            );
          })}
        </div>
      </div>
    </div>
  );
};
