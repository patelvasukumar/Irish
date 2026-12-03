/**
 * Common components every screen calls (part 2, C6): render them and check
 * what the user sees, what a screen reader hears, and that presses work.
 */
import { fireEvent, render, screen } from '@testing-library/react-native';
import React from 'react';

import { Button } from '../common-components/independent/Button';
import { Chip } from '../common-components/independent/Chip';
import { Banner, ScoreRing, StatusBadge } from '../common-components/independent/Feedback';
import { Segmented } from '../common-components/independent/Segmented';

describe('Button', () => {
  it('shows its title, is a labelled button, and calls onPress', async () => {
    const onPress = jest.fn();
    await render(<Button title="Add company credential" icon="add" onPress={onPress} />);
    const button = screen.getByRole('button', { name: 'Add company credential' });
    await fireEvent.press(button);
    expect(onPress).toHaveBeenCalledTimes(1);
  });

  it('cannot be pressed while loading or disabled', async () => {
    const onPress = jest.fn();
    await render(
      <>
        <Button title="Save" loading onPress={onPress} />
        <Button title="Delete" disabled onPress={onPress} />
      </>,
    );
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Delete' }));
    expect(onPress).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Save' })).toBeBusy();
    expect(screen.getByRole('button', { name: 'Delete' })).toBeDisabled();
  });
});

describe('Segmented (tabs such as Link / Text / Screenshot)', () => {
  it('marks the chosen tab, labels each tab and reports a change', async () => {
    const onChange = jest.fn();
    await render(
      <Segmented
        value="link"
        onChange={onChange}
        options={[
          { value: 'link', label: 'Link' },
          { value: 'text', label: 'Text', badge: 3 },
        ]}
      />,
    );
    expect(screen.getByRole('tab', { name: 'Link' })).toBeSelected();
    expect(screen.getByRole('tab', { name: 'Text' })).not.toBeSelected();
    expect(screen.getByText('3')).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole('tab', { name: 'Text' }));
    expect(onChange).toHaveBeenCalledWith('text');
  });
});

describe('Chip (tracker filters)', () => {
  it('is a selectable button when it can be pressed', async () => {
    const onPress = jest.fn();
    await render(<Chip label="Ottawa" selected onPress={onPress} />);
    const chip = screen.getByRole('button', { name: 'Ottawa' });
    expect(chip).toBeSelected();
    await fireEvent.press(chip);
    expect(onPress).toHaveBeenCalled();
  });

  it('is plain text when it cannot be pressed', async () => {
    await render(<Chip label="Python" />);
    expect(screen.getByText('Python')).toBeOnTheScreen();
    expect(screen.queryByRole('button')).toBeNull();
  });
});

describe('Feedback components', () => {
  it('StatusBadge shows each of the four tracker statuses', async () => {
    const statuses = ['Applied', 'Interview in progress', 'Rejected', 'Successful'];
    await render(
      <>
        {statuses.map((s) => (
          <StatusBadge key={s} status={s} />
        ))}
      </>,
    );
    statuses.forEach((s) => expect(screen.getByText(s)).toBeOnTheScreen());
  });

  it('ScoreRing shows the score and reads it out', async () => {
    await render(<ScoreRing score={84} label="fit" />);
    expect(screen.getByText('84%')).toBeOnTheScreen();
    expect(screen.getByLabelText('fit score 84 percent')).toBeOnTheScreen();
  });

  it('a danger Banner is announced as an alert', async () => {
    await render(<Banner tone="danger" title="Could not load your logins" message="Is the backend running?" />);
    expect(screen.getByRole('alert')).toHaveTextContent(/Is the backend running\?/);
  });
});
