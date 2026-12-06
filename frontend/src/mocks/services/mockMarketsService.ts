import { mockGold21kHistory, mockMarketSnapshot } from '@/mocks/data/markets';
import { MarketsService } from '@/services/types';
import { GoldKarat } from '@/types/markets';
import { strings } from '@/strings';
import { AppError } from '@/utils/errors';

/**
 * Sample quotes in place of a market feed. Refreshing fails on every other attempt, so the
 * "no fresh data" state (09-05) is reachable and its Retry always works. Screens use
 * `@/services/marketsService`, never this file.
 */

const REFRESH_DELAY_MS = 800;
const PRICE_STEP = 5;

let failedLastRefresh = false;

export const mockMarketsService: MarketsService = {
  getSnapshot: () => mockMarketSnapshot,

  async refresh() {
    await new Promise((resolve) => setTimeout(resolve, REFRESH_DELAY_MS));
    failedLastRefresh = !failedLastRefresh;
    if (failedLastRefresh) throw new AppError(strings.common.genericError);
    return mockMarketSnapshot;
  },

  getGoldHistory(karat, range) {
    const history = mockGold21kHistory[range];
    const purityOf = (wanted: GoldKarat) => mockMarketSnapshot.gold.find((quote) => quote.karat === wanted)?.purity;
    const purity = purityOf(karat);
    const basePurity = purityOf('21k');
    if (!purity || !basePurity || purity === basePurity) return history;
    // Same pure-gold basis for every karat, rounded to a dealer's EGP 5 step.
    const scale = purity / basePurity;
    return {
      ...history,
      points: history.points.map((point) => Math.round((point * scale) / PRICE_STEP) * PRICE_STEP),
    };
  },
};
