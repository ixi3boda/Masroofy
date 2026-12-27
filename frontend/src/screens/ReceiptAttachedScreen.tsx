import React from 'react';
import { Redirect, useLocalSearchParams } from 'expo-router';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import StateSummary from '@components/molecules/StateSummary';
import TransactionRecordCard from '@components/organisms/TransactionRecordCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { CATEGORY_ICONS } from '@/constants/categories';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { dashboardService } from '@/services/dashboardService';
import { transactionService } from '@/services/transactionService';
import { useReceiptScanStore } from '@/store/receiptScanStore';
import { strings } from '@/strings';
import { formatCurrency, formatDate, formatMonthName } from '@/utils/formatters';

const shared = strings.receipts;
const copy = shared.attached;

const goHome = () => {
  useReceiptScanStore.getState().clear();
  router.dismissTo(ROUTES.app.home);
};

/** 05-05 · Receipt Saved: the receipt is kept with the existing expense; no expense is added. */
const ReceiptAttachedScreen: React.FC = () => {
  const { id } = useLocalSearchParams<{ id: string }>();
  const goBack = useGoBack(ROUTES.app.home);
  const transaction = transactionService.getTransaction(id);

  if (!transaction?.receipt) return <Redirect href={ROUTES.app.home} />;

  const { title, category, date, accountId, receipt } = transaction;
  const month = formatMonthName(date);
  const spending = formatCurrency(dashboardService.getSummary().totalExpense);
  const account = transactionService.getAccounts().find((candidate) => candidate.id === accountId);
  const isThisMonth = date.slice(0, 7) === transactionService.getToday().slice(0, 7);

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button
            title={copy.viewTransaction}
            onPress={() => router.push({ pathname: ROUTES.transactions.details, params: { id } })}
          />
          <Button title={copy.backHome} variant="outline" onPress={goHome} />
        </>
      }
    >
      <StateSummary icon="file-check" heading={copy.heading} description={copy.description(receipt.merchant)} />

      <Chip label={copy.chip} tone="success" />

      <TransactionRecordCard
        transaction={{
          title,
          meta: shared.recordMeta(strings.categories[category], formatDate(date)),
          amount: formatCurrency(Math.abs(transaction.amount)),
          icon: CATEGORY_ICONS[category],
        }}
        details={[
          { label: shared.account, value: account?.shortLabel ?? strings.transactions.details.noAccount },
          { label: copy.status, value: copy.recorded },
        ]}
        footnote={isThisMonth ? copy.footnote(month, spending) : undefined}
      />

      {isThisMonth ? (
        <FeedbackBanner tone="success" title={copy.bannerTitle} message={copy.bannerMessage(month, spending)} />
      ) : null}
    </ScreenLayout>
  );
};

export default ReceiptAttachedScreen;
