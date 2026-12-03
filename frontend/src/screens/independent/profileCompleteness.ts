/**
 * How complete the Profile form is (pure helper for the completeness meter).
 * A fuller profile gives a better resume when there is none, and lets the
 * apply agent fill job forms with fewer questions.
 */
import type { Profile } from '../../services/independent/types';

/** The profile sections a hint can jump to. */
export type ProfileSection = 'contact' | 'summary' | 'experience' | 'education' | 'projects';

export interface ProfileCheck {
  key: string;
  /** What to do, shown as a tappable hint, e.g. "Add your education". */
  hint: string;
  section: ProfileSection;
  weight: number;
  done: boolean;
}

export interface Completeness {
  percent: number;
  missing: ProfileCheck[];
}

const filled = (v?: string | null) => !!v && v.trim().length > 0;

/**
 * `skills` is passed separately because the form keeps the skills as typed text
 * until it is saved. Weights add up to 100.
 */
export function profileCompleteness(p: Profile, skills: string[] = p.skills): Completeness {
  const checks: ProfileCheck[] = [
    { key: 'name', hint: 'Add your full name', section: 'contact', weight: 15, done: filled(p.full_name) },
    { key: 'email', hint: 'Add your email', section: 'contact', weight: 10, done: filled(p.email) },
    { key: 'phone', hint: 'Add your phone number', section: 'contact', weight: 5, done: filled(p.phone) },
    {
      key: 'place',
      hint: 'Add your city and province',
      section: 'contact',
      weight: 5,
      done: filled(p.city) && filled(p.province),
    },
    { key: 'summary', hint: 'Write a short summary', section: 'summary', weight: 10, done: filled(p.summary) },
    {
      key: 'skills',
      hint: 'List at least 3 skills',
      section: 'summary',
      weight: 15,
      done: skills.filter(filled).length >= 3,
    },
    {
      key: 'experience',
      hint: 'Add a job you have had',
      section: 'experience',
      weight: 15,
      done: p.experience.some((e) => filled(e.title) || filled(e.company)),
    },
    {
      key: 'education',
      hint: 'Add your education',
      section: 'education',
      weight: 15,
      done: p.education.some((e) => filled(e.credential) || filled(e.institution)),
    },
    {
      key: 'projects',
      hint: 'Add a project',
      section: 'projects',
      weight: 10,
      done: p.projects.some((pr) => filled(pr.name)),
    },
  ];
  const percent = checks.reduce((sum, c) => sum + (c.done ? c.weight : 0), 0);
  return { percent, missing: checks.filter((c) => !c.done) };
}

/** "Profile 60% complete" / "Profile complete". */
export function completenessTitle(percent: number): string {
  return percent >= 100 ? 'Profile complete' : `Profile ${percent}% complete`;
}
