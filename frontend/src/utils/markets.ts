import { HistoryRange, PriceHistory } from '@/types/markets';
import { formatDayMonth, formatNumber, formatShortMonth } from './formatters';

const sign = (value: number) => (value < 0 ? '−' : '+');

/** 1.5 → "+1.50", -0.2 → "−0.20", 320 → "+320" (the minus `formatSignedCurrency` uses). */
export const formatSignedNumber = (value: number): string => `${sign(value)}${formatNumber(Math.abs(value))}`;

/** A change against the previous value, as quotes show it: 1.5 on 95.5 → "+1.60%", -0.2 on 13.2 → "−1.49%". */
export const formatChangePercent = (change: number, current: number): string => {
  const previous = current - change;
  const percent = previous ? Math.abs((change / previous) * 100) : 0;
  return `${sign(change)}${percent.toFixed(2)}%`;
};

/** Dates under a chart: days within a month or a week, months beyond that ("Aug", or "Nov 2025" over a year). */
export const formatChartLabels = ({ labels }: PriceHistory, range: HistoryRange = '1m'): string[] =>
  labels.map((date) => {
    if (range === '1y') return `${formatShortMonth(date)} ${date.slice(0, 4)}`;
    return range === '3m' ? formatShortMonth(date) : formatDayMonth(date);
  });
