/** Profile completeness meter: src/screens/independent/profileCompleteness.ts */
import { EMPTY_PROFILE, Profile } from '../src/services/independent/types';
import { completenessTitle, profileCompleteness } from '../src/screens/independent/profileCompleteness';

const full: Profile = {
  ...EMPTY_PROFILE,
  full_name: 'Alex Martin',
  email: 'alex@example.com',
  phone: '613-555-0142',
  city: 'Ottawa',
  province: 'Ontario',
  summary: 'Programming student.',
  skills: ['Python', 'React', 'SQL'],
  experience: [{ title: 'Help Desk', company: 'Community Centre', start: '2023', end: '2024', bullets: [] } as never],
  education: [{ credential: 'Diploma', institution: 'Algonquin College', start: '2024', end: '2026' } as never],
  projects: [{ name: 'Budget Tracker', description: 'Flask app', technologies: [] } as never],
};

describe('profileCompleteness', () => {
  it('is 0% for an empty profile, with a hint for every part', () => {
    const r = profileCompleteness(EMPTY_PROFILE);
    expect(r.percent).toBe(0);
    expect(r.missing.map((m) => m.key)).toEqual([
      'name', 'email', 'phone', 'place', 'summary', 'skills', 'experience', 'education', 'projects',
    ]);
  });

  it('is 100% when everything is filled in', () => {
    expect(profileCompleteness(full)).toEqual({ percent: 100, missing: [] });
  });

  it('weights the important parts more and points each hint to its section', () => {
    const r = profileCompleteness({ ...full, education: [], projects: [] });
    expect(r.percent).toBe(75);
    expect(r.missing.map((m) => [m.hint, m.section])).toEqual([
      ['Add your education', 'education'],
      ['Add a project', 'projects'],
    ]);
  });

  it('does not count blank entries, spaces or fewer than 3 skills', () => {
    const r = profileCompleteness({
      ...full,
      full_name: '   ',
      province: '',
      experience: [{ title: ' ', company: '' } as never],
      skills: ['Python', ' ', 'SQL'],
    });
    expect(r.missing.map((m) => m.key)).toEqual(['name', 'place', 'skills', 'experience']);
  });

  it('uses the skills as typed before saving', () => {
    expect(profileCompleteness({ ...full, skills: [] }, ['Python', 'React', 'Git']).percent).toBe(100);
  });

  it('has a short title', () => {
    expect(completenessTitle(60)).toBe('Profile 60% complete');
    expect(completenessTitle(100)).toBe('Profile complete');
  });
});
