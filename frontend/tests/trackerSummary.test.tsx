/** Tracker status summary row and the shared ProgressBar. */
import { fireEvent, render, screen } from '@testing-library/react-native';
import React from 'react';

import { ProgressBar } from '../common-components/independent/Feedback';
import { TrackerSummary } from '../src/screens/dependent/TrackerSummary';
import { statusSummary } from '../src/screens/independent/trackerFilters';

describe('statusSummary', () => {
  it('lists the four statuses in order, with 0 for missing ones, and a total', () => {
    expect(statusSummary({ Applied: 5, Rejected: 1 })).toEqual({
      items: [
        { status: 'Applied', count: 5 },
        { status: 'Interview in progress', count: 0 },
        { status: 'Rejected', count: 1 },
        { status: 'Successful', count: 0 },
      ],
      total: 6,
    });
    expect(statusSummary().total).toBe(0);
  });
});

describe('TrackerSummary', () => {
  it('shows a tile per status that a screen reader can read', async () => {
    await render(<TrackerSummary counts={{ Applied: 5, 'Interview in progress': 2 }} selected={null} onSelect={jest.fn()} />);
    expect(screen.getByRole('button', { name: 'Applied: 5 jobs' })).toBeOnTheScreen();
    expect(screen.getByRole('button', { name: 'Interview in progress: 2 jobs' })).toBeOnTheScreen();
    expect(screen.getByRole('button', { name: 'Successful: 0 jobs' })).toBeOnTheScreen();
    expect(screen.getByText('Interview')).toBeOnTheScreen(); // short label on the tile
  });

  it('filters by a status when tapped and marks the chosen one', async () => {
    const onSelect = jest.fn();
    await render(<TrackerSummary counts={{ Applied: 1, Rejected: 3 }} selected="Rejected" onSelect={onSelect} />);
    expect(screen.getByRole('button', { name: 'Rejected: 3 jobs' })).toBeSelected();
    expect(screen.getByRole('button', { name: 'Applied: 1 job' })).not.toBeSelected();
    await fireEvent.press(screen.getByRole('button', { name: 'Applied: 1 job' }));
    expect(onSelect).toHaveBeenCalledWith('Applied');
  });

  it('is hidden when the tracker has no jobs', async () => {
    await render(<TrackerSummary counts={{}} selected={null} onSelect={jest.fn()} />);
    expect(screen.queryByRole('button')).toBeNull();
  });
});

describe('ProgressBar', () => {
  it('reads out its label and value, and keeps the value between 0 and 100', async () => {
    await render(<ProgressBar percent={140} label="Profile complete" />);
    const bar = screen.getByRole('progressbar', { name: 'Profile complete' });
    expect(bar).toHaveAccessibilityValue({ min: 0, max: 100, now: 100 });
  });
});
