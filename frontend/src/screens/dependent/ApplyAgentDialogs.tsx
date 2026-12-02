/**
 * The three questions the apply agent (C9) asks while it fills an application:
 *   MissingAnswersDialog  "Irish needs your answers"         (waiting_for_answers)
 *   SectionReviewDialog   "Is all this correct? Go further?"  (waiting_for_review)
 *   SubmitDialog          "Submit this application?"          (waiting_for_submit)
 */
import Ionicons from '@expo/vector-icons/Ionicons';
import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import {
  Banner,
  Button,
  Chip,
  ChipRow,
  colors,
  Dialog,
  font,
  Label,
  Muted,
  radius,
  SectionTitle,
  spacing,
  TextField,
} from '@common/dependent';

import type { AgentFieldKind, AgentQuestion, AgentRow, AgentSession } from '../../services/independent/types';
import {
  AnswerDraft,
  changedRows,
  choicesFor,
  initialAnswers,
  sourceTone,
  unansweredRequired,
  visibleChoices,
} from '../independent/applyAgent';

// ---- one answer box (text, or choices as chips) ------------------------------------
function AnswerInput({
  kind,
  options,
  value,
  onChange,
  label,
}: {
  kind: AgentFieldKind;
  options: string[] | null;
  value: string;
  onChange: (v: string) => void;
  label: string;
}) {
  const choices = choicesFor(kind, options);
  const [typed, setTyped] = useState('');
  if (choices) {
    const long = choices.length > 14;
    const shown = visibleChoices(choices, typed);
    return (
      <View style={{ gap: spacing.sm }}>
        {long ? (
          <TextField placeholder="Type to find a choice" value={typed} onChangeText={setTyped} accessibilityLabel={`Find a choice for ${label}`} />
        ) : null}
        <ChipRow>
          {shown.map((c) => (
            <Chip key={c} label={c} selected={value === c} onPress={() => onChange(value === c ? '' : c)} />
          ))}
        </ChipRow>
        {long && shown.length < choices.length ? <Muted>{`${choices.length - shown.length} more: type to find them.`}</Muted> : null}
      </View>
    );
  }
  const multi = kind === 'textarea';
  return (
    <TextField
      value={value}
      onChangeText={onChange}
      lines={multi ? 4 : undefined}
      keyboardType={kind === 'email' ? 'email-address' : kind === 'tel' ? 'phone-pad' : kind === 'number' ? 'numeric' : 'default'}
      autoCapitalize={kind === 'email' || kind === 'url' ? 'none' : 'sentences'}
      placeholder={kind === 'date' ? 'YYYY-MM-DD' : undefined}
      accessibilityLabel={label}
    />
  );
}

function SaveToggle({ on, onToggle }: { on: boolean; onToggle: () => void }) {
  return (
    <Pressable onPress={onToggle} accessibilityRole="checkbox" accessibilityState={{ checked: on }} style={styles.saveRow} hitSlop={6}>
      <Ionicons name={on ? 'checkbox' : 'square-outline'} size={18} color={on ? colors.primary : colors.textMuted} />
      <Text style={styles.saveText}>Save this answer for next time</Text>
    </Pressable>
  );
}

// ---- 1. missing answers -------------------------------------------------------------
export function MissingAnswersDialog({
  visible,
  session,
  busy,
  onClose,
  onSend,
  onStop,
}: {
  visible: boolean;
  session: AgentSession;
  busy: string | null;
  onClose: () => void;
  onSend: (answers: { field_id: string; value: string; save: boolean }[]) => void;
  onStop: () => void;
}) {
  const questions = session.questions;
  // A new set of questions gets fresh answers (the parent remounts this with a new key).
  const [answers, setAnswers] = useState<Record<string, AnswerDraft>>(() => initialAnswers(questions));
  const set = (id: string, patch: Partial<AnswerDraft>) =>
    setAnswers((a) => ({ ...a, [id]: { ...a[id], ...patch } }));
  const missing = unansweredRequired(questions, answers);

  const send = () =>
    onSend(questions.map((q) => ({ field_id: q.field_id, value: (answers[q.field_id]?.value ?? '').trim(), save: !!answers[q.field_id]?.save })));

  return (
    <Dialog
      visible={visible}
      title={`Irish needs your answers${session.section ? ` · ${session.section}` : ''}`}
      onClose={onClose}
      wide
      footer={
        <>
          <Button title="Stop" variant="ghost" icon="stop-circle-outline" loading={busy === 'agent-stop'} onPress={onStop} />
          <Button title="Send answers" icon="arrow-forward" loading={busy === 'agent-answers'} onPress={send} />
        </>
      }
    >
      {session.errors.length ? <Banner tone="warning" title="The job site says" message={session.errors.join('\n')} /> : null}
      <Muted>Irish could not fill these by itself. Your answers are typed into the job site for you.</Muted>
      {questions.map((q: AgentQuestion) => (
        <View key={q.field_id} style={styles.question}>
          <Label>{q.label + (q.required ? ' *' : '')}</Label>
          {q.reason ? <Muted>{q.reason}</Muted> : null}
          <AnswerInput kind={q.kind} options={q.options} label={q.label} value={answers[q.field_id]?.value ?? ''} onChange={(value) => set(q.field_id, { value })} />
          {q.can_save ? <SaveToggle on={!!answers[q.field_id]?.save} onToggle={() => set(q.field_id, { save: !answers[q.field_id]?.save })} /> : null}
        </View>
      ))}
      {missing ? (
        <Muted>{`${missing} required answer${missing > 1 ? 's are' : ' is'} still empty. Irish will leave ${missing > 1 ? 'them' : 'it'} empty, and the site may ask again.`}</Muted>
      ) : null}
    </Dialog>
  );
}

// ---- 2. check one section --------------------------------------------------------------
function ReviewRow({
  row,
  value,
  editing,
  onEdit,
  onChange,
}: {
  row: AgentRow;
  value: string;
  editing: boolean;
  onEdit: () => void;
  onChange: (v: string) => void;
}) {
  const changed = value.trim() !== row.value.trim();
  return (
    <View style={[styles.row, row.source === 'ai' && !changed && styles.rowAi]}>
      <View style={styles.rowTop}>
        <Text style={styles.rowLabel}>{row.label + (row.required ? ' *' : '')}</Text>
        <Chip label={changed ? 'You' : row.source_label} tone={changed ? 'info' : sourceTone(row.source)} />
      </View>
      {editing ? (
        <AnswerInput kind={row.kind} options={row.options} label={row.label} value={value} onChange={onChange} />
      ) : (
        <View style={styles.rowValueLine}>
          <Text style={[styles.rowValue, (row.source === 'empty' || row.source === 'manual') && styles.rowValueMuted]} numberOfLines={6}>
            {changed ? value : row.display}
          </Text>
          {row.editable ? <Button title="Change" variant="ghost" icon="create-outline" small onPress={onEdit} /> : null}
        </View>
      )}
      {row.source === 'ai' && !changed ? <Text style={styles.warn}>Written by the AI model from your resume. Read it before you continue.</Text> : null}
      {row.warning ? <Text style={styles.warn}>{row.warning}</Text> : null}
    </View>
  );
}

export function SectionReviewDialog({
  visible,
  session,
  busy,
  onClose,
  onContinue,
  onStop,
}: {
  visible: boolean;
  session: AgentSession;
  busy: string | null;
  onClose: () => void;
  onContinue: (edits: { field_id: string; value: string }[]) => void;
  onStop: () => void;
}) {
  const review = session.review;
  const rows = review?.rows ?? [];
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [editing, setEditing] = useState<Record<string, boolean>>({});
  const changes = changedRows(rows, edits);
  const aiCount = rows.filter((r) => r.source === 'ai').length;
  const manual = rows.filter((r) => r.source === 'manual');

  return (
    <Dialog
      visible={visible}
      title={`Check “${review?.section ?? 'this section'}”`}
      onClose={onClose}
      wide
      footer={
        <>
          <Button title="Stop, I'll finish by hand" variant="secondary" icon="hand-left-outline" loading={busy === 'agent-review-stop'} onPress={onStop} />
          <Button
            title={changes.length ? 'Save changes and continue' : 'All correct, continue'}
            icon="checkmark-done"
            loading={busy === 'agent-review'}
            onPress={() => onContinue(changes)}
          />
        </>
      }
    >
      {review?.errors.length ? <Banner tone="warning" title="The job site says" message={review.errors.join('\n')} /> : null}
      <Muted>
        Irish filled in this section on the job site. Is everything correct? Change anything that is wrong, then continue to the next section.
      </Muted>
      {aiCount ? <Banner tone="warning" message={`${aiCount} answer${aiCount > 1 ? 's were' : ' was'} written by the AI model (yellow). Check ${aiCount > 1 ? 'them' : 'it'} carefully.`} /> : null}
      {manual.length ? (
        <Banner tone="info" title="Do this in the browser window" message={manual.map((r) => r.label).join(', ') + ': Irish cannot fill this. Do it in the browser window before you continue.'} />
      ) : null}
      <View style={{ gap: spacing.sm }}>
        {rows.map((r) => (
          <ReviewRow
            key={r.field_id}
            row={r}
            value={edits[r.field_id] ?? r.value}
            editing={!!editing[r.field_id]}
            onEdit={() => setEditing((e) => ({ ...e, [r.field_id]: true }))}
            onChange={(v) => setEdits((e) => ({ ...e, [r.field_id]: v }))}
          />
        ))}
      </View>
    </Dialog>
  );
}

// ---- 3. submit? -------------------------------------------------------------------------
export function SubmitDialog({
  visible,
  session,
  busy,
  onClose,
  onAnswer,
}: {
  visible: boolean;
  session: AgentSession;
  busy: string | null;
  onClose: () => void;
  onAnswer: (approve: boolean) => void;
}) {
  const who = session.company || 'this company';
  return (
    <Dialog
      visible={visible}
      title="Submit this application?"
      onClose={onClose}
      wide
      footer={
        <>
          <Button title="Don't submit" variant="secondary" icon="close" loading={busy === 'agent-submit-no'} onPress={() => onAnswer(false)} />
          <Button title="Submit application" icon="paper-plane" loading={busy === 'agent-submit'} onPress={() => onAnswer(true)} />
        </>
      }
    >
      <Banner
        tone="warning"
        title={`Irish will press Submit on ${who}'s job site`}
        message="A submitted application cannot be taken back. You can also check every page in the browser window first."
      />
      {session.summary.map((sec) => (
        <View key={sec.section} style={{ gap: spacing.xs }}>
          <SectionTitle>{sec.section}</SectionTitle>
          {sec.rows
            .filter((r) => r.source !== 'empty')
            .map((r) => (
              <View key={r.field_id} style={styles.summaryRow}>
                <Text style={styles.summaryLabel}>{r.label}</Text>
                <Text style={styles.summaryValue} numberOfLines={3}>
                  {r.display}
                </Text>
              </View>
            ))}
        </View>
      ))}
      {!session.summary.length ? <Muted>This page only has a Submit button.</Muted> : null}
    </Dialog>
  );
}

const styles = StyleSheet.create({
  question: { gap: spacing.xs, paddingBottom: spacing.md, borderBottomWidth: 1, borderBottomColor: colors.border },
  saveRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, alignSelf: 'flex-start' },
  saveText: { fontSize: font.small, color: colors.text },
  row: { gap: spacing.xs, padding: spacing.md, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface },
  rowAi: { backgroundColor: colors.warningSoft, borderColor: colors.warningSoft },
  rowTop: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.sm },
  rowLabel: { flex: 1, fontSize: font.small, fontWeight: '600', color: colors.text },
  rowValueLine: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  rowValue: { flex: 1, fontSize: font.body, color: colors.text },
  rowValueMuted: { color: colors.textMuted, fontStyle: 'italic' },
  warn: { fontSize: font.tiny, color: colors.warning },
  summaryRow: { flexDirection: 'row', gap: spacing.md, paddingVertical: 2 },
  summaryLabel: { width: '40%', fontSize: font.small, color: colors.textMuted },
  summaryValue: { flex: 1, fontSize: font.small, color: colors.text },
});
