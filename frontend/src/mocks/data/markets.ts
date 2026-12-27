import { HistoryRange, MarketSnapshot, PriceHistory } from '@/types/markets';

/**
 * Illustrative Egyptian market quotes of the "09 / Stocks & Gold" frames, not live prices.
 * Stocks have no history, as in 09-02 / 09-03. QA-only.
 */
export const mockMarketSnapshot: MarketSnapshot = {
  updatedAt: '2026-10-28T14:30',
  index: {
    symbol: 'EGX30',
    points: 40320,
    change: 320,
    history: {
      points: [38400, 38520, 38480, 38900, 38850, 39300, 39200, 39650, 39600, 39950, 40100, 40320],
      labels: ['2026-10-01', '2026-10-14', '2026-10-28'],
    },
  },
  stocks: [
    { symbol: 'COMI', name: 'Commercial International Bank', price: 95.5, change: 1.5 },
    { symbol: 'FWRY', name: 'Fawry', price: 13.2, change: -0.2 },
  ],
  gold: [
    { karat: '18k', purity: 0.75, sell: 4800, buy: 4750, change: 35 },
    { karat: '21k', purity: 0.875, sell: 5600, buy: 5540, change: 40 },
    { karat: '24k', purity: 1, sell: 6400, buy: 6330, change: 45 },
  ],
};

/** 21K sell quotes per gram for each range, ending on today's EGP 5,600; other karats scale by purity. QA-only. */
export const mockGold21kHistory: Record<HistoryRange, PriceHistory> = {
  '1w': {
    points: [5480, 5500, 5530, 5520, 5560, 5580, 5600],
    labels: ['2026-10-22', '2026-10-25', '2026-10-28'],
  },
  '1m': {
    points: [5300, 5340, 5320, 5410, 5390, 5460, 5440, 5510, 5500, 5560, 5540, 5600],
    labels: ['2026-10-01', '2026-10-14', '2026-10-28'],
  },
  '3m': {
    points: [5050, 5120, 5090, 5180, 5230, 5200, 5310, 5300, 5390, 5460, 5520, 5600],
    labels: ['2026-08-01', '2026-09-15', '2026-10-28'],
  },
  '1y': {
    points: [4300, 4380, 4450, 4520, 4600, 4710, 4800, 4920, 5050, 5180, 5300, 5600],
    labels: ['2025-11-01', '2026-05-01', '2026-10-28'],
  },
};
