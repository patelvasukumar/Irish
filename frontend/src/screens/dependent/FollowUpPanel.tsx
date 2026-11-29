/**
 * Follow-up reminder on the job details screen (C7) with a follow-up email
 * written by the free AI model (C2). Irish never sends the email itself: you
 * open it in your email app, send it, then press "I sent it".
 */
import React, { useState } from 'react';
import { Linking, View } from 'react-native';

import { Banner, Button, Card, Muted, Row, SectionTitle, spacing, TextField, useToast } from '@common/dependent';

import { useAction } from '../../services/dependent/hooks';
import { useApi } from '../../services/dependent/settings';
import { formatDate } from '../../services/independent/format';
import type { FollowUpDraft, Job } from '../../services/independent/types';

function joinList(items: string[]): string {
  return items.length <= 1 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
}

export function FollowUpPanel({ job, onChanged }: { job: Job; onChanged: (changes: Partial<Job>) => void }) {
  const api = useApi();
  const toast = useToast();
  const { busy, run } = useAction();
  const [draft, setDraft] = useState<FollowUpDraft | null>(job.follow_up_draft ?? null);
  const [subject, setSubject] = useState(job.follow_up_draft?.subject ?? '');
  const [body, setBody] = useState(job.follow_up_draft?.body ?? '');
  const [instructions, setInstructions] = useState('');

  const fu = job.follow_up;
  const sent = job.follow_ups ?? [];
  if (!fu || (fu.reason === 'not_waiting' && sent.length === 0)) return null;

  const dirty = !!draft && (subject !== draft.subject || body !== draft.body);
  const canWrite = fu.due || fu.reason === 'waiting';

  const write = async () => {
    const d = await run('fu-write', () => api.writeFollowUp(job.id, instructions, null));
    if (!d) return;
    setDraft(d);
    setSubject(d.subject);
    setBody(d.body);
  };

  const saveEdits = async () => {
    const d = await run('fu-edit', () => api.editFollowUp(job.id, subject, body), 'Changes saved');
    if (d) setDraft({ ...d, warning: draft?.warning });
  };

  const openEmail = async () => {
    if (dirty) await saveEdits();
    const url = `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
    Linking.openURL(url).catch(() => toast('Could not open your email app. Copy the text instead.', 'danger'));
  };

  const markSent = async () => {
    if (dirty) await saveEdits();
    const j = await run('fu-sent', () => api.followUpSent(job.id), 'Follow-up recorded. Irish will remind you again if there is still no reply.');
    if (!j) return;
    onChanged({ follow_up: j.follow_up, follow_ups: j.follow_ups, follow_up_draft: null });
    setDraft(null);
    setSubject('');
    setBody('');
  };

  const setMuted = async (muted: boolean) => {
    const j = await run('fu-mute', () => api.muteFollowUp(job.id, muted), muted ? 'Reminders off for this job' : 'Reminders on');
    if (j) onChanged({ follow_up: j.follow_up, follow_up_muted: j.follow_up_muted });
  };

  const status = {
    due: {
      tone: 'warning' as const,
      title: `No reply for ${fu.days_since} days`,
      text:
        fu.count > 0
          ? 'Still nothing since your last follow-up. One more short, polite email is fine.'
          : 'A short, polite follow-up email can bring your application back to the top of the pile.',
    },
    waiting: {
      tone: 'info' as const,
      title: 'Waiting for a reply',
      text: fu.due_at
        ? `If there is still no reply, Irish will remind you on ${formatDate(fu.due_at)}.`
        : 'Irish will remind you if there is no reply.',
    },
    replied: { tone: 'success' as const, title: 'The company replied', text: 'No follow-up needed.' },
    muted: { tone: 'info' as const, title: 'Reminders are off for this job', text: 'Turn them back on at any time.' },
    max_reached: {
      tone: 'info' as const,
      title: `You followed up ${fu.count} times`,
      text: 'It is best to wait now. Irish will not remind you again for this job.',
    },
    not_waiting: { tone: 'info' as const, title: 'Follow-ups', text: 'This application is no longer waiting for a reply.' },
  }[fu.reason];

  const checks = [
    draft?.check_skills.length
      ? `It mentions ${joinList(draft.check_skills)} as if you have it, but it is not on your resume.`
      : '',
    draft?.check_numbers.length
      ? `It uses ${joinList(draft.check_numbers)}, which ${draft.check_numbers.length > 1 ? 'are' : 'is'} not in your resume or the posting.`
      : '',
  ].filter(Boolean);

  return (
    <Card title="Follow-up" icon="alarm-outline" subtitle={fu.due ? 'Needs a follow-up' : undefined}>
      <Banner tone={status.tone} title={status.title} message={status.text} />

      {sent.length > 0 && (
        <Muted>Followed up on {sent.map((s) => formatDate(s.at)).join(', ')}.</Muted>
      )}

      {canWrite && !draft && (
        <>
          <TextField
            label="Extra instructions (optional)"
            placeholder="e.g. mention I finished my AWS course"
            value={instructions}
            onChangeText={setInstructions}
          />
          <Row>
            <Button title="Write follow-up email" icon="mail-outline" loading={busy === 'fu-write'} onPress={write} />
          </Row>
          {busy === 'fu-write' && <Muted>Writing… a local model can take up to a minute.</Muted>}
        </>
      )}

      {draft && (
        <View style={{ gap: spacing.md }}>
          {draft.warning ? <Banner tone="warning" title="Used the offline writer" message={draft.warning} /> : null}
          {checks.length > 0 ? (
            <Banner
              tone="warning"
              title="Check before sending"
              message={`${checks.join(' ')} The AI may have made this up. Edit those lines so the email stays honest.`}
            />
          ) : null}
          <SectionTitle>{`${draft.llm.provider} · ${draft.llm.model}`}</SectionTitle>
          <TextField label="Subject" value={subject} onChangeText={setSubject} />
          <TextField label="Email" lines={12} value={body} onChangeText={setBody} />
          <Row>
            {dirty && <Button title="Save changes" icon="save-outline" small loading={busy === 'fu-edit'} onPress={saveEdits} />}
            <Button title="Open in email app" variant="secondary" icon="open-outline" small onPress={openEmail} />
            <Button title="Write again" variant="ghost" icon="refresh" small loading={busy === 'fu-write'} onPress={write} />
          </Row>
          <Muted>Irish never sends emails for you. Send it from your email app, then press “I sent it”.</Muted>
        </View>
      )}

      <Row>
        {(fu.due || draft) && fu.reason !== 'replied' && (
          <Button title="I sent it" icon="checkmark-done" loading={busy === 'fu-sent'} onPress={markSent} />
        )}
        {fu.reason === 'muted' ? (
          <Button title="Turn reminders back on" variant="ghost" small loading={busy === 'fu-mute'} onPress={() => setMuted(false)} />
        ) : fu.due || fu.reason === 'waiting' ? (
          <Button title="Stop reminders for this job" variant="ghost" small loading={busy === 'fu-mute'} onPress={() => setMuted(true)} />
        ) : null}
      </Row>
    </Card>
  );
}
