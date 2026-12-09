import React, { memo, useCallback, useState } from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Card from '@components/atoms/Card';
import Chip from '@components/atoms/Chip';
import IconButton from '@components/atoms/IconButton';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import TrendChart from '@components/molecules/TrendChart';
import BottomTabBar from '@components/organisms/BottomTabBar';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { tabNavigator } from '@/navigation/tabs';
import { marketsService } from '@/services/marketsService';
import { strings } from '@/strings';
import { GoldKarat, GoldQuote, MarketIndex, StockQuote } from '@/types/markets';
import { keepIfSame } from '@/utils/equality';
import { formatCurrency, formatDateTime, formatMonthYear, formatNumber } from '@/utils/formatters';
import { formatChangePercent, formatChartLabels, formatSignedNumber } from '@/utils/markets';

const shared = strings.markets;
const copy = shared.overview;

const openStock = (symbol: string) => router.push({ pathname: ROUTES.markets.stock, params: { symbol } });
const openGold = (karat: GoldKarat) => router.push({ pathname: ROUTES.markets.gold, params: { tab: karat } });
const exploreGold = () => openGold('21k');
const bottomBar = (
  <BottomTabBar onTabPress={tabNavigator()} onAddPress={() => router.push(ROUTES.transactions.add)} />
);

/** EGX30 with its trend. Memoized: a refresh with unchanged quotes doesn't redraw the chart. */
const IndexCard = memo(function IndexCard({ index }: { index: MarketIndex }) {
  const { symbol, points, change, history } = index;
  const first = history.points[0];
  const last = history.points[history.points.length - 1];

  return (
    <Card>
      <ListRow
        title={symbol}
        titleVariant="subheading16"
        subtitle={copy.indexSubtitle}
        trailing={shared.points(formatNumber(points))}
      />
      <Chip
        label={copy.indexChange(formatSignedNumber(change), formatChangePercent(change, points))}
        tone={change < 0 ? 'error' : 'success'}
      />
      <TrendChart
        points={history.points}
        topLeftLabel={shared.points(formatNumber(Math.max(...history.points)))}
        topRightLabel={formatMonthYear(history.labels[2])}
        xLabels={formatChartLabels(history)}
      />
      <AppText variant="body12" color={colors.text.secondary}>
        {copy.indexCaption(symbol, formatNumber(first), formatNumber(last))}
      </AppText>
    </Card>
  );
});

interface QuotesProps {
  index: MarketIndex;
  stocks: StockQuote[];
  gold: GoldQuote[];
}

/** Shares, the index row and gold per karat. Memoized like `IndexCard`. */
const Quotes = memo(function Quotes({ index, stocks, gold }: QuotesProps) {
  return (
    <>
      <DividedCard title={copy.stocksTitle} subtitle={copy.stocksSubtitle}>
        {stocks.map(({ symbol, name, price, change }) => (
          <ListRow
            key={symbol}
            title={symbol}
            subtitle={name}
            trailing={formatCurrency(price)}
            meta={shared.change(formatSignedNumber(change), formatChangePercent(change, price))}
            metaTone={change < 0 ? 'error' : 'success'}
            showChevron
            onPress={() => openStock(symbol)}
          />
        ))}
        <ListRow
          title={index.symbol}
          subtitle={copy.indexRowSubtitle}
          trailing={formatNumber(index.points)}
          meta={shared.change(formatSignedNumber(index.change), formatChangePercent(index.change, index.points))}
          metaTone={index.change < 0 ? 'error' : 'success'}
        />
      </DividedCard>

      <DividedCard
        title={copy.goldTitle}
        subtitle={copy.goldSubtitle}
        action={<Button title={copy.exploreGold} variant="outline" onPress={exploreGold} />}
      >
        {gold.map(({ karat, sell }) => (
          <ListRow
            key={karat}
            title={copy.goldRow(shared.karats[karat])}
            trailing={shared.perGram(formatCurrency(sell))}
            showChevron
            onPress={() => openGold(karat)}
          />
        ))}
      </DividedCard>
    </>
  );
});

/**
 * 09-01 · Egyptian Markets: EGX30, Egyptian shares and gold per gram (18K, 21K, 24K). Refreshing
 * that finds no fresh quotes opens the "no fresh market data" state (09-05).
 */
const MarketsScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.app.home);
  const isMounted = useIsMounted();
  const [snapshot, setSnapshot] = useState(marketsService.getSnapshot);
  const [refreshing, setRefreshing] = useState(false);
  const isMock = isMockSource('markets');

  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      const next = await marketsService.refresh();
      if (isMounted()) setSnapshot(keepIfSame(next));
    } catch {
      router.push(ROUTES.markets.unavailable);
    } finally {
      if (isMounted()) setRefreshing(false);
    }
  }, [isMounted]);

  const updated = shared.updated(formatDateTime(snapshot.updatedAt));

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      headerRight={
        <IconButton
          name="refresh-cw"
          size={22}
          accessibilityLabel={refreshing ? copy.refreshing : copy.refresh}
          onPress={refreshing ? undefined : refresh}
        />
      }
      bottomBar={bottomBar}
    >
      {isMock ? <Chip label={shared.sampleChip} tone="warning" /> : null}
      <AppText variant="body12" color={colors.text.secondary}>
        {isMock ? `${updated} · ${shared.source}` : updated}
      </AppText>

      <IndexCard index={snapshot.index} />
      <Quotes index={snapshot.index} stocks={snapshot.stocks} gold={snapshot.gold} />

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />
    </ScreenLayout>
  );
};

export default MarketsScreen;
