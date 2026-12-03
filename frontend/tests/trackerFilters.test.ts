/** Tracker panel filter bar (part 2, C6): src/screens/independent/trackerFilters.ts */
import {
  activeFilterCount,
  EMPTY_FILTERS,
  FilterState,
  TIME_OPTIONS,
  toggle,
  toQuery,
} from '../src/screens/independent/trackerFilters';

describe('tracker filters', () => {
  it('offers the time filter from the proposal: all time, 7, 30 and 90 days', () => {
    expect(TIME_OPTIONS.map((o) => o.value)).toEqual(['all', '7', '30', '90']);
  });

  it('sends nothing to the backend when no filter is set', () => {
    expect(toQuery(EMPTY_FILTERS)).toEqual({
      days: null,
      company: null,
      city: null,
      province: null,
      status: null,
      search: null,
    });
    expect(activeFilterCount(EMPTY_FILTERS)).toBe(0);
  });

  it('turns the chosen filters into the backend query', () => {
    const f: FilterState = {
      time: '30',
      company: 'Shopify',
      city: 'Ottawa',
      province: 'Ontario',
      status: 'Applied',
      search: '  developer  ',
    };
    expect(toQuery(f)).toEqual({
      days: 30,
      company: 'Shopify',
      city: 'Ottawa',
      province: 'Ontario',
      status: 'Applied',
      search: 'developer',
    });
    expect(activeFilterCount(f)).toBe(6);
  });

  it('does not count a search made only of spaces', () => {
    const f = { ...EMPTY_FILTERS, search: '   ' };
    expect(activeFilterCount(f)).toBe(0);
    expect(toQuery(f).search).toBeNull();
  });

  it('clears a chip when it is tapped again', () => {
    expect(toggle(null, 'Ottawa')).toBe('Ottawa');
    expect(toggle('Ottawa', 'Ottawa')).toBeNull();
    expect(toggle('Ottawa', 'Kanata')).toBe('Kanata');
  });
});
