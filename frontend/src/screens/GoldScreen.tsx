import React, { memo, useMemo, useState } from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Card from '@components/atoms/Card';
import Chip from '@components/atoms/Chip';
import SegmentedControl, { SegmentOption } from '@components/atoms/SegmentedControl';
import TabPanel from '@components/atoms/TabPanel';
import AmountSummaryCard from '@components/molecules/AmountSummaryCard';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import TrendChart from '@components/molecules/TrendChart';
import BottomTabBar from '@components/organisms/BottomTabBar';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useTabParam } from '@/hooks/useTabParam';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { tabNavigator } from '@/navigation/tabs';
import { marketsService } from '@/services/marketsService';
import { strings } from '@/strings';
import { GoldKarat, GoldQuote, HistoryRange } from '@/types/markets';
import { formatCurrency, formatDateRange, formatDateTime, formatMonthYear, formatNumber, formatPercent } from '@/utils/formatters';
import { formatChangePercent, formatChartLabels } from '@/utils/markets';

const shared = strings.markets;
const copy = shared.gold;

/** Shown lightest to purest; 21K, the most traded purity in Egypt, opens first. */
const KARATS: GoldKarat[] = ['18k', '21k', '24k'];
const DEFAULT_FIRST: GoldKarat[] = ['21k', '18k', '24k'];
const RANGES: HistoryRange[] = ['1w', '1m', '3m', '1y'];

const KARAT_OPTIONS: SegmentOption<GoldKarat>[] = KARATS.map((karat) => ({ value: karat, label: shared.karats[karat] }));
const RANGE_OPTIONS: SegmentOption<HistoryRange>[] = RANGES.map((range) => ({ value: range, label: copy.ranges[range] }));

const bottomBar = (
  <BottomTabBar onTabPress={tabNavigator()} onAddPress={() => router.push(ROUTES.transactions.add)} />
);

const perGram = (amount: number) => shared.perGram(formatCurrency(amount));
const signedCurrency = (value: number) => `${value < 0 ? '−' : '+'}${formatCurrency(Math.abs(value))}`;

/** The quote of one karat: what you pay, and what a dealer pays you. */
const QuoteCard = memo(function QuoteCard({ quote }: { quote: GoldQuote }) {
  const { karat, sell, buy, change } = quote;
  const label = shared.karats[karat];

  return (
    <AmountSummaryCard
      overline={copy.sellOverline(label)}
      amount={perGram(sell)}
      status={{
        label: copy.changeChip(signedCurrency(change), formatChangePercent(change, sell)),
        tone: change < 0 ? 'error' : 'success',
      }}
    >
      <ListRow title={copy.buyLabel} trailing={perGram(buy)} />
      <AppText variant="body12" color={colors.text.secondary}>
        {copy.spread(formatCurrency(sell - buy))}
      </AppText>
    </AmountSummaryCard>
  );
});

/**
 * The karat's price trend over the chosen range. The range is this card's own state, so switching it
 * redraws the chart only, never the rest of the screen.
 */
const TrendCard = memo(function TrendCard({ karat }: { karat: GoldKarat }) {
  const [range, setRange] = useState<HistoryRange>('1m');
  const history = useMemo(() => marketsService.getGoldHistory(karat, range), [karat, range]);
  const xLabels = useMemo(() => formatChartLabels(history, range), [history, range]);

  const label = shared.karats[karat];
  const first = history.points[0];
  const last = history.points[history.points.length - 1];
  const difference = last - first;
  const percent = formatPercent(first ? Math.abs(difference) / first : 0);
  const amount = formatCurrency(Math.abs(difference));

  return (
    <Card>
      <AppText variant="subheading16">{copy.trendTitle}</AppText>
      <SegmentedControl options={RANGE_OPTIONS} value={range} onChange={setRange} scrollable />
      <TrendChart
        points={history.points}
        topLeftLabel={perGram(Math.max(...history.points))}
        topRightLabel={formatMonthYear(history.labels[2])}
        xLabels={xLabels}
      />
      <AppText variant="body12" color={colors.text.secondary}>
        {copy.trendCaption(label, formatCurrency(first), formatNumber(last))}
      </AppText>
      <AppText variant="body12" color={colors.text.secondary}>
        {`${copy.trendPeriod(formatDateRange(history.labels[0], history.labels[2]))}\n${
          difference < 0 ? copy.trendDown(amount, percent) : copy.trendUp(amount, percent)
        }`}
      </AppText>
    </Card>
  );
});

/** Every karat on the same pure-gold basis. */
const PurityCard = memo(function PurityCard({ gold }: { gold: GoldQuote[] }) {
  return (
    <DividedCard title={copy.compareTitle} footnote={copy.purityNote}>
      {gold.map(({ karat, purity, sell }) => (
        <ListRow
          key={karat}
          title={copy.purityRow(shared.karats[karat], formatPercent(purity))}
          trailing={perGram(sell)}
        />
      ))}
    </DividedCard>
  );
});

/**
 * 09-04 · Gold: the dealer quotes per gram for 18K, 21K or 24K (pinned karat tabs), its trend
 * over 1W–1Y and every purity compared on the same basis.
 */
const GoldScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.markets.overview);
  const [karat, changeKarat] = useTabParam(DEFAULT_FIRST);
  const { updatedAt, gold } = marketsService.getSnapshot();
  const quote = gold.find((candidate) => candidate.karat === karat);
  const isMock = isMockSource('markets');
  const updated = shared.updated(formatDateTime(updatedAt));

  return (
    <ScreenLayout
      title={copy.title(shared.karats[karat])}
      onBack={goBack}
      toolbar={<SegmentedControl options={KARAT_OPTIONS} value={karat} onChange={changeKarat} />}
      scrollKey={karat}
      bottomBar={bottomBar}
    >
      {isMock ? <Chip label={shared.sampleChip} tone="warning" /> : null}
      <AppText variant="body12" color={colors.text.secondary}>
        {isMock ? `${updated} · ${shared.source}` : updated}
      </AppText>

      {quote ? (
        <TabPanel index={KARATS.indexOf(karat)}>
          <QuoteCard quote={quote} />
          <TrendCard karat={karat} />
        </TabPanel>
      ) : null}

      <PurityCard gold={gold} />

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />
    </ScreenLayout>
  );
};

export default GoldScreen;
