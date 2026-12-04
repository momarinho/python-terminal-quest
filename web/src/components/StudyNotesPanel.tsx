import React from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';

export type NotesSaveState = 'SAVED' | 'UNSAVED' | 'SAVING';

interface StudyNotesPanelProps {
  notesText: string;
  notesSaveState: NotesSaveState;
  onNotesChange: (value: string) => void;
  onSaveNotesNow: () => void;
  compact?: boolean;
  collapsible?: boolean;
  collapsed?: boolean;
  onToggleCollapse?: () => void;
}

export const StudyNotesPanel: React.FC<StudyNotesPanelProps> = ({
  notesText,
  notesSaveState,
  onNotesChange,
  onSaveNotesNow,
  compact = false,
  collapsible = false,
  collapsed = false,
  onToggleCollapse,
}) => {
  return (
    <div className={compact ? 'flex flex-col gap-2.5' : 'h-full flex flex-col gap-3'}>
      <div className="rpg-panel p-3.5 sm:p-4 flex flex-wrap items-center justify-between gap-2.5">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-[#38BDF8]">Personal Study Notes</h3>
          {!collapsed && (
            <p className="text-xs text-slate-400 mt-0.5">
              Capture mental models, Python edge cases, or LinkedIn bullets (saved in SQLite).
            </p>
          )}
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
            onClick={onSaveNotesNow}
            disabled={notesSaveState === 'SAVING'}
            className="px-2.5 py-1 rounded-md text-slate-300 hover:text-white hover:bg-[#1C2230] text-xs font-medium cursor-pointer transition disabled:opacity-50"
          >
            Save
          </button>
          {collapsible && onToggleCollapse && (
            <button
              type="button"
              onClick={onToggleCollapse}
              title={collapsed ? 'Expand Field Notes' : 'Collapse Field Notes'}
              className="p-1 rounded-md text-slate-400 hover:text-white hover:bg-[#1C2230] cursor-pointer transition"
            >
              {collapsed ? (
                <ChevronDown className="w-4 h-4" />
              ) : (
                <ChevronUp className="w-4 h-4" />
              )}
            </button>
          )}
        </div>
      </div>

      {!collapsed && (
        <textarea
          value={notesText}
          onChange={(e) => onNotesChange(e.target.value)}
          placeholder="Jot down takeaways, edge cases, or LinkedIn snippet drafts for this stage..."
          className={`${
            compact ? 'min-h-[132px]' : 'flex-1 min-h-[260px]'
          } w-full bg-[#0B0E14] border border-white/[0.08] focus:border-[#F5B942]/60 rounded-lg p-3.5 sm:p-4 text-sm text-[#F8FAFC] placeholder-slate-500 leading-relaxed resize-y focus:outline-none`}
        />
      )}
    </div>
  );
};
