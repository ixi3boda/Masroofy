import React, { useState } from 'react';
import { Redirect, useLocalSearchParams } from 'expo-router';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import StateSummary from '@components/molecules/StateSummary';
import TransactionRecordCard from '@components/organisms/TransactionRecordCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { CATEGORY_ICONS } from '@/constants/categories';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useDashboardSummary } from '@/hooks/useDashboardSummary';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { transactionService } from '@/services/transactionService';
import { voiceService } from '@/services/voiceService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { getErrorMessage } from '@/utils/errors';
import { formatCurrency, formatDate, formatDayMonth, formatExactCurrency, formatMonthName } from '@/utils/formatters';
import { parseTransactionDraft } from '@/utils/transactions';

const copy = strings.voice.match;

const finish = () => {
  useVoiceEntryStore.getState().clearEntry();
  router.dismissTo(ROUTES.app.home);
};

/**
 * 06-06 · Voice Entry Confirmed: the reviewed entry is an expense already recorded. Linking keeps
 * spending as it is; the user may still save it as a second, separate expense.
 */
const VoiceMatchScreen: React.FC = () => {
  const { id } = useLocalSearchParams<{ id: string }>();
  const goBack = useGoBack(ROUTES.voice.review);
  const isMounted = useIsMounted();
  const summary = useDashboardSummary();
  const draft = useVoiceEntryStore((state) => state.drafts[0]);
  const transcript = useVoiceEntryStore((state) => state.transcript);
  const [pending, setPending] = useState<'link' | 'save' | null>(null);
  const [error, setError] = useState<string | null>(null);

  const existing = transactionService.getTransaction(id);
  const today = transactionService.getToday();
  const parsed = draft ? parseTransactionDraft(draft, draft.type, true, today) : null;
  if (!existing || !parsed || !('input' in parsed)) return <Redirect href={ROUTES.voice.entry} />;
  const { input } = parsed;

  const run = async (action: 'link' | 'save') => {
    setPending(action);
    setError(null);
    try {
      if (action === 'link') {
        await voiceService.linkToExisting(existing.id);
        finish();
      } else {
        const saved = await transactionService.createTransaction(input, 'voice');
        useVoiceEntryStore.getState().clearEntry();
        router.replace({ pathname: ROUTES.transactions.saved, params: { id: saved.id } });
      }
    } catch (failure) {
      if (isMounted()) setError(getErrorMessage(failure));
    } finally {
      if (isMounted()) setPending(null);
    }
  };

  const month = formatMonthName(existing.date);
  const amount = formatCurrency(Math.abs(existing.amount));
  const account = transactionService.getAccounts().find((candidate) => candidate.id === existing.accountId);

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button
            title={copy.link}
            loading={pending === 'link'}
            disabled={pending !== null}
            onPress={() => run('link')}
          />
          <Button
            title={copy.saveNew}
            variant="outline"
            loading={pending === 'save'}
            disabled={pending !== null}
            onPress={() => run('save')}
          />
          <Button title={copy.discard} variant="outline" disabled={pending !== null} onPress={finish} />
        </>
      }
    >
      <StateSummary icon="link" heading={copy.heading(existing.title)} description={copy.description(existing.title, month)} />

      <Chip label={copy.chip} tone="success" />

      <TransactionRecordCard
        header={
          <FeedbackBanner
            tone="warning"
            title={copy.warningTitle(month)}
            message={copy.warningMessage(
              existing.title,
              formatExactCurrency(Math.abs(existing.amount)),
              formatDayMonth(existing.date),
            )}
          />
        }
        transaction={{
          title: existing.title,
          meta: copy.recordMeta(strings.categories[existing.category], formatDate(existing.date)),
          amount,
          icon: CATEGORY_ICONS[existing.category],
        }}
        details={[
          { label: copy.account, value: account?.shortLabel ?? strings.transactions.details.noAccount },
          { label: copy.status, value: copy.existingRecord },
        ]}
        footnote={transcript ? copy.transcript(transcript) : undefined}
      />

      {summary ? (
        <FeedbackBanner
          tone="success"
          title={copy.outcomeTitle}
          message={copy.outcomeMessage(
            month,
            formatCurrency(summary.totalExpense),
            formatCurrency(summary.currentBalance),
            amount,
          )}
        />
      ) : null}

      {error ? <FeedbackBanner tone="error" title={error} /> : null}

      {isMockSource('voice') ? (
        <AppText variant="body12" color={colors.text.secondary}>
          {copy.previewNote}
        </AppText>
      ) : null}
    </ScreenLayout>
  );
};

export default VoiceMatchScreen;
