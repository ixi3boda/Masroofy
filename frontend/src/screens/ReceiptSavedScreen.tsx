import React from 'react';
import { Redirect, useLocalSearchParams } from 'expo-router';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import StateSummary from '@components/molecules/StateSummary';
import DetailList from '@components/organisms/DetailList';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { dashboardService } from '@/services/dashboardService';
import { transactionService } from '@/services/transactionService';
import { strings } from '@/strings';
import { formatCurrency, formatDate, formatMonthName } from '@/utils/formatters';

const shared = strings.receipts;
const copy = shared.saved;

const goHome = () => router.dismissTo(ROUTES.app.home);

/** 05-07 · Receipt Expense Saved: the fields the user confirmed, saved once as a new expense with its receipt. */
const ReceiptSavedScreen: React.FC = () => {
  const { id } = useLocalSearchParams<{ id: string }>();
  const goBack = useGoBack(ROUTES.app.home);
  const transaction = transactionService.getTransaction(id);

  if (!transaction?.receipt) return <Redirect href={ROUTES.app.home} />;

  const { title, category, date, accountId, receipt } = transaction;
  const amount = formatCurrency(Math.abs(transaction.amount));
  const month = formatMonthName(date);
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

      <DividedCard title={copy.cardTitle} action={<Chip label={copy.chip} />}>
        <ListRow title={copy.merchant} trailing={title} />
        <DetailList
          details={[
            { label: copy.amount, value: amount },
            { label: copy.date, value: formatDate(date) },
            { label: copy.category, value: strings.categories[category] },
            { label: shared.account, value: account?.label ?? strings.transactions.details.noAccount },
          ]}
        />
      </DividedCard>

      {isThisMonth ? (
        <FeedbackBanner
          tone="success"
          title={copy.bannerTitle(month)}
          message={copy.bannerMessage(amount, month, formatCurrency(dashboardService.getSummary().totalExpense))}
        />
      ) : null}
    </ScreenLayout>
  );
};

export default ReceiptSavedScreen;
