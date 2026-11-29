/**
 * Cover letter (optional step on the Tailor screen, C2).
 * Written by the same free AI model as the tailored resume, from the tailored
 * resume when there is one (so the two agree), then edited and saved to History.
 */
import React, { useState } from 'react';
import { Platform, StyleSheet, View } from 'react-native';

import {
  Banner,
  Button,
  Card,
  Label,
  MarkdownView,
  Muted,
  platform,
  Row,
  SectionTitle,
  Segmented,
  spacing,
  TextField,
} from '@common/dependent';

import { useAction } from '../../services/dependent/hooks';
import { useApi } from '../../services/dependent/settings';
import { safeFileName } from '../../services/independent/format';
import type { CoverLetter, CoverLetterTone, LlmProvider, Posting } from '../../services/independent/types';

const TONES: { value: CoverLetterTone; label: string }[] = [
  { value: 'professional', label: 'Professional' },
  { value: 'enthusiastic', label: 'Enthusiastic' },
  { value: 'concise', label: 'Short' },
];

function joinList(items: string[]): string {
  return items.length <= 1 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
}

export function CoverLetterPanel({
  posting,
  resumeId,
  hasResume,
  tailoredId,
  provider,
  initial,
  onWriteStart,
}: {
  posting: Posting | null;
  /** Saved resume id, or null when the profile is used. */
  resumeId: string | null;
  hasResume: boolean;
  tailoredId: string | null;
  provider: LlmProvider | null;
  /** The letter saved with this application, when it is reopened. */
  initial: CoverLetter | null;
  /** Called when writing starts; returns where to save the new letter's id. */
  onWriteStart: () => (letterId: string) => void;
}) {
  const api = useApi();
  const { busy, run } = useAction();
  const [tone, setTone] = useState<CoverLetterTone>(initial?.tone ?? 'professional');
  const [instructions, setInstructions] = useState('');
  const [letter, setLetter] = useState<CoverLetter | null>(initial);
  const [draft, setDraft] = useState(initial?.text ?? '');
  const [preview, setPreview] = useState(true);
  const [format, setFormat] = useState<'pdf' | 'docx' | 'txt'>('pdf');
  const [fileName, setFileName] = useState(
    posting ? `${safeFileName(posting.title ?? 'job')}_cover_letter` : 'cover_letter',
  );
  const [savedPath, setSavedPath] = useState<string | null>(initial?.saved_path ?? null);

  const dirty = !!letter && draft !== letter.text;
  const ready = !!posting && hasResume;
  const checks = [
    letter?.check_skills.length
      ? `It mentions ${joinList(letter.check_skills)} as if you have it, but it is not on your resume.`
      : '',
    letter?.check_numbers.length
      ? `It uses ${joinList(letter.check_numbers)}, which ${letter.check_numbers.length > 1 ? 'are' : 'is'} not in your resume or the posting.`
      : '',
  ].filter(Boolean);

  const write = async () => {
    if (!posting) return;
    const commit = onWriteStart();
    const l = await run('letter', () =>
      api.writeCoverLetter({
        posting_id: posting.id,
        resume_id: resumeId,
        tailored_id: tailoredId,
        tone,
        instructions,
        provider,
      }),
    );
    if (!l) return;
    commit(l.id);
    setLetter(l);
    setDraft(l.text);
    setPreview(true);
    setSavedPath(null);
  };

  const saveEdits = async () => {
    if (!letter) return null;
    const l = await run('letter-edit', () => api.editCoverLetter(letter.id, draft), 'Changes saved');
    if (l) setLetter({ ...letter, ...l, warning: letter.warning });
    return l;
  };

  const saveFile = async () => {
    if (!letter) return;
    if (dirty) await saveEdits();
    const s = await run(
      'letter-save',
      () => api.saveCoverLetter(letter.id, format, fileName.trim() || undefined),
      `Cover letter saved to history as ${format.toUpperCase()}`,
    );
    if (s) setSavedPath(s.saved);
  };

  const download = async () => {
    if (!savedPath) return;
    const name = savedPath.split('/').pop() ?? `cover_letter.${format}`;
    await run('letter-download', () => platform.saveDownload(api.historyDownloadUrl(savedPath), name));
  };

  return (
    <Card icon="mail-outline" title="Cover letter" subtitle="Optional · written by the same free AI model (C2)">
      {!ready ? (
        <Muted>Pick a resume and a job posting first.</Muted>
      ) : (
        <>
          <View style={{ gap: spacing.xs }}>
            <Label>Tone</Label>
            <Segmented value={tone} onChange={setTone} options={TONES} />
          </View>
          <TextField
            label="Extra instructions (optional)"
            placeholder="e.g. mention that I can start in January"
            value={instructions}
            onChangeText={setInstructions}
          />
          <Muted>
            Uses only the facts in your original resume, so nothing new is made up. You can write it before or after
            the tailored resume.
          </Muted>
          <Button
            title={letter ? 'Write again' : 'Write cover letter'}
            icon="mail-outline"
            loading={busy === 'letter'}
            onPress={write}
          />
          {busy === 'letter' && <Muted>Writing… a local model can take up to a minute.</Muted>}
        </>
      )}

      {letter && (
        <View style={{ gap: spacing.md }}>
          {letter.warning ? <Banner tone="warning" title="Used the offline writer" message={letter.warning} /> : null}
          {checks.length > 0 ? (
            <Banner
              tone="warning"
              title="Check before sending"
              message={`${checks.join(' ')} The AI may have made this up. Edit those lines so the letter stays honest.`}
            />
          ) : null}
          <SectionTitle
            right={
              <View style={styles.viewToggle}>
                <Segmented
                  value={preview ? 'preview' : 'edit'}
                  onChange={(v) => setPreview(v === 'preview')}
                  options={[
                    { value: 'preview', label: 'Preview', icon: 'eye-outline' },
                    { value: 'edit', label: 'Edit', icon: 'create-outline' },
                  ]}
                />
              </View>
            }
          >
            {`${letter.llm.provider} · ${letter.llm.model}`}
          </SectionTitle>
          {preview ? (
            <MarkdownView text={draft} />
          ) : (
            <TextField lines={16} value={draft} onChangeText={setDraft} style={styles.mono} />
          )}
          {dirty && (
            <Row>
              <Button title="Save changes" icon="save-outline" small loading={busy === 'letter-edit'} onPress={saveEdits} />
              <Button title="Undo changes" variant="ghost" small onPress={() => setDraft(letter.text)} />
            </Row>
          )}

          <SectionTitle>Save to history</SectionTitle>
          <Segmented
            value={format}
            onChange={setFormat}
            options={[
              { value: 'pdf', label: 'PDF' },
              { value: 'docx', label: 'DOCX' },
              { value: 'txt', label: 'TXT' },
            ]}
          />
          <TextField label="File name" value={fileName} onChangeText={setFileName} autoCapitalize="none" />
          <Row>
            <Button title="Save" icon="download-outline" loading={busy === 'letter-save'} onPress={saveFile} />
            {savedPath && (
              <Button
                title="Download"
                variant="secondary"
                icon="share-outline"
                loading={busy === 'letter-download'}
                onPress={download}
              />
            )}
          </Row>
          {savedPath ? <Banner tone="success" message={`Saved in history/${savedPath}`} /> : null}
        </View>
      )}
    </Card>
  );
}

const styles = StyleSheet.create({
  viewToggle: { width: 210 },
  mono: { fontFamily: Platform.select({ ios: 'Menlo', android: 'monospace', default: 'monospace' }), fontSize: 13 },
});
