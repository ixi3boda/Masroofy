import React, { useCallback, useMemo, useState } from 'react';
import { Redirect, useLocalSearchParams } from 'expo-router';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ReceiptPreview from '@components/molecules/ReceiptPreview';
import StateSummary from '@components/molecules/StateSummary';
import TransactionRecordCard from '@components/organisms/TransactionRecordCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { CATEGORY_ICONS } from '@/constants/categories';
import { useHardwareBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { dashboardService } from '@/services/dashboardService';
import { receiptService } from '@/services/receiptService';
import { transactionService } from '@/services/transactionService';
import { useReceiptScanStore } from '@/store/receiptScanStore';
import { strings } from '@/strings';
import { formatCurrency, formatDate, formatMonthName } from '@/utils/formatters';
import { toReceiptPreview, toTransactionReceipt } from '@/utils/receipts';

const shared = strings.receipts;
const copy = shared.attachFailed;

/** The review was replaced by this screen, so going back to it opens it again with the reviewed details. */
const backToReview = () => router.replace(ROUTES.receipts.review);

/**
 * 05-09 · Receipt Not Attached: attaching to the existing record failed. The reviewed receipt is kept,
 * and Retry attaches it again to the same record; nothing ever adds a second expense.
 */
const ReceiptAttachFailedScreen: React.FC = () => {
  const { id } = useLocalSearchParams<{ id: string }>();
  const receipt = useReceiptScanStore((state) => state.receipt);
  const transaction = transactionService.getTransaction(id);
  const isMounted = useIsMounted();
  const [retrying, setRetrying] = useState(false);
  const [stillFailing, setStillFailing] = useState(false);
  useHardwareBack(backToReview);

  const preview = useMemo(() => (receipt ? toReceiptPreview(receipt) : null), [receipt]);

  const retry = useCallback(async () => {
    if (!receipt) return;
    setRetrying(true);
    setStillFailing(false);
    try {
      await receiptService.attachToTransaction(id, toTransactionReceipt(receipt));
      router.replace({ pathname: ROUTES.receipts.attached, params: { id } });
    } catch {
      if (isMounted()) setStillFailing(true);
    } finally {
      if (isMounted()) setRetrying(false);
    }
  }, [id, isMounted, receipt]);

  if (!transaction || !preview) return <Redirect href={ROUTES.receipts.scan} />;

  const { title, category, date, accountId } = transaction;
  const amount = formatCurrency(Math.abs(transaction.amount));
  const account = transactionService.getAccounts().find((candidate) => candidate.id === accountId);

  return (
    <ScreenLayout
      title={copy.title}
      onBack={backToReview}
      footer={
        <>
          <Button title={copy.retry} loading={retrying} onPress={retry} />
          <Button title={copy.backToReview} variant="outline" disabled={retrying} onPress={backToReview} />
        </>
      }
    >
      <StateSummary icon="file-warning" tone="error" heading={copy.heading} description={copy.description} />

      <ReceiptPreview {...preview} />

      <TransactionRecordCard
        transaction={{
          title: copy.recordTitle(title),
          meta: shared.recordMeta(strings.categories[category], formatDate(date)),
          amount,
          icon: CATEGORY_ICONS[category],
        }}
        details={[
          { label: shared.account, value: account?.shortLabel ?? strings.transactions.details.noAccount },
          { label: copy.attachment, value: copy.notSaved },
        ]}
      />

      <FeedbackBanner
        tone="error"
        title={copy.bannerTitle}
        message={copy.bannerMessage(
          title,
          amount,
          formatMonthName(date),
          formatCurrency(dashboardService.getSummary().totalExpense),
        )}
      />
      {stillFailing ? <FeedbackBanner tone="error" title={copy.stillFailing} /> : null}

      {isMockSource('receipts') ? (
        <AppText variant="body12" color={colors.text.secondary}>
          {copy.previewNote}
        </AppText>
      ) : null}
    </ScreenLayout>
  );
};

export default ReceiptAttachFailedScreen;
