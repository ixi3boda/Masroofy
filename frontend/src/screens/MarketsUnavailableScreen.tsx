import React, { useState } from 'react';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import StateSummary from '@components/molecules/StateSummary';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { marketsService } from '@/services/marketsService';
import { strings } from '@/strings';
import { formatCurrency, formatDateTime, formatNumber } from '@/utils/formatters';

const shared = strings.markets;
const copy = shared.unavailable;

/**
 * 09-05 · No fresh market data: the feed didn't answer, so only the last quotes are shown, marked as
 * such. Retry asks again and returns to the markets once fresh quotes arrive.
 */
const MarketsUnavailableScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.markets.overview);
  const isMounted = useIsMounted();
  const [retrying, setRetrying] = useState(false);
  const [stillUnavailable, setStillUnavailable] = useState(false);
  const { updatedAt, index, stocks, gold } = marketsService.getSnapshot();
  const updated = formatDateTime(updatedAt);

  const retry = async () => {
    setRetrying(true);
    setStillUnavailable(false);
    try {
      await marketsService.refresh();
      goBack();
    } catch {
      if (isMounted()) setStillUnavailable(true);
    } finally {
      if (isMounted()) setRetrying(false);
    }
  };

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.retry} loading={retrying} onPress={retry} />
          <Button title={copy.back} variant="outline" disabled={retrying} onPress={goBack} />
        </>
      }
    >
      <Chip label={copy.chip} tone="warning" />

      <StateSummary icon="cloud-off" tone="error" heading={copy.heading} description={copy.description} />

      <DividedCard
        title={copy.lastTitle}
        subtitle={isMockSource('markets') ? `${shared.updated(updated)} · ${shared.source}` : shared.updated(updated)}
      >
        {stocks.map(({ symbol, price }) => (
          <ListRow key={symbol} title={symbol} subtitle={copy.shareSubtitle} trailing={formatCurrency(price)} />
        ))}
        <ListRow
          title={index.symbol}
          subtitle={shared.overview.indexRowSubtitle}
          trailing={shared.points(formatNumber(index.points))}
        />
        {gold.map(({ karat, sell }) => (
          <ListRow
            key={karat}
            title={shared.overview.goldRow(shared.karats[karat])}
            subtitle={copy.goldSubtitle}
            trailing={shared.perGram(formatCurrency(sell))}
          />
        ))}
      </DividedCard>

      {stillUnavailable ? <FeedbackBanner tone="error" title={copy.stillUnavailable} /> : null}
      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />
    </ScreenLayout>
  );
};

export default MarketsUnavailableScreen;
