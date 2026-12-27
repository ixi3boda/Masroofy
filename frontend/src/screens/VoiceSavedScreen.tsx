import React, { useEffect } from 'react';
import { Redirect, useLocalSearchParams } from 'expo-router';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import IconTile from '@components/atoms/IconTile';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import StateSummary from '@components/molecules/StateSummary';
import ScreenLayout from '@components/templates/ScreenLayout';
import { CATEGORY_ICONS } from '@/constants/categories';
import { useHardwareBack } from '@/hooks/useBackNavigation';
import { useDashboardSummary } from '@/hooks/useDashboardSummary';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { transactionService } from '@/services/transactionService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { Transaction } from '@/types/transaction';
import { formatCurrency, formatDate, formatMonthName, formatSignedCurrency } from '@/utils/formatters';

const copy = strings.voice.saved;

const backHome = () => router.dismissTo(ROUTES.app.home);
const viewTransactions = () => router.push(ROUTES.transactions.list);

const toTransactions = (ids?: string) =>
  (ids ? ids.split(',') : [])
    .map((id) => transactionService.getTransaction(id))
    .filter((transaction): transaction is Transaction => !!transaction);

/**
 * 06-09 · Voice Entries Saved: every transaction of one recording, each added on its own or linked to
 * the one already recorded, and where the month's totals now stand.
 */
const VoiceSavedScreen: React.FC = () => {
  const { added, linked } = useLocalSearchParams<{ added?: string; linked?: string }>();
  useHardwareBack(backHome);
  const summary = useDashboardSummary();
  // The review is done: the next recording starts from a clean slate.
  useEffect(() => {
    useVoiceEntryStore.getState().clearEntry();
  }, []);

  const rows = [
    ...toTransactions(added).map((transaction) => ({ transaction, status: copy.added })),
    ...toTransactions(linked).map((transaction) => ({ transaction, status: copy.linked })),
  ];
  if (!rows.length) return <Redirect href={ROUTES.app.home} />;

  const month = formatMonthName(transactionService.getToday());

  return (
    <ScreenLayout
      title={copy.title}
      onBack={backHome}
      footer={
        <>
          <Button title={copy.viewTransactions} onPress={viewTransactions} />
          <Button title={copy.backHome} variant="outline" onPress={backHome} />
        </>
      }
    >
      <StateSummary icon="circle-check" heading={copy.heading(rows.length)} description={copy.description} />
      <Chip label={copy.chip} tone="success" />

      <DividedCard title={copy.listTitle}>
        {rows.map(({ transaction: { id, title, category, date, amount }, status }) => (
          <ListRow
            key={id}
            leading={<IconTile name={CATEGORY_ICONS[category]} />}
            title={title}
            subtitle={`${strings.categories[category]} · ${formatDate(date)}`}
            trailing={formatSignedCurrency(amount)}
            status={{ label: status, tone: status === copy.added ? 'success' : 'info' }}
          />
        ))}
      </DividedCard>

      {summary ? (
        <FeedbackBanner
          tone="success"
          title={copy.bannerTitle(month)}
          message={copy.bannerMessage(month, formatCurrency(summary.totalExpense), formatCurrency(summary.currentBalance))}
        />
      ) : null}
    </ScreenLayout>
  );
};

export default VoiceSavedScreen;
