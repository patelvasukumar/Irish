/**
 * Main flow (demo steps 2-5). Each application is saved as you go, so it can
 * be continued later from its card in the "Application progress" tab.
 *   1. Resume: popup with upload / saved profile / submitted / recent uploads -> C1
 *   2. Job posting (link / text / screenshot)                                 -> C1, C3
 *   3. Matching + missing skills, graph context                               -> C1, C4
 *      + overall fit, best saved resume, duplicate warning (semantic match)
 *   4. Tailored resume: write, edit, save to History                          -> C2
 *      + optional cover letter: write, edit, save to History                  -> C2
 *   5. Submit on the job portal: the apply agent fills it in a browser window,
 *      asks for missing answers and "is this correct?" per section, and asks
 *      before it submits; or apply by hand, then "Mark as submitted"         -> C7, C8, C9
 */
import { router, useFocusEffect } from 'expo-router';
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Linking, Platform, StyleSheet, useWindowDimensions, View } from 'react-native';

import {
  Banner,
  Button,
  Card,
  Chip,
  ChipRow,
  Dialog,
  Label,
  MarkdownView,
  Muted,
  platform,
  Row,
  ScoreRing,
  Screen,
  SectionTitle,
  Segmented,
  spacing,
  TextField,
  useToast,
} from '@common/dependent';

import { useAction } from '../../services/dependent/hooks';
import { pickScreenshot } from '../../services/dependent/pickers';
import { useApi } from '../../services/dependent/settings';
import { formatDate, isValidUrl, place, safeFileName } from '../../services/independent/format';
import type {
  AgentSession,
  AgentStatus,
  Application,
  ApplicationChanges,
  ApplicationDetail,
  BestResumes,
  CoverLetter,
  Credential,
  Duplicates,
  LlmProvider,
  MatchResult,
  Posting,
  TailorResult,
} from '../../services/independent/types';
import { cardSubtitle, cardTitle } from '../independent/applicationCards';
import { showAgentPanel } from '../independent/applyAgent';
import { ApplicationProgressPanel } from './ApplicationProgressPanel';
import { ApplyAgentPanel } from './ApplyAgentPanel';
import { CoverLetterPanel } from './CoverLetterPanel';
import { ResumeChoice, ResumePickerDialog } from './ResumePickerDialog';
import { SelectedResumePanel } from './SelectedResumePanel';

type Tab = 'resume' | 'progress';
type PostingMode = 'link' | 'text' | 'image';
type Draft = Pick<TailorResult, 'id' | 'tailored_resume' | 'llm' | 'warning' | 'check_skills' | 'check_numbers'>;
/** The application on screen. `id` stays null until its first step is saved. */
type Slot = { id: string | null };

const PROVIDERS: { value: LlmProvider | 'default'; label: string }[] = [
  { value: 'default', label: 'Default' },
  { value: 'ollama', label: 'Ollama' },
  { value: 'groq', label: 'Groq' },
  { value: 'gemini', label: 'Gemini' },
  { value: 'claude', label: 'Claude' },
  { value: 'stub', label: 'Offline' },
];

function resumeChanges(c: ResumeChoice | null): ApplicationChanges {
  if (!c) return { resume_source: null, resume_id: null };
  if (c.kind === 'profile') return { resume_source: 'profile', resume_id: null };
  return { resume_source: c.source, resume_id: c.resume.id };
}

function choiceFrom(d: ApplicationDetail): ResumeChoice | null {
  if (d.resume_source === 'profile') return { kind: 'profile' };
  if (d.resume && d.resume_source) return { kind: 'resume', resume: d.resume, source: d.resume_source };
  return null;
}

function listText(items: string[]): string {
  if (items.length <= 1) return items.join('');
  return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
}

export default function TailorScreen() {
  const api = useApi();
  const toast = useToast();
  const { busy, run } = useAction();
  const { width } = useWindowDimensions();

  // ---- the two tabs + applications in progress
  const [tab, setTab] = useState<Tab>('resume');
  const [apps, setApps] = useState<Application[] | null>(null);
  const [appsError, setAppsError] = useState<string | null>(null);
  const [appId, setAppId] = useState<string | null>(null);
  const [opening, setOpening] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Application | null>(null);
  const [submitted, setSubmitted] = useState<{ jobId: string; text: string } | null>(null);

  // ---- step 1: resume, step 2: posting
  const [choice, setChoice] = useState<ResumeChoice | null>(null);
  const [postingMode, setPostingMode] = useState<PostingMode>('link');
  const [link, setLink] = useState('');
  const [postingText, setPostingText] = useState('');
  const [posting, setPosting] = useState<Posting | null>(null);
  const [postingError, setPostingError] = useState<string | null>(null);
  const [busyPosting, setBusyPosting] = useState(false);

  // ---- steps 3, 4, 5
  const [match, setMatch] = useState<MatchResult | null>(null);
  const [instructions, setInstructions] = useState('');
  const [provider, setProvider] = useState<LlmProvider | 'default'>('default');
  const [result, setResult] = useState<Draft | null>(null);
  const [draft, setDraft] = useState('');
  const [preview, setPreview] = useState(true);
  const [format, setFormat] = useState<'pdf' | 'docx' | 'txt'>('pdf');
  const [fileName, setFileName] = useState('');
  const [savedPath, setSavedPath] = useState<string | null>(null);
  const [credentials, setCredentials] = useState<Credential[]>([]);
  const [credentialId, setCredentialId] = useState<string | null>(null);
  const [waiting, setWaiting] = useState(false);
  // Step 5 apply agent (C9): the session of the application on screen.
  const [agent, setAgent] = useState<AgentSession | null>(null);
  const [agentStatus, setAgentStatus] = useState<AgentStatus | null>(null);
  // Cover letter: the panel is rebuilt (fresh state) for each application/resume/posting.
  const [letterSession, setLetterSession] = useState(0);
  const [initialLetter, setInitialLetter] = useState<CoverLetter | null>(null);

  // ---- semantic match extras for the posting on screen (embeddings + pgvector)
  const [semantic, setSemantic] = useState<{ postingId: string; best?: BestResumes; dup?: Duplicates } | null>(null);
  const postingId = posting?.id ?? null;
  useEffect(() => {
    if (!postingId) return;
    let alive = true;
    // Optional extras - the flow works the same if these fail.
    const put = (patch: { best?: BestResumes; dup?: Duplicates }) =>
      alive && setSemantic((s) => ({ ...(s?.postingId === postingId ? s : {}), postingId, ...patch }));
    api.duplicates(postingId).then((dup) => put({ dup })).catch(() => {});
    api.bestResumes(postingId).then((best) => put({ best })).catch(() => {});
    return () => {
      alive = false;
    };
  }, [api, postingId]);
  const extras = semantic && semantic.postingId === postingId ? semantic : null;

  const dirty = !!result && draft !== result.tailored_resume;
  const honestyChecks = [
    result?.check_skills?.length
      ? `It lists ${listText(result.check_skills)}, which ${result.check_skills.length > 1 ? 'are' : 'is'} not on your original resume.`
      : '',
    result?.check_numbers?.length
      ? `It uses ${listText(result.check_numbers)}, which ${result.check_numbers.length > 1 ? 'are' : 'is'} not in your original resume.`
      : '',
  ].filter(Boolean);

  const slot = useRef<Slot>({ id: null });
  /** Latest resume + posting, for handlers that finish after an await. */
  const inputs = useRef<{ choice: ResumeChoice | null; posting: Posting | null }>({ choice: null, posting: null });
  const saveQueue = useRef<Promise<unknown>>(Promise.resolve());
  const matchToken = useRef(0);
  const booted = useRef(false);

  // ------------------------------------------------------------ saving steps
  const upsertCard = useCallback((a: Application) => {
    setApps((list) => {
      const rest = (list ?? []).filter((x) => x.id !== a.id);
      return a.status === 'in_progress' ? [a, ...rest] : rest;
    });
  }, []);

  const showSlot = useCallback((id: string | null) => {
    slot.current = { id };
    setAppId(id);
  }, []);

  /**
   * Save one step of an application (the one on screen by default). The
   * first save creates it. Saves run one at a time, in order.
   */
  const saveStep = useCallback(
    (changes: ApplicationChanges, target: Slot = slot.current): Promise<Application | null> => {
      const job = saveQueue.current.then(async () => {
        try {
          const a = target.id ? await api.updateApplication(target.id, changes) : await api.createApplication(changes);
          target.id = a.id;
          if (slot.current === target) setAppId(a.id);
          upsertCard(a);
          return a;
        } catch (e) {
          toast(`Could not save this step: ${(e as Error).message}`, 'danger');
          return null;
        }
      });
      saveQueue.current = job;
      return job;
    },
    [api, toast, upsertCard],
  );

  const loadCredentials = useCallback(() => {
    api.credentials().then(setCredentials).catch(() => setCredentials([]));
  }, [api]);

  useEffect(() => {
    api.applyAgentStatus().then(setAgentStatus).catch(() => setAgentStatus(null));
  }, [api]);

  /** Step 3 runs by itself when the resume and the posting are both ready. */
  const runMatch = useCallback(
    (c: ResumeChoice | null, p: Posting | null, savedScore: number | null = null) => {
      const token = ++matchToken.current;
      const target = slot.current;
      setMatch(null);
      if (!c || !p) return;
      run('match', () => api.match(p.id, c.kind === 'resume' ? c.resume.id : null)).then((m) => {
        if (!m || token !== matchToken.current) return;
        setMatch(m);
        if (m.score !== savedScore) saveStep({ match_score: m.score }, target);
      });
    },
    [api, run, saveStep],
  );

  /** A new resume or posting clears the later steps (the backend does the same). */
  const applyInputs = useCallback(
    (c: ResumeChoice | null, p: Posting | null) => {
      inputs.current = { choice: c, posting: p };
      setChoice(c);
      setPosting(p);
      setResult(null);
      setDraft('');
      setSavedPath(null);
      setWaiting(false);
      setInitialLetter(null);
      runMatch(c, p);
    },
    [runMatch],
  );

  const selectResume = (c: ResumeChoice) => {
    setPickerOpen(false);
    setSubmitted(null);
    applyInputs(c, inputs.current.posting);
    saveStep(resumeChanges(c));
  };

  const pickSavedResume = async (resumeId: string) => {
    const list = await run('resume', () => api.listResumes());
    const r = list?.find((x) => x.id === resumeId);
    if (r) selectResume({ kind: 'resume', resume: r, source: 'upload' });
  };

  const selectPosting = (p: Posting | null) => {
    applyInputs(inputs.current.choice, p);
    saveStep({ posting_id: p?.id ?? null });
  };

  // ------------------------------------------------------ switching application
  const startBlank = useCallback(() => {
    showSlot(null);
    matchToken.current += 1;
    inputs.current = { choice: null, posting: null };
    setChoice(null);
    setPosting(null);
    setMatch(null);
    setResult(null);
    setDraft('');
    setSavedPath(null);
    setWaiting(false);
    setAgent(null);
    setCredentialId(null);
    setLink('');
    setPostingText('');
    setPostingError(null);
    setInstructions('');
    setFileName('');
    setInitialLetter(null);
    setLetterSession((n) => n + 1);
    setOpening(false);
  }, [showSlot]);

  /** Continue where you left off: load an application's saved steps. */
  const openApplication = useCallback(
    async (id: string) => {
      if (slot.current.id === id) return;
      startBlank();
      showSlot(id);
      setOpening(true);
      try {
        const d = await api.application(id);
        if (slot.current.id !== id) return;
        const c = choiceFrom(d);
        inputs.current = { choice: c, posting: d.posting };
        setChoice(c);
        setPosting(d.posting);
        if (d.posting) setFileName(safeFileName(d.posting.title ?? 'resume') + '_tailored');
        if (d.tailored) {
          setResult({
            id: d.tailored.id,
            tailored_resume: d.tailored.text,
            llm: d.tailored.llm,
            warning: null,
            check_skills: d.tailored.check_skills ?? [],
            check_numbers: d.tailored.check_numbers ?? [],
          });
          setDraft(d.tailored.text);
          setPreview(true);
          setSavedPath(d.tailored.saved_path ?? null);
          loadCredentials();
        }
        setInitialLetter(d.cover_letter ?? null);
        setCredentialId(d.credential_id);
        setWaiting(d.waiting_to_submit);
        runMatch(c, d.posting, d.match_score);
        // An apply agent may still be working on this application (or its window is open).
        api
          .latestApplyAgent(id)
          .then((s) => slot.current.id === id && setAgent(s))
          .catch(() => {});
      } catch (e) {
        toast((e as Error).message, 'danger');
      } finally {
        if (slot.current.id === id) setOpening(false);
      }
    },
    [api, loadCredentials, runMatch, showSlot, startBlank, toast],
  );

  // Refresh the cards whenever the tab gets focus; on the first visit, open
  // the application you worked on last.
  useFocusEffect(
    useCallback(() => {
      let alive = true;
      api
        .applications()
        .then((list) => {
          if (!alive) return;
          setApps(list);
          setAppsError(null);
          if (!booted.current) {
            booted.current = true;
            const untouched = !slot.current.id && !inputs.current.choice && !inputs.current.posting;
            if (list.length && untouched) openApplication(list[0].id);
          }
        })
        .catch((e) => alive && setAppsError((e as Error).message));
      return () => {
        alive = false;
      };
    }, [api, openApplication]),
  );

  const newApplication = () => {
    setSubmitted(null);
    const alreadyBlank = !slot.current.id && !inputs.current.choice && !inputs.current.posting;
    if (!alreadyBlank) startBlank();
    setTab('resume');
    setPickerOpen(true);
  };

  const openCard = (a: Application) => {
    setSubmitted(null);
    setTab('resume');
    openApplication(a.id);
  };

  const confirmDelete = async () => {
    const target = deleteTarget;
    if (!target) return;
    await saveQueue.current;
    const r = await run('delete', () => api.deleteApplication(target.id), 'Application deleted');
    if (!r) return;
    setApps((list) => (list ?? []).filter((a) => a.id !== target.id));
    setDeleteTarget(null);
    if (slot.current.id === target.id) startBlank();
  };

  // ---------------------------------------------------------------- actions
  const readPosting = async (fn: () => Promise<Posting>) => {
    const target = slot.current;
    setPostingError(null);
    setBusyPosting(true);
    try {
      const p = await fn();
      if (slot.current !== target) return; // another application was opened meanwhile
      selectPosting(p);
      setFileName(safeFileName(`${p.title ?? 'resume'}`) + '_tailored');
      toast('Job posting read', 'success');
    } catch (e) {
      if (slot.current !== target) return;
      setPostingError((e as Error).message);
    } finally {
      setBusyPosting(false);
    }
  };

  const postingFromImage = async (source: 'library' | 'camera') => {
    try {
      const img = await pickScreenshot(source);
      if (img) await readPosting(() => api.postingFromImage(img));
    } catch (e) {
      setPostingError((e as Error).message);
    }
  };

  const tailoringLock = useRef(false);

  const tailor = async () => {
    if (tailoringLock.current) return;
    tailoringLock.current = true;

    try {
      await generateTailoredResume();
    } finally {
      tailoringLock.current = false;
    }
  };

  const generateTailoredResume = async () => {
    if (!posting) return;
    const target = slot.current;
    const r = await run('tailor', () =>
      api.tailor(posting.id, choice?.kind === 'resume' ? choice.resume.id : null, instructions, provider === 'default' ? null : provider),
    );
    if (!r) return;
    saveStep({ tailored_id: r.id }, target);
    if (slot.current !== target) return;
    setResult(r);
    setDraft(r.tailored_resume);
    setPreview(true);
    setSavedPath(null);
    setWaiting(false);
    loadCredentials();
  };

  const saveEdits = async () => {
    if (!result) return;
    const t = await run('edit', () => api.editTailored(result.id, draft), 'Changes saved');
    if (t)
      setResult({
        ...result,
        tailored_resume: t.text,
        check_skills: t.check_skills ?? [],
        check_numbers: t.check_numbers ?? [],
      });
  };

  const saveFile = async () => {
    if (!result) return;
    if (dirty) await saveEdits();
    const s = await run('save', () => api.saveTailored(result.id, format, fileName.trim() || undefined));
    if (s) {
      setSavedPath(s.saved);
      // A toast, not a banner: an inline message pushed the buttons below down (bug 13).
      toast(`Saved in history/${s.saved}${s.cloud ? ' and Google Cloud' : ''}`, 'success');
    }
  };

  const download = async () => {
    if (!result) return;
    if (dirty) await saveEdits();
    // Save in the format selected now, so Download never returns an older file
    // (it used to hand back the last PDF even when DOCX or TXT was chosen).
    const s = await run('save', () => api.saveTailored(result.id, format, fileName.trim() || undefined));
    if (!s) return;
    setSavedPath(s.saved);
    const name = s.saved.split('/').pop() ?? `resume.${format}`;
    await run('download', () => platform.saveDownload(api.historyDownloadUrl(s.saved), name));
  };

  /** Step 5: open the portal; the card shows "Waiting to submit" until marked submitted. */
  const openPortal = async () => {
    if (!result) return;
    if (dirty) await saveEdits();
    await saveQueue.current;
    const id = slot.current.id;
    if (!id) return;
    const r = await run('portal', () => api.openPortal(id, credentialId));
    if (!r) return;
    upsertCard(r.application);
    setWaiting(true);
    if (r.open_url) Linking.openURL(r.open_url).catch(() => toast('Could not open the job posting link', 'danger'));
  };

  /** Step 5 with the apply agent: open the site and fill the application, section by section. */
  const startAgent = async () => {
    if (!result) return;
    if (dirty) await saveEdits();
    await saveQueue.current;
    const id = slot.current.id;
    if (!id) return;
    const s = await run('agent', () => api.startApplyAgent(id, credentialId));
    if (!s || slot.current.id !== id) return;
    setAgent(s);
    setWaiting(true);
    api.application(id).then(upsertCard).catch(() => {});
  };

  const onAgentSession = useCallback(
    (s: AgentSession) => setAgent((cur) => (cur && cur.application_id !== s.application_id ? cur : s)),
    [],
  );

  /** The agent submitted it: same as "Mark as submitted". */
  const onAgentSubmitted = useCallback(
    (s: AgentSession) => {
      const id = s.application_id;
      toast('Submitted by the apply agent – moved to the Job Tracker', 'success');
      setApps((list) => (list ?? []).filter((a) => a.id !== id));
      if (slot.current.id === id) {
        startBlank();
        setTab('progress');
      }
      if (s.job) setSubmitted({ jobId: s.job.id, text: [s.job.title, s.job.company].filter(Boolean).join(' · ') });
    },
    [startBlank, toast],
  );

  // Watched here, not in the agent panel: when the agent's window closes right after it
  // submits, the panel disappears in the same update and would never report it.
  const reportedAgent = useRef<string | null>(null);
  useEffect(() => {
    if (agent?.state === 'submitted' && reportedAgent.current !== agent.id) {
      reportedAgent.current = agent.id;
      onAgentSubmitted(agent);
    }
  }, [agent, onAgentSubmitted]);

  const markSubmitted = async () => {
    await saveQueue.current;
    const id = slot.current.id;
    if (!id) return;
    const r = await run('submit', () => api.submitApplication(id));
    if (!r) return;
    toast(
      r.already_applied ? 'Already in the Job Tracker for this posting' : 'Submitted – moved to the Job Tracker',
      r.already_applied ? 'info' : 'success',
    );
    setApps((list) => (list ?? []).filter((a) => a.id !== id));
    startBlank();
    setSubmitted({ jobId: r.job.id, text: [r.job.title, r.job.company].filter(Boolean).join(' · ') });
    setTab('progress');
  };

  const permitted = credentials.filter((c) => c.permission_to_apply);
  const forText = posting
    ? [posting.title || 'Untitled job', posting.company].filter(Boolean).join(' · ')
    : 'New application (no job posting yet)';
  const narrow = width < 560;

  // ---------------------------------------------------------------- render
  return (
    <Screen
      title="Tailor your resume"
      subtitle="Pick a resume and a job posting. Irish finds the matching skills and rewrites your resume for the job."
      actions={<Button title="New application" variant="ghost" icon="add" small onPress={newApplication} />}
    >
      {submitted && (
        <View style={{ gap: spacing.sm }}>
          <Banner tone="success" title="Submitted – moved to the Job Tracker" message={submitted.text} />
          <Row gap={spacing.sm}>
            <Button
              title="View in tracker"
              variant="secondary"
              icon="list-outline"
              small
              onPress={() => router.push(`/tracker/${submitted.jobId}`)}
            />
            <Button title="Dismiss" variant="ghost" small onPress={() => setSubmitted(null)} />
          </Row>
        </View>
      )}

      {/* TWO TABS: Selected resume / Application progress */}
      <Card>
        <Segmented<Tab>
          value={tab}
          onChange={setTab}
          options={[
            { value: 'resume', label: 'Selected resume', icon: 'document-text-outline' },
            {
              value: 'progress',
              label: narrow ? 'In progress' : 'Application progress',
              icon: 'time-outline',
              badge: apps ? apps.length : undefined,
            },
          ]}
        />
        {tab === 'resume' ? (
          <>
            <SelectedResumePanel choice={choice} forText={forText} loading={opening} onChoose={() => setPickerOpen(true)} />
            {!choice && extras?.best?.available && extras.best.resumes.length > 0 && (
              <View style={{ gap: spacing.xs }}>
                <Label>Best fit for this job among your saved resumes</Label>
                <ChipRow>
                  {extras.best.resumes.map((b) => (
                    <Chip
                      key={b.resume_id}
                      icon="sparkles-outline"
                      label={`${b.name} · ${b.fit}% fit`}
                      onPress={() => pickSavedResume(b.resume_id)}
                    />
                  ))}
                </ChipRow>
              </View>
            )}
          </>
        ) : (
          <ApplicationProgressPanel
            apps={apps}
            currentId={appId}
            error={appsError}
            onNew={newApplication}
            onOpen={openCard}
            onDelete={setDeleteTarget}
          />
        )}
      </Card>

      {/* STEP 2 */}
      <Card
        step={2}
        done={!!posting}
        title="Job posting"
        subtitle={
          posting
            ? [posting.title, posting.company, place(posting.city, posting.province)].filter(Boolean).join(' · ')
            : 'Paste a link, the text, or a screenshot of the posting'
        }
        action={posting ? <Button title="Change" variant="ghost" small onPress={() => selectPosting(null)} /> : null}
      >
        {posting ? (
          <>
            {posting.source === 'image' && posting.ocr_confidence != null ? (
              <Muted>Read from screenshot (OCR confidence {posting.ocr_confidence}%).</Muted>
            ) : null}
            {posting.analysis.years_experience_required ? (
              <Muted>Asks for {posting.analysis.years_experience_required}+ years of experience.</Muted>
            ) : null}
            <SkillList skills={posting.analysis.skills} />
            <DuplicateWarning dup={extras?.dup ?? null} />
          </>
        ) : (
          <>
            <Segmented
              value={postingMode}
              onChange={(m) => {
                setPostingMode(m);
                setPostingError(null);
              }}
              options={[
                { value: 'link', label: 'Link', icon: 'link-outline' },
                { value: 'text', label: 'Text', icon: 'reader-outline' },
                { value: 'image', label: 'Screenshot', icon: 'image-outline' },
              ]}
            />
            {postingMode === 'link' && (
              <>
                <TextField
                  label="Job posting link"
                  placeholder="https://…"
                  value={link}
                  onChangeText={setLink}
                  autoCapitalize="none"
                  autoCorrect={false}
                  keyboardType="url"
                  onSubmitEditing={() => isValidUrl(link) && readPosting(() => api.postingFromLink(link.trim()))}
                />
                <Button
                  title="Read posting"
                  icon="globe-outline"
                  disabled={!isValidUrl(link)}
                  loading={busyPosting}
                  onPress={() => readPosting(() => api.postingFromLink(link.trim()))}
                />
              </>
            )}
            {postingMode === 'text' && (
              <>
                <TextField
                  label="Job posting text"
                  placeholder="Paste the job title, company, location and description…"
                  lines={8}
                  value={postingText}
                  onChangeText={setPostingText}
                />
                <Button
                  title="Use this posting"
                  icon="checkmark"
                  disabled={postingText.trim().length < 30}
                  loading={busyPosting}
                  onPress={() => readPosting(() => api.postingFromText(postingText))}
                />
              </>
            )}
            {postingMode === 'image' && (
              <View style={styles.center}>
                <Muted>Irish reads the text from the image (C3, Tesseract OCR).</Muted>
                <Row>
                  <Button title="Choose screenshot" icon="images-outline" loading={busyPosting} onPress={() => postingFromImage('library')} />
                  {Platform.OS !== 'web' && (
                    <Button title="Take photo" variant="secondary" icon="camera-outline" onPress={() => postingFromImage('camera')} />
                  )}
                </Row>
              </View>
            )}
            {postingError ? <Banner tone="danger" message={postingError} /> : null}
          </>
        )}
      </Card>

      {/* STEP 3 */}
      <Card
        step={3}
        done={!!match}
        title="Skill match"
        subtitle={match ? `Graph: ${match.graph_backend}` : 'Appears when the resume and the job posting are both ready'}
      >
        {busy === 'match' && <Muted>Comparing skills…</Muted>}
        {match && <MatchView match={match} />}
        {match && <BetterResume best={extras?.best ?? null} match={match} choice={choice} onUse={pickSavedResume} />}
      </Card>

      {/* STEP 4 */}
      <Card step={4} done={!!savedPath} title="Tailored resume" subtitle="Written by a free AI model (C2)">
        {!match ? (
          <Muted>Finish the steps above first.</Muted>
        ) : (
          <>
            <TextField
              label="Extra instructions (optional)"
              placeholder="e.g. keep it to one page, focus on my React projects"
              value={instructions}
              onChangeText={setInstructions}
            />
            <View style={{ gap: spacing.xs }}>
              <Label>AI model</Label>
              <Segmented value={provider} onChange={setProvider} options={PROVIDERS} />
            </View>
            <Button
              title={result ? 'Write again' : 'Write tailored resume'}
              icon="sparkles-outline"
              loading={busy === 'tailor'}
              onPress={tailor}
            />
            {busy === 'tailor' && <Muted>Writing… a local model can take up to a minute.</Muted>}
          </>
        )}

        {result && (
          <View style={{ gap: spacing.md }}>
            {result.warning ? <Banner tone="warning" title="Used the offline writer" message={result.warning} /> : null}
            {honestyChecks.length > 0 ? (
              <Banner
                tone="warning"
                title="Check before sending"
                message={`${honestyChecks.join(' ')} The AI may have made this up. Edit those lines so the resume stays honest, then save the changes.`}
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
              {`${result.llm.provider} · ${result.llm.model}`}
            </SectionTitle>
            {preview ? (
              <MarkdownView text={draft} />
            ) : (
              <TextField lines={18} value={draft} onChangeText={setDraft} style={styles.mono} />
            )}
            {dirty && (
              <Row>
                <Button title="Save changes" icon="save-outline" small loading={busy === 'edit'} onPress={saveEdits} />
                <Button title="Undo changes" variant="ghost" small onPress={() => setDraft(result.tailored_resume)} />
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
              <Button title="Save" icon="download-outline" loading={busy === 'save'} onPress={saveFile} />
              {savedPath && (
                <Button title="Download" variant="secondary" icon="share-outline" loading={busy === 'download'} onPress={download} />
              )}
            </Row>
          </View>
        )}
      </Card>

      {/* OPTIONAL: COVER LETTER */}
      <CoverLetterPanel
        key={`${letterSession}:${posting?.id ?? ''}:${choice?.kind === 'resume' ? choice.resume.id : choice?.kind ?? ''}`}
        posting={posting}
        resumeId={choice?.kind === 'resume' ? choice.resume.id : null}
        hasResume={!!choice}
        tailoredId={result?.id ?? null}
        provider={provider === 'default' ? null : provider}
        initial={initialLetter}
        onWriteStart={() => {
          const target = slot.current;
          return (id: string) => {
            saveStep({ cover_letter_id: id }, target);
          };
        }}
      />

      {/* STEP 5 */}
      <Card
        step={5}
        done={false}
        title="Submit on the job portal"
        subtitle={
          showAgentPanel(agent)
            ? 'The apply agent is filling it in'
            : waiting
              ? 'Waiting for you to submit'
              : 'Stays in Application progress until it is submitted'
        }
      >
        {!result ? (
          <Muted>Finish the steps above first.</Muted>
        ) : agent && showAgentPanel(agent) ? (
          <ApplyAgentPanel session={agent} onSession={onAgentSession} />
        ) : waiting ? (
          <>
            {agent && agent.state !== 'submitted' ? (
              <Banner tone={agent.state === 'failed' ? 'danger' : 'info'} title={`Apply agent: ${agent.state_label}`} message={agent.message} />
            ) : null}
            <Banner
              tone="warning"
              title="Waiting for you to submit"
              message="Finish the application on the portal. When it is sent, mark it submitted: Irish adds it to the Job Tracker and takes it out of Application progress."
            />
            <Row>
              <Button title="Mark as submitted" icon="checkmark-done" loading={busy === 'submit'} onPress={markSubmitted} />
              {posting?.url && agentStatus?.available ? (
                <Button title="Let Irish fill it again" variant="secondary" icon="sparkles-outline" loading={busy === 'agent'} onPress={startAgent} />
              ) : null}
              {posting?.url ? (
                <Button
                  title="Open portal again"
                  variant="secondary"
                  icon="open-outline"
                  onPress={() => Linking.openURL(posting.url!).catch(() => toast('Could not open the link', 'danger'))}
                />
              ) : null}
            </Row>
          </>
        ) : (
          <>
            {permitted.length > 0 ? (
              <View style={{ gap: spacing.xs }}>
                <Muted>Sign in with a saved login (only sites you gave permission for):</Muted>
                <ChipRow>
                  <Chip label="Apply by hand" selected={credentialId === null} onPress={() => setCredentialId(null)} />
                  {permitted.map((c) => (
                    <Chip
                      key={c.id}
                      icon="key-outline"
                      label={c.company}
                      selected={credentialId === c.id}
                      onPress={() => setCredentialId(c.id)}
                    />
                  ))}
                </ChipRow>
              </View>
            ) : (
              <Muted>Tip: save a company login with permission in Logins to let Irish sign in for you.</Muted>
            )}
            {posting?.url && agentStatus?.available ? (
              <>
                <Muted>
                  Irish opens the job site in a browser window on this computer and fills it in for you. After each section
                  it asks you to check it, it asks you for anything it does not know, and it never submits without your OK.
                </Muted>
                <Button title="Open job portal to apply" icon="open-outline" loading={busy === 'agent'} onPress={startAgent} />
                <Button title="Apply by hand instead" variant="ghost" icon="hand-left-outline" small loading={busy === 'portal'} onPress={openPortal} />
              </>
            ) : (
              <>
                {posting?.url && agentStatus && !agentStatus.available ? (
                  <Banner tone="info" title="Automatic filling is off on this computer" message={agentStatus.message} />
                ) : null}
                <Button
                  title={posting?.url ? 'Open job portal to apply' : 'I am applying now'}
                  icon={posting?.url ? 'open-outline' : 'paper-plane-outline'}
                  loading={busy === 'portal'}
                  onPress={openPortal}
                />
              </>
            )}
            {!posting?.url ? (
              <Muted>This posting has no link. Apply on the company&apos;s site, then mark it submitted here.</Muted>
            ) : null}
          </>
        )}
      </Card>

      <ResumePickerDialog
        visible={pickerOpen}
        forText={forText}
        current={choice}
        onClose={() => setPickerOpen(false)}
        onPick={selectResume}
      />

      <Dialog
        visible={!!deleteTarget}
        title="Delete this application?"
        onClose={() => setDeleteTarget(null)}
        footer={
          <>
            <Button title="Cancel" variant="ghost" onPress={() => setDeleteTarget(null)} />
            <Button title="Delete" variant="danger" icon="trash-outline" loading={busy === 'delete'} onPress={confirmDelete} />
          </>
        }
      >
        {deleteTarget ? <Label>{[cardTitle(deleteTarget), cardSubtitle(deleteTarget)].join(' · ')}</Label> : null}
        <Muted>
          Its job posting, skill match and tailored draft are removed from Application progress. Your uploaded resume
          files and History stay. This cannot be undone.
        </Muted>
      </Dialog>
    </Screen>
  );
}

function SkillList({ skills }: { skills: string[] }) {
  if (!skills.length) return <Muted>No known skills found.</Muted>;
  return (
    <ChipRow>
      {skills.map((s) => (
        <Chip key={s} label={s} />
      ))}
    </ChipRow>
  );
}

function DuplicateWarning({ dup }: { dup: Duplicates | null }) {
  if (!dup?.available || dup.duplicates.length === 0) return null;
  const first = dup.duplicates[0];
  const app = dup.duplicates.flatMap((d) => d.applications)[0];
  const what = [first.title, first.company].filter(Boolean).join(' · ') || 'a posting';
  return (
    <View style={{ gap: spacing.sm }}>
      <Banner
        tone="warning"
        title={dup.already_applied ? 'You may have applied to this job already' : 'You saved this job before'}
        message={
          app
            ? `It looks the same as "${what}", applied on ${formatDate(app.applied_at)} (status: ${app.status}).`
            : `It looks the same as "${what}", saved on ${formatDate(first.created_at)}.`
        }
      />
      {app ? (
        <Row>
          <Button title="View that application" variant="secondary" icon="list-outline" small onPress={() => router.push(`/tracker/${app.job_id}`)} />
        </Row>
      ) : null}
    </View>
  );
}

function BetterResume({
  best,
  match,
  choice,
  onUse,
}: {
  best: BestResumes | null;
  match: MatchResult;
  choice: ResumeChoice | null;
  onUse: (id: string) => void;
}) {
  if (!best?.available || !match.fit?.available) return null;
  const top = best.resumes[0];
  const currentId = choice?.kind === 'resume' ? choice.resume.id : null;
  // Only suggest when another saved resume is clearly better (5+ points).
  if (!top || top.resume_id === currentId || top.fit < match.fit.score + 5) return null;
  return (
    <View style={{ gap: spacing.sm }}>
      <Banner
        tone="info"
        title="Another saved resume fits better"
        message={`"${top.name}" has an overall fit of ${top.fit}% for this job (this one: ${match.fit.score}%).`}
      />
      <Row>
        <Button title={`Use "${top.name}"`} variant="secondary" icon="swap-horizontal-outline" small onPress={() => onUse(top.resume_id)} />
      </Row>
    </View>
  );
}

function MatchView({ match }: { match: MatchResult }) {
  const fit = match.fit?.available ? match.fit : null;
  return (
    <View style={{ gap: spacing.md }}>
      <View style={styles.matchTop}>
        <ScoreRing score={match.score} />
        {fit ? <ScoreRing score={fit.score} label="fit" /> : null}
        <View style={{ flex: 1, gap: 4, minWidth: 180 }}>
          <Label>
            {match.matched.length} of {match.matched.length + match.missing.length} skills in the posting are on your resume
          </Label>
          {fit ? (
            <Muted>
              {`Overall fit ${fit.score}%: how close your whole resume is to the job by meaning, so "machine learning" still counts for "ML".`}
            </Muted>
          ) : null}
          {match.role_skills.title ? (
            <Muted>
              Closest role in the skill graph: {match.role_skills.title} ({match.role_skills.skills.join(', ')})
            </Muted>
          ) : null}
        </View>
      </View>
      <SectionTitle>Matching skills</SectionTitle>
      {match.matched.length ? (
        <ChipRow>
          {match.matched.map((s) => (
            <Chip key={s} label={s} tone="success" icon="checkmark" />
          ))}
        </ChipRow>
      ) : (
        <Muted>None yet.</Muted>
      )}
      <SectionTitle>Missing skills</SectionTitle>
      {match.missing.length ? (
        <ChipRow>
          {match.missing.map((s) => (
            <Chip key={s} label={s} tone="danger" icon="close" />
          ))}
        </ChipRow>
      ) : (
        <Muted>You have every skill the posting lists.</Muted>
      )}
      {match.related.length > 0 && (
        <>
          <SectionTitle>Related skills you have (Graph RAG)</SectionTitle>
          <View style={{ gap: 6 }}>
            {match.related.map((r, i) => (
              <View key={i} style={styles.relRow}>
                <Chip label={r.related_skill_you_have} tone="success" />
                <Muted>{r.relation} →</Muted>
                <Chip label={r.missing} tone="info" />
              </View>
            ))}
          </View>
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  center: { alignItems: 'flex-start', gap: spacing.md },
  viewToggle: { width: 210 },
  matchTop: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.lg },
  relRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.sm },
  mono: { fontFamily: Platform.select({ ios: 'Menlo', android: 'monospace', default: 'monospace' }), fontSize: 13 },
});
