/** Shapes returned by the Irish backend (see backend/api). */

export type JobStatus = 'Applied' | 'Interview in progress' | 'Rejected' | 'Successful';
export const JOB_STATUSES: JobStatus[] = ['Applied', 'Interview in progress', 'Rejected', 'Successful'];

export type LlmProvider = 'ollama' | 'groq' | 'gemini' | 'claude' | 'stub';

export interface Location {
  city: string | null;
  province: string | null;
}

export interface Resume {
  id: string;
  name: string;
  text?: string;
  /** upload = file, tailored = copy of a submitted application's resume, text = old pasted resume */
  source?: 'upload' | 'tailored' | 'text';
  from_tailored_id?: string;
  created_at: string;
  analysis: {
    skills: string[];
    word_count: number;
    location: Location;
    contact?: { email: string | null; phone: string | null };
    sections?: string[];
  };
}

export interface Posting {
  id: string;
  title: string | null;
  company: string | null;
  city: string | null;
  province: string | null;
  url: string | null;
  source: 'link' | 'text' | 'image';
  text?: string;
  ocr_confidence?: number | null;
  created_at: string;
  analysis: {
    skills: string[];
    word_count: number;
    location: Location;
    years_experience_required?: number | null;
  };
}

export interface RelatedSkill {
  missing: string;
  related_skill_you_have: string;
  relation: string;
}

export interface MatchResult {
  matched: string[];
  missing: string[];
  extra: string[];
  score: number;
  related: RelatedSkill[];
  role_skills: { title: string | null; skills: string[] };
  graph_backend: string;
  /** Overall fit by meaning (embeddings). Missing on tailor results. */
  fit?: SemanticFit;
}

// ---- Semantic match (embeddings + pgvector)
export type SemanticFit =
  | { available: true; score: number; similarity: number }
  | { available: false; reason: string };

type Unavailable = { available: false; reason: string };

export interface BestResume {
  resume_id: string;
  name: string;
  created_at: string;
  fit: number;
  similarity: number;
  skill_score: number;
}
export type BestResumes = { available: true; resumes: BestResume[] } | Unavailable;

export interface DuplicatePosting {
  /** null when it is a tracker job that has no saved posting (added by hand or from an email). */
  posting_id: string | null;
  title: string | null;
  company: string | null;
  created_at: string;
  similarity: number;
  applications: { job_id: string; status: string; applied_at: string }[];
}
export type Duplicates =
  | { available: true; method?: 'meaning' | 'exact'; duplicates: DuplicatePosting[]; already_applied: boolean }
  | Unavailable;

export interface SimilarJob {
  job_id: string;
  title: string;
  company: string;
  status: string;
  applied_at: string;
  fit: number;
  similarity: number;
}
export type SimilarJobs = { available: true; jobs: SimilarJob[]; summary: Record<string, number> } | Unavailable;

export interface TailorResult {
  id: string;
  tailored_resume: string;
  analysis: MatchResult;
  llm: { provider: string; model: string };
  warning: string | null;
  /** Skills in the tailored resume that the original resume does not list. */
  check_skills: string[];
  /** Numbers / percentages in the tailored resume that are not in the original resume. */
  check_numbers: string[];
}

export interface Tailored {
  id: string;
  text: string;
  company: string | null;
  title: string | null;
  score: number;
  llm: { provider: string; model: string };
  saved_path?: string;
  posting_id?: string;
  resume_id?: string | null;
  check_skills?: string[];
  check_numbers?: string[];
  created_at: string;
}

// ---- Applications in progress (Tailor tab -> "Application progress") ----

/** Where the selected resume came from (the "Choose a resume" popup). */
export type ResumeSource = 'upload' | 'submitted' | 'profile';

export interface Application {
  id: string;
  status: 'in_progress' | 'submitted';
  resume_id: string | null;
  resume_source: ResumeSource | null;
  resume_name: string | null;
  posting_id: string | null;
  title: string | null;
  company: string | null;
  city: string | null;
  province: string | null;
  url: string | null;
  match_score: number | null;
  tailored_id: string | null;
  cover_letter_id?: string | null;
  credential_id: string | null;
  /** Set when "Open job portal" was pressed -> "Waiting to submit". */
  portal_opened_at: string | null;
  submitted_at: string | null;
  job_id: string | null;
  created_at: string;
  updated_at: string;
  // Worked out by the backend
  step: number;
  total_steps: number;
  step_label: string;
  waiting_to_submit: boolean;
  progress: number;
}

export interface ApplicationDetail extends Application {
  resume: Resume | null;
  posting: Posting | null;
  tailored: Tailored | null;
  cover_letter?: CoverLetter | null;
}

// ---- Cover letters (C2)
export type CoverLetterTone = 'professional' | 'enthusiastic' | 'concise';

export interface CoverLetter {
  id: string;
  text: string;
  tone: CoverLetterTone;
  posting_id: string;
  resume_id: string | null;
  tailored_id: string | null;
  based_on: 'resume' | 'profile';
  company: string | null;
  title: string | null;
  llm: { provider: string; model: string };
  /** Skills the job wants but the resume lacks, which the letter seems to claim. */
  check_skills: string[];
  /** Numbers / percentages in the letter that are in neither the resume nor the posting. */
  check_numbers: string[];
  edited: boolean;
  saved_path?: string | null;
  created_at: string;
  /** Only on the response that wrote it: why the offline writer was used. */
  warning?: string | null;
}

export type ApplicationChanges = Partial<
  Pick<
    Application,
    'resume_id' | 'resume_source' | 'posting_id' | 'tailored_id' | 'match_score' | 'credential_id' | 'cover_letter_id'
  >
>;

/** The resume used in one submitted application (same order as the Job Tracker). */
export interface SubmittedResume {
  job_id: string;
  tailored_id: string;
  title: string | null;
  company: string | null;
  city: string | null;
  province: string | null;
  status: JobStatus | null;
  applied_at: string;
  score: number | null;
}

export interface ResumeOptions {
  submitted: SubmittedResume[];
  uploads: Resume[];
  profile: { saved: boolean; full_name: string | null; updated_at: string | null };
}

export interface HistoryItem {
  company: string;
  file_name: string;
  path: string;
  format: 'pdf' | 'docx' | 'txt';
  size_bytes: number;
  modified: number;
}

export interface TrackerEmail {
  id: string;
  job_id: string;
  subject: string;
  sender: string;
  link: string | null;
  received_at: string;
  detected_status: JobStatus | null;
  /** 'rules' or the AI model that sorted the email, e.g. 'ollama:llama3.2' (C7 + C2) */
  classified_by?: string;
}

export interface Job {
  id: string;
  title: string;
  company: string;
  city: string | null;
  province: string | null;
  url: string | null;
  status: JobStatus;
  applied_at: string;
  notes: string;
  resume_id: string | null;
  posting_id?: string | null;
  /** user = by hand, agent = from an email, site = read on the company's job site */
  status_history: { status: JobStatus; at: string; by: 'user' | 'agent' | 'site' }[];
  emails?: TrackerEmail[];
  /** Last time the tracker agent read the status on the company's job site (C7 + C8). */
  site_check?: SiteCheck | null;
  /** Sent with one job: whether "Check job site" can run (a link + a saved login with permission). */
  site_check_possible?: { possible: boolean; reason: string | null };
  prompt_success_options?: SuccessAction[] | null;
  created_at: string;
  updated_at?: string;
  // ---- follow-up reminders
  follow_up?: FollowUpState;
  follow_ups?: { at: string; subject: string | null }[];
  follow_up_draft?: FollowUpDraft | null;
  follow_up_muted?: boolean;
}

export interface SiteCheck {
  checked_at: string;
  status_on_site?: string | null;
  row?: string | null;
  detected_status?: JobStatus | null;
  error: string | null;
}

export interface SiteCheckResult {
  job_id: string;
  status_changed: boolean;
  status: JobStatus;
  site_check: SiteCheck;
  prompt_success_options?: SuccessAction[] | null;
}

export interface FollowUpState {
  due: boolean;
  /** due | waiting | replied | muted | max_reached | not_waiting */
  reason: 'due' | 'waiting' | 'replied' | 'muted' | 'max_reached' | 'not_waiting';
  count: number;
  max: number;
  days_since: number;
  due_at: string | null;
  last_follow_up_at: string | null;
  muted: boolean;
}

export interface FollowUpDraft {
  subject: string;
  body: string;
  llm: { provider: string; model: string };
  check_skills: string[];
  check_numbers: string[];
  edited: boolean;
  created_at: string;
  /** Only on the response that wrote it. */
  warning?: string | null;
}

export type SuccessAction = 'delete_history' | 'save_zip' | 'stop_tracker';

export interface JobList {
  jobs: Job[];
  filters: { companies: string[]; cities: string[]; provinces: string[]; statuses: string[] };
  state: { enabled: boolean };
  /** Jobs that need a follow-up now, counted over all jobs (not only the filtered ones). */
  follow_ups_due?: number;
  /** Jobs per status over all jobs, for the summary row at the top of the Tracker. */
  status_counts?: Partial<Record<JobStatus, number>>;
}

export interface EmailResult {
  is_job: boolean;
  status: JobStatus | null;
  confidence?: number;
  job_id?: string;
  job_created?: boolean;
  status_changed?: boolean;
  skipped?: string;
  reason?: string;
  classified_by?: string;
}

export interface Credential {
  id: string;
  company: string;
  site_url: string;
  domain: string | null;
  username: string;
  username_masked: string;
  password_masked: string;
  permission_to_apply: boolean;
  updated_at: string;
}

export interface Experience {
  title: string;
  company: string;
  location?: string | null;
  start: string;
  end?: string | null;
  bullets: string[];
}
export interface Education {
  credential: string;
  institution: string;
  start: string;
  end?: string | null;
}
export interface Project {
  name: string;
  description: string;
  technologies: string[];
}

export interface Profile {
  full_name: string;
  email?: string | null;
  phone?: string | null;
  city?: string | null;
  province?: string | null;
  linkedin?: string | null;
  github?: string | null;
  /** Used by the apply agent for address fields on job sites. */
  address?: string | null;
  postal_code?: string | null;
  country?: string | null;
  summary: string;
  skills: string[];
  experience: Experience[];
  education: Education[];
  projects: Project[];
  certifications: string[];
}

export const EMPTY_PROFILE: Profile = {
  full_name: '',
  email: '',
  phone: '',
  city: '',
  province: '',
  linkedin: '',
  github: '',
  address: '',
  postal_code: '',
  country: 'Canada',
  summary: '',
  skills: [],
  experience: [],
  education: [],
  projects: [],
  certifications: [],
};

// ---- Apply agent (C9): fills the application on the job portal ----
export type AgentState =
  | 'starting'
  | 'opening'
  | 'signing_in'
  | 'filling'
  | 'waiting_for_answers'
  | 'waiting_for_review'
  | 'waiting_for_submit'
  | 'needs_user_action'
  | 'submitting'
  | 'submitted'
  | 'stopped'
  | 'failed';

/** Where a filled value came from. */
export type AgentSource =
  | 'profile'
  | 'default'
  | 'saved'
  | 'resume_file'
  | 'cover_letter'
  | 'site'
  | 'ai'
  | 'you'
  | 'empty'
  | 'manual';

export type AgentFieldKind =
  | 'text'
  | 'email'
  | 'tel'
  | 'url'
  | 'number'
  | 'date'
  | 'textarea'
  | 'combo'
  | 'select'
  | 'radio'
  | 'listbox'
  | 'checkbox'
  | 'file';

/** Something Irish could not fill by itself. */
export interface AgentQuestion {
  field_id: string;
  label: string;
  kind: AgentFieldKind;
  options: string[] | null;
  required: boolean;
  reason: string;
  /** False for "I agree" boxes and ID / bank numbers: never saved. */
  can_save: boolean;
  save_default: boolean;
  sensitive: boolean;
  suggestion: string;
}

/** One filled field, shown in "Check this section" and the final summary. */
export interface AgentRow {
  field_id: string;
  label: string;
  kind: AgentFieldKind;
  options: string[] | null;
  required: boolean;
  sensitive: boolean;
  section: string | null;
  value: string;
  display: string;
  source: AgentSource;
  source_label: string;
  warning: string | null;
  editable: boolean;
}

export interface AgentSession {
  id: string;
  application_id: string;
  state: AgentState;
  state_label: string;
  message: string;
  site: string;
  url: string;
  company: string | null;
  title: string | null;
  browser: string | null;
  page: number;
  section: string | null;
  questions: AgentQuestion[];
  review: { section: string; rows: AgentRow[]; errors: string[] } | null;
  summary: { section: string; rows: AgentRow[] }[];
  /** Error messages the job site showed. */
  errors: string[];
  filled: number;
  events: { at: string; text: string }[];
  job: { id: string; title: string | null; company: string | null } | null;
  browser_open: boolean;
  started_at: string;
  updated_at: string;
  finished_at: string | null;
}

export interface AgentStatus {
  available: boolean;
  message: string;
  browser: string;
  headless: boolean;
}

/** An answer the apply agent reuses on the next application. */
export interface SavedAnswer {
  id: string;
  question: string;
  key: string;
  answer: string;
  sensitive: boolean;
  created_at: string;
  updated_at: string;
}

export interface Health {
  status: string;
  app: string;
  llm: { provider: string; model: string };
  llm_fallback_to_stub: boolean;
  graph: string;
  database: string;
  ocr: string;
  email_sorting?: string;
  mailbox?: string;
  embeddings?: string;
}
