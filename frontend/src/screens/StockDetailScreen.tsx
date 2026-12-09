import React from 'react';
import { Redirect, useLocalSearchParams } from 'expo-router';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Card from '@components/atoms/Card';
import Chip from '@components/atoms/Chip';
import AmountSummaryCard from '@components/molecules/AmountSummaryCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import StateSummary from '@components/molecules/StateSummary';
import TrendChart from '@components/molecules/TrendChart';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { marketsService } from '@/services/marketsService';
import { strings } from '@/strings';
import { formatCurrency, formatDateTime, formatMonthYear } from '@/utils/formatters';
import { formatChangePercent, formatChartLabels, formatSignedNumber } from '@/utils/markets';

const shared = strings.markets;
const copy = shared.stock;

/** 09-02 / 09-03 · Stock detail: the share price in EGP and its history, when one was supplied. */
const StockDetailScreen: React.FC = () => {
  const { symbol } = useLocalSearchParams<{ symbol: string }>();
  const goBack = useGoBack(ROUTES.markets.overview);
  const { updatedAt, index, stocks } = marketsService.getSnapshot();
  const stock = stocks.find((candidate) => candidate.symbol === symbol);

  if (!stock) return <Redirect href={ROUTES.markets.overview} />;

  const { name, price, change, history } = stock;
  const isMock = isMockSource('markets');
  const updated = shared.updated(formatDateTime(updatedAt));

  return (
    <ScreenLayout
      title={stock.symbol}
      onBack={goBack}
      footer={<Button title={copy.back} onPress={goBack} />}
    >
      {isMock ? <Chip label={shared.sampleChip} tone="warning" /> : null}
      <AppText variant="body12" color={colors.text.secondary}>
        {isMock ? `${updated} · ${shared.source}` : updated}
      </AppText>

      <AmountSummaryCard
        header={<ListRow title={stock.symbol} titleVariant="subheading16" subtitle={name} />}
        overline={copy.overline}
        amount={formatCurrency(price)}
        status={{
          label: shared.change(formatSignedNumber(change), formatChangePercent(change, price)),
          tone: change < 0 ? 'error' : 'success',
        }}
        caption={copy.changeCaption}
      />

      <Card>
        <AppText variant="subheading16">{copy.historyTitle}</AppText>
        {history ? (
          <TrendChart
            points={history.points}
            topLeftLabel={formatCurrency(Math.max(...history.points))}
            topRightLabel={formatMonthYear(history.labels[2])}
            xLabels={formatChartLabels(history)}
          />
        ) : (
          <StateSummary
            size="compact"
            icon="chart-line"
            heading={copy.noHistoryTitle}
            description={copy.noHistoryMessage(stock.symbol)}
          />
        )}
      </Card>

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage(index.symbol)} />

      <AppText variant="body12" color={colors.text.secondary}>
        {copy.footnote}
      </AppText>
    </ScreenLayout>
  );
};

export default StockDetailScreen;
