import { WEEK_STARTS_ON } from '@/constants/app';

/**
 * Calendar-date helpers on ISO dates (`YYYY-MM-DD`). They work in UTC, so the
 * device's time zone can never move a date by a day.
 */

const toDate = (isoDate: string) => new Date(`${isoDate.slice(0, 10)}T00:00:00Z`);
const toIso = (date: Date) => date.toISOString().slice(0, 10);

/** "2026-10-28", 1 → "2026-10-29" */
export const addDays = (isoDate: string, days: number): string => {
  const date = toDate(isoDate);
  date.setUTCDate(date.getUTCDate() + days);
  return toIso(date);
};

/** First day of the month `months` months after the month of `isoDate`: "2026-10-28", 1 → "2026-11-01". */
export const addMonths = (isoDate: string, months: number): string =>
  toIso(new Date(Date.UTC(Number(isoDate.slice(0, 4)), Number(isoDate.slice(5, 7)) - 1 + months, 1)));

/** "2026-10-28" → "2026-10" */
export const monthOf = (isoDate: string): string => isoDate.slice(0, 7);

/**
 * The weeks shown for the month of `isoDate`, each starting on `WEEK_STARTS_ON`.
 * Days of the neighbouring months are `null`, so only this month's days are tappable.
 */
export const getMonthWeeks = (isoDate: string): (string | null)[][] => {
  const first = addMonths(isoDate, 0);
  const daysInMonth = toDate(addDays(addMonths(isoDate, 1), -1)).getUTCDate();
  const leading = (toDate(first).getUTCDay() - WEEK_STARTS_ON + 7) % 7;
  const cells = [
    ...Array<null>(leading).fill(null),
    ...Array.from({ length: daysInMonth }, (_, index) => addDays(first, index)),
  ];
  const weeks: (string | null)[][] = [];
  for (let start = 0; start < cells.length; start += 7) {
    const week = cells.slice(start, start + 7);
    weeks.push([...week, ...Array<null>(7 - week.length).fill(null)]);
  }
  return weeks;
};
