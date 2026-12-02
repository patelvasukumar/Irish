/**
 * Apply agent (C9) - pure helpers for the step 5 panel and its dialogs
 * (no imports from other app files except types).
 */
import type { AgentFieldKind, AgentQuestion, AgentRow, AgentSession, AgentSource, AgentState } from '../../services/independent/types';

/** How often the app asks the backend what the agent is doing. */
export const AGENT_POLL_MS = 1200;

export const DONE_STATES: AgentState[] = ['submitted', 'stopped', 'failed'];
export const WAITING_STATES: AgentState[] = [
  'waiting_for_answers',
  'waiting_for_review',
  'waiting_for_submit',
  'needs_user_action',
];

export const isAgentDone = (s: AgentState) => DONE_STATES.includes(s);
export const isAgentWaiting = (s: AgentState) => WAITING_STATES.includes(s);
/** The agent is busy by itself (show a spinner). */
export const isAgentWorking = (s: AgentState) => !isAgentDone(s) && !isAgentWaiting(s);

/** Show the panel for this session (otherwise the normal step 5 buttons). */
export const showAgentPanel = (s: AgentSession | null): boolean => !!s && (!isAgentDone(s.state) || s.browser_open);

export function agentTone(s: AgentState): 'info' | 'warning' | 'danger' | 'success' {
  if (s === 'submitted') return 'success';
  if (s === 'failed') return 'danger';
  if (isAgentWaiting(s) || s === 'stopped') return 'warning';
  return 'info';
}

export const SITE_NAMES: Record<string, string> = {
  workday: 'Workday',
  greenhouse: 'Greenhouse',
  lever: 'Lever',
  ashby: 'Ashby',
  smartrecruiters: 'SmartRecruiters',
  generic: 'Company site',
};

export function sourceTone(source: AgentSource): 'neutral' | 'success' | 'warning' | 'info' | 'danger' {
  if (source === 'ai') return 'warning'; // a guess: check it
  if (source === 'you') return 'info';
  if (source === 'manual') return 'danger';
  if (source === 'empty') return 'neutral';
  return 'success';
}

export const isChoiceKind = (k: AgentFieldKind) => k === 'select' || k === 'radio' || k === 'listbox';

/** Choices shown as buttons for a question (Yes / No for a checkbox). */
export function choicesFor(kind: AgentFieldKind, options: string[] | null): string[] | null {
  if (kind === 'checkbox') return ['Yes', 'No'];
  if (isChoiceKind(kind) && options && options.length) return options;
  return null;
}

/** Long lists (countries) are filtered by what the user types. */
export function visibleChoices(choices: string[], typed: string, max = 14): string[] {
  const q = typed.trim().toLowerCase();
  const hits = q ? choices.filter((c) => c.toLowerCase().includes(q)) : choices;
  return hits.slice(0, max);
}

export interface AnswerDraft {
  value: string;
  save: boolean;
}

export function initialAnswers(questions: AgentQuestion[]): Record<string, AnswerDraft> {
  const out: Record<string, AnswerDraft> = {};
  for (const q of questions) out[q.field_id] = { value: q.suggestion || '', save: q.can_save && q.save_default };
  return out;
}

export function unansweredRequired(questions: AgentQuestion[], answers: Record<string, AnswerDraft>): number {
  return questions.filter((q) => q.required && !(answers[q.field_id]?.value ?? '').trim()).length;
}

/** Only the rows the user really changed. */
export function changedRows(rows: AgentRow[], edits: Record<string, string>): { field_id: string; value: string }[] {
  return rows
    .filter((r) => edits[r.field_id] !== undefined && edits[r.field_id].trim() !== r.value.trim())
    .map((r) => ({ field_id: r.field_id, value: edits[r.field_id].trim() }));
}

/** A key that changes whenever the agent asks something new (to reopen a closed dialog). */
export function askKey(s: AgentSession): string {
  if (s.state === 'waiting_for_answers') return `a:${s.section}:${s.questions.map((q) => q.field_id).join(',')}`;
  if (s.state === 'waiting_for_review') return `r:${s.review?.section}:${s.review?.rows.map((r) => r.field_id).join(',')}`;
  if (s.state === 'waiting_for_submit') return `s:${s.page}`;
  return s.state;
}
