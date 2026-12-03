/** Formatting helpers used by every screen: src/services/independent/format.ts */
import {
  formatBytes,
  formatDate,
  isValidUrl,
  place,
  safeFileName,
  splitList,
  timeAgo,
} from '../src/services/independent/format';

describe('formatDate', () => {
  it('shows a Canadian short date, or nothing when there is no date', () => {
    expect(formatDate('2026-11-22T12:00:00Z')).toMatch(/Nov\.? 22, 2026/);
    expect(formatDate(null)).toBe('');
    expect(formatDate('not a date')).toBe('not a date');
  });
});

describe('timeAgo', () => {
  const ago = (ms: number) => new Date(Date.now() - ms).toISOString();
  it('says how long ago something happened', () => {
    expect(timeAgo(ago(10 * 1000))).toBe('just now');
    expect(timeAgo(ago(5 * 60 * 1000))).toBe('5 min ago');
    expect(timeAgo(ago(3 * 3600 * 1000))).toBe('3 h ago');
    expect(timeAgo(ago(2 * 86400 * 1000))).toBe('2 d ago');
    expect(timeAgo(undefined)).toBe('');
  });
});

describe('small helpers', () => {
  it('joins city and province, skipping what is missing', () => {
    expect(place('Ottawa', 'Ontario')).toBe('Ottawa, Ontario');
    expect(place(null, 'Ontario')).toBe('Ontario');
    expect(place(undefined, undefined)).toBe('');
  });

  it('splits the profile skills field on commas and new lines', () => {
    expect(splitList('Python, SQL ,  Git\nReact,,')).toEqual(['Python', 'SQL', 'Git', 'React']);
  });

  it('accepts only http(s) links for job postings and company sites', () => {
    expect(isValidUrl('https://jobs.example.com/123')).toBe(true);
    expect(isValidUrl('  http://example.ca  ')).toBe(true);
    expect(isValidUrl('example.com')).toBe(false);
    expect(isValidUrl('ftp://example.com')).toBe(false);
  });

  it('makes a safe history file name', () => {
    expect(safeFileName('Junior Dev / Shopify: 2026!')).toBe('Junior_Dev_Shopify_2026');
    expect(safeFileName('***')).toBe('resume');
    expect(safeFileName('x'.repeat(200))).toHaveLength(80);
  });

  it('shows file sizes in B, KB and MB', () => {
    expect(formatBytes(512)).toBe('512 B');
    expect(formatBytes(2048)).toBe('2.0 KB');
    expect(formatBytes(3 * 1024 * 1024)).toBe('3.0 MB');
  });
});
