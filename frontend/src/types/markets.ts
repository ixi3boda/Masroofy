/** Gold purities sold in Egypt, by karat. */
export type GoldKarat = '18k' | '21k' | '24k';

/** How far back a price history goes. */
export type HistoryRange = '1w' | '1m' | '3m' | '1y';

/** Values in time order, with the first, middle and last dates under the chart (`YYYY-MM-DD`). */
export interface PriceHistory {
  points: number[];
  labels: [string, string, string];
}

/** An Egyptian share, priced in EGP. */
export interface StockQuote {
  symbol: string;
  name: string;
  price: number;
  /** Against the previous close, in EGP. */
  change: number;
  /** Unset when no history is available for the share. */
  history?: PriceHistory;
}

/** The EGX30 index, measured in points (not EGP). */
export interface MarketIndex {
  symbol: string;
  points: number;
  /** Against the previous close, in points. */
  change: number;
  history: PriceHistory;
}

/** Dealer quotes for one gram of gold, in EGP. */
export interface GoldQuote {
  karat: GoldKarat;
  /** Share of pure gold, e.g. 0.875 for 21K. */
  purity: number;
  /** Dealer sells / you buy. */
  sell: number;
  /** You sell / dealer buys. */
  buy: number;
  /** Sell price change against the prior quote. */
  change: number;
}

/** Every quote of one market update. */
export interface MarketSnapshot {
  /** Cairo time, `YYYY-MM-DDTHH:mm`. */
  updatedAt: string;
  index: MarketIndex;
  stocks: StockQuote[];
  /** 18K, 21K then 24K. */
  gold: GoldQuote[];
}
