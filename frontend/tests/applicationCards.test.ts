/** Tailor screen "Application progress" cards and resume popup: src/screens/independent/applicationCards.ts */
import {
  cardInitial,
  cardSubtitle,
  cardTitle,
  progressSummary,
  resumeMeta,
  stepText,
  submittedLine,
  submittedTitle,
} from '../src/screens/independent/applicationCards';

describe('application progress cards', () => {
  it('names a card after its job, or "New application"', () => {
    expect(cardTitle({ title: 'Junior Developer' })).toBe('Junior Developer');
    expect(cardTitle({ title: null })).toBe('New application');
  });

  it('shows company and place, or says there is no posting yet', () => {
    expect(cardSubtitle({ company: 'Shopify', city: 'Ottawa', province: 'Ontario' })).toBe('Shopify · Ottawa, Ontario');
    expect(cardSubtitle({ company: 'Shopify', city: null, province: null })).toBe('Shopify');
    expect(cardSubtitle({ company: null, city: 'Ottawa', province: null })).toBe('No job posting yet');
  });

  it('shows the step, or "Waiting to submit"', () => {
    const app = { step: 4, total_steps: 5, step_label: 'Tailored resume', waiting_to_submit: false };
    expect(stepText(app)).toBe('Step 4 of 5 · Tailored resume');
    expect(stepText({ ...app, waiting_to_submit: true })).toBe('Waiting to submit');
  });

  it('uses the company initial, or + for a blank application', () => {
    expect(cardInitial({ company: ' maple' })).toBe('M');
    expect(cardInitial({ company: null })).toBe('+');
  });

  it('summarises the list with singular and plural', () => {
    expect(progressSummary([])).toMatch(/^No applications in progress/);
    expect(progressSummary([{ waiting_to_submit: false }])).toBe('1 application not submitted yet');
    expect(progressSummary([{ waiting_to_submit: true }, { waiting_to_submit: false }])).toBe(
      '2 applications not submitted yet · 1 waiting for you to submit on the portal',
    );
  });
});

describe('resume popup lines', () => {
  it('describes a submitted application', () => {
    expect(submittedTitle({ title: 'Dev', company: 'Mitel' })).toBe('Dev · Mitel');
    expect(submittedTitle({ title: null, company: null })).toBe('Submitted application');
    expect(submittedLine({ applied_at: '2026-11-22T12:00:00Z', score: 81 })).toMatch(
      /^Tailored resume · submitted Nov\.? 22, 2026 · 81% match$/,
    );
    expect(submittedLine({ applied_at: '2026-11-22T12:00:00Z', score: null })).not.toContain('match');
  });

  it('says where the selected resume comes from', () => {
    const one = { analysis: { skills: ['Python'] } } as never;
    const many = { analysis: { skills: ['Python', 'SQL'] } } as never;
    expect(resumeMeta('profile')).toBe('Irish writes the resume from your Profile form');
    expect(resumeMeta('upload', one)).toBe('Uploaded file · 1 skill found');
    expect(resumeMeta('submitted', many)).toBe('From a submitted application · 2 skills found');
  });
});
