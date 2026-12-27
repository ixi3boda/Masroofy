import { CURRENCY } from '@/constants/app';
import { GoldKarat, HistoryRange } from '@/types/markets';

/** Copy for the "09 / Stocks & Gold" screens. Notes marked "mock only" are shown only while markets run on mock data. */
export const marketsStrings = {
  /** Mock only. */
  sampleChip: 'Sample prices · Not live',
  updated: (dateTime: string) => `Last updated ${dateTime} Cairo`,
  /** Mock only. */
  source: 'Source: Illustrative data',
  points: (value: string) => `${value} pts`,
  perGram: (amount: string) => `${amount}/g`,
  change: (amount: string, percent: string) => `${amount} (${percent})`,
  karats: { '18k': '18K', '21k': '21K', '24k': '24K' } satisfies Record<GoldKarat, string>,

  overview: {
    title: 'Egyptian Markets',
    refresh: 'Refresh prices',
    refreshing: 'Refreshing prices',
    indexSubtitle: 'Index trend',
    indexChange: (points: string, percent: string) => `${points} pts · ${percent} vs previous close`,
    indexCaption: (symbol: string, from: string, to: string) => `${symbol} close · ${from} → ${to} pts`,
    stocksTitle: 'Egyptian stocks',
    stocksSubtitle: `Shares in ${CURRENCY} · Changes vs previous close`,
    indexRowSubtitle: `Index · points, not ${CURRENCY}`,
    goldTitle: 'Gold in Egypt',
    goldSubtitle: `Indicative sell quotes · Per gram · ${CURRENCY}`,
    goldRow: (karat: string) => `${karat} gold`,
    exploreGold: 'Explore gold prices',
    bannerTitle: 'For learning, not trading',
    bannerMessage: 'Quotes and changes are indicative. They are not live market prices or financial advice.',
  },

  stock: {
    overline: `SHARE PRICE · ${CURRENCY}`,
    changeCaption: 'Change vs previous close',
    historyTitle: 'Price history',
    noHistoryTitle: 'Stock history unavailable',
    noHistoryMessage: (symbol: string) =>
      `No historical series was supplied for ${symbol}. A chart and historical returns cannot be shown reliably.`,
    bannerTitle: 'Shares and index points are different',
    bannerMessage: (index: string) =>
      `This share price is in ${CURRENCY}. ${index} is an index measured in points, not ${CURRENCY}. Its history is in the market overview.`,
    footnote: 'For learning, not trading. No broker connection, trade action or financial forecast is provided.',
    back: 'Back to markets',
  },

  gold: {
    title: (karat: string) => `${karat} Gold`,
    sellOverline: (karat: string) => `${karat} GOLD · DEALER SELLS / YOU BUY`,
    changeChip: (amount: string, percent: string) => `${amount} · ${percent} vs prior quote`,
    buyLabel: 'You sell / Dealer buys',
    spread: (amount: string) => `${amount}/g spread · Excludes making charges, tax and dealer fees.`,
    trendTitle: 'Price trend',
    ranges: { '1w': '1W', '1m': '1M', '3m': '3M', '1y': '1Y' } satisfies Record<HistoryRange, string>,
    trendCaption: (karat: string, from: string, to: string) => `${karat} sell quote · ${from} → ${to}/g`,
    trendPeriod: (period: string) => `${period} · Sell quote per gram`,
    trendUp: (amount: string, percent: string) => `Increase: ${amount}/g (+${percent})`,
    trendDown: (amount: string, percent: string) => `Decrease: ${amount}/g (−${percent})`,
    compareTitle: 'Compare purity',
    purityRow: (karat: string, percent: string) => `${karat} · ${percent} pure`,
    purityNote: 'Sell quotes use the same pure-gold basis: 18K = 75% and 21K = 87.5% of 24K.',
    bannerTitle: 'Information, not investment advice',
    bannerMessage:
      'These prices do not support buying or selling. Confirm current quotes and all charges with a dealer before making decisions.',
  },

  unavailable: {
    title: 'Egyptian Markets',
    chip: 'Data unavailable · Not live',
    heading: 'No fresh market data',
    description: 'Only the last available quotes are shown. Do not treat these values as current quotes.',
    lastTitle: 'Last available quotes',
    shareSubtitle: 'Share price',
    goldSubtitle: 'Dealer sells',
    bannerTitle: 'Verify before deciding',
    bannerMessage: 'No live feed answered. Verify current market information independently before any financial decision.',
    stillUnavailable: 'Still no fresh data. Try again in a moment.',
    retry: 'Retry',
    back: 'Back to markets',
  },
};
