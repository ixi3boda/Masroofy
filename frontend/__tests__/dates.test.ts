import { addDays, addMonths, getMonthWeeks } from '@/utils/dates';

describe('calendar dates', () => {
  it('adds days and months across month and year ends', () => {
    expect(addDays('2026-10-31', 1)).toBe('2026-11-01');
    expect(addDays('2026-03-01', -1)).toBe('2026-02-28');
    expect(addMonths('2026-12-15', 1)).toBe('2027-01-01');
    expect(addMonths('2026-01-31', -1)).toBe('2025-12-01');
  });

  it('lays a month out in Saturday-first weeks, blank outside the month', () => {
    // 1 Oct 2026 is a Thursday: five blanks (Sat–Wed) come first.
    const weeks = getMonthWeeks('2026-10-28');
    expect(weeks[0]).toEqual([null, null, null, null, null, '2026-10-01', '2026-10-02']);
    expect(weeks.every((week) => week.length === 7)).toBe(true);
    expect(weeks.flat().filter(Boolean)).toHaveLength(31);
    expect(weeks[weeks.length - 1]).toContain('2026-10-31');
  });
});
