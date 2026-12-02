/**
 * Profile tab - "Saved answers": answers to job-site questions you chose to
 * save while the apply agent (C9) was filling an application. The agent
 * reuses them next time, so the same question is not asked again.
 */
import React, { useCallback, useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { Banner, Button, Card, Chip, colors, font, Muted, Row, spacing, TextField } from '@common/dependent';

import { useAction, useLoader } from '../../services/dependent/hooks';
import { useApi } from '../../services/dependent/settings';
import type { SavedAnswer } from '../../services/independent/types';

export function SavedAnswersCard() {
  const api = useApi();
  const { busy, run } = useAction();
  const { data, setData, error } = useLoader(useCallback(() => api.savedAnswers(), [api]));
  const [editing, setEditing] = useState<string | null>(null);
  const [text, setText] = useState('');

  const save = async (a: SavedAnswer) => {
    const row = await run(`save-${a.id}`, () => api.updateSavedAnswer(a.id, text.trim()), 'Answer saved');
    if (!row) return;
    setData((list) => (list ?? []).map((x) => (x.id === a.id ? row : x)));
    setEditing(null);
  };

  const remove = async (a: SavedAnswer) => {
    const ok = await run(`del-${a.id}`, () => api.deleteSavedAnswer(a.id), 'Answer deleted');
    if (ok) setData((list) => (list ?? []).filter((x) => x.id !== a.id));
  };

  const list = data ?? [];
  return (
    <Card title="Saved answers" subtitle="Used by the apply agent on the next application" icon="chatbubbles-outline">
      {error ? <Banner tone="danger" message={error} /> : null}
      {!list.length ? (
        <Muted>
          None yet. When the apply agent asks you a question on a job site, tick “Save this answer for next time” and it
          shows up here.
        </Muted>
      ) : null}
      {list.map((a) => (
        <View key={a.id} style={styles.item}>
          <View style={styles.top}>
            <Text style={styles.question}>{a.question}</Text>
            {a.sensitive ? <Chip label="Personal" tone="info" /> : null}
          </View>
          {editing === a.id ? (
            <>
              <TextField value={text} onChangeText={setText} accessibilityLabel={`Answer to ${a.question}`} />
              <Row>
                <Button title="Save" icon="save-outline" small disabled={!text.trim()} loading={busy === `save-${a.id}`} onPress={() => save(a)} />
                <Button title="Cancel" variant="ghost" small onPress={() => setEditing(null)} />
              </Row>
            </>
          ) : (
            <View style={styles.answerLine}>
              <Text style={styles.answer} numberOfLines={3}>
                {a.answer}
              </Text>
              <Button
                title="Change"
                variant="ghost"
                icon="create-outline"
                small
                onPress={() => {
                  setEditing(a.id);
                  setText(a.answer);
                }}
              />
              <Button title="Delete" variant="ghost" icon="trash-outline" small loading={busy === `del-${a.id}`} onPress={() => remove(a)} />
            </View>
          )}
        </View>
      ))}
    </Card>
  );
}

const styles = StyleSheet.create({
  item: { gap: spacing.xs, paddingVertical: spacing.sm, borderTopWidth: 1, borderTopColor: colors.border },
  top: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  question: { flex: 1, fontSize: font.small, fontWeight: '600', color: colors.text },
  answerLine: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: spacing.xs },
  answer: { flex: 1, minWidth: 160, fontSize: font.body, color: colors.text },
});
