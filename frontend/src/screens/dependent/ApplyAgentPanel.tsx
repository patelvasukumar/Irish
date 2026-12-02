/**
 * Tailor step 5 - the apply agent (C9) at work. Shows what it is doing in
 * the browser window, and opens a dialog whenever it asks something:
 * missing answers, "is this section correct?", "submit?".
 */
import Ionicons from '@expo/vector-icons/Ionicons';
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { Button, colors, font, Muted, radius, Row, spacing } from '@common/dependent';

import { useAction } from '../../services/dependent/hooks';
import { useApi } from '../../services/dependent/settings';
import type { AgentSession } from '../../services/independent/types';
import {
  AGENT_POLL_MS,
  agentTone,
  askKey,
  isAgentDone,
  isAgentWaiting,
  isAgentWorking,
  SITE_NAMES,
} from '../independent/applyAgent';
import { MissingAnswersDialog, SectionReviewDialog, SubmitDialog } from './ApplyAgentDialogs';

const TONE = {
  info: { fg: colors.info, bg: colors.infoSoft, icon: 'information-circle' as const },
  warning: { fg: colors.warning, bg: colors.warningSoft, icon: 'hand-right' as const },
  danger: { fg: colors.danger, bg: colors.dangerSoft, icon: 'alert-circle' as const },
  success: { fg: colors.primaryDark, bg: colors.primarySoft, icon: 'checkmark-circle' as const },
};

export function ApplyAgentPanel({
  session,
  onSession,
  onSubmitted,
}: {
  session: AgentSession;
  onSession: (s: AgentSession) => void;
  /** The agent submitted the application and added it to the Job Tracker. */
  onSubmitted: (s: AgentSession) => void;
}) {
  const api = useApi();
  const { busy, run } = useAction();
  const [dismissed, setDismissed] = useState<string | null>(null);
  const reported = useRef<string | null>(null);
  const { state } = session;
  const key = askKey(session);
  const finished = isAgentDone(state) && !session.browser_open;

  // Ask the backend what the agent is doing, until it is finished and its window is closed.
  useEffect(() => {
    if (finished) return;
    let alive = true;
    const timer = setInterval(() => {
      api
        .applyAgent(session.id)
        .then((s) => alive && onSession(s))
        .catch(() => {});
    }, AGENT_POLL_MS);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [api, session.id, finished, onSession]);

  useEffect(() => {
    if (state === 'submitted' && reported.current !== session.id) {
      reported.current = session.id;
      onSubmitted(session);
    }
  }, [state, session, onSubmitted]);

  const send = useCallback(
    async (busyKey: string, fn: () => Promise<AgentSession>) => {
      const s = await run(busyKey, fn);
      if (s) onSession(s);
    },
    [run, onSession],
  );

  const dialogOpen = isAgentWaiting(state) && dismissed !== key;
  const tone = TONE[agentTone(state)];
  const where = [
    SITE_NAMES[session.site] ?? session.site,
    session.browser,
    session.page ? `page ${session.page}` : null,
    session.filled ? `${session.filled} field${session.filled === 1 ? '' : 's'} filled` : null,
  ]
    .filter(Boolean)
    .join(' · ');
  const reopen =
    state === 'waiting_for_answers'
      ? 'Answer the questions'
      : state === 'waiting_for_review'
        ? 'Check the section'
        : state === 'waiting_for_submit'
          ? 'Review and submit'
          : null;

  return (
    <View style={{ gap: spacing.md }}>
      <View style={[styles.status, { backgroundColor: tone.bg }]}>
        {isAgentWorking(state) ? (
          <ActivityIndicator color={tone.fg} />
        ) : (
          <Ionicons name={tone.icon} size={20} color={tone.fg} />
        )}
        <View style={{ flex: 1, gap: 2 }}>
          <Text style={[styles.stateLabel, { color: tone.fg }]}>{session.state_label}</Text>
          <Text style={[styles.message, { color: tone.fg }]}>{session.message}</Text>
        </View>
      </View>
      {where ? <Muted>{where}</Muted> : null}

      {session.events.length ? (
        <View style={styles.events}>
          {session.events
            .slice(-4)
            .reverse()
            .map((e, i) => (
              <Text key={`${e.at}-${i}`} style={styles.event} numberOfLines={1}>
                {`• ${e.text}`}
              </Text>
            ))}
        </View>
      ) : null}

      <Row>
        {state === 'needs_user_action' ? (
          <Button title="I did it, continue" icon="play" loading={busy === 'agent-continue'} onPress={() => send('agent-continue', () => api.agentContinue(session.id))} />
        ) : null}
        {reopen && !dialogOpen ? <Button title={reopen} icon="chatbox-ellipses-outline" onPress={() => setDismissed(null)} /> : null}
        {!isAgentDone(state) ? (
          <Button title="Stop" variant="danger" icon="stop-circle-outline" small loading={busy === 'agent-stop'} onPress={() => send('agent-stop', () => api.agentStop(session.id))} />
        ) : null}
        {isAgentDone(state) && session.browser_open ? (
          <Button title="Close the browser window" variant="secondary" icon="close-circle-outline" small loading={busy === 'agent-close'} onPress={() => send('agent-close', () => api.agentClose(session.id))} />
        ) : null}
      </Row>

      {state === 'waiting_for_answers' ? (
        <MissingAnswersDialog
          key={key}
          visible={dialogOpen}
          session={session}
          busy={busy}
          onClose={() => setDismissed(key)}
          onSend={(answers) => send('agent-answers', () => api.agentAnswers(session.id, answers))}
          onStop={() => send('agent-stop', () => api.agentStop(session.id))}
        />
      ) : null}
      {state === 'waiting_for_review' ? (
        <SectionReviewDialog
          key={key}
          visible={dialogOpen}
          session={session}
          busy={busy}
          onClose={() => setDismissed(key)}
          onContinue={(edits) => send('agent-review', () => api.agentReview(session.id, 'continue', edits))}
          onStop={() => send('agent-review-stop', () => api.agentReview(session.id, 'stop'))}
        />
      ) : null}
      {state === 'waiting_for_submit' ? (
        <SubmitDialog
          key={key}
          visible={dialogOpen}
          session={session}
          busy={busy}
          onClose={() => setDismissed(key)}
          onAnswer={(approve) =>
            send(approve ? 'agent-submit' : 'agent-submit-no', () => api.agentSubmit(session.id, approve))
          }
        />
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  status: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.sm, padding: spacing.md, borderRadius: radius.md },
  stateLabel: { fontSize: font.small, fontWeight: '700' },
  message: { fontSize: font.small, lineHeight: 19 },
  events: { gap: 2 },
  event: { fontSize: font.tiny, color: colors.textMuted },
});
