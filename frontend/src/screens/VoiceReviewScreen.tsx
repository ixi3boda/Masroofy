import React, { useCallback, useMemo, useState } from 'react';
import { Redirect } from 'expo-router';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import Input from '@components/atoms/Input';
import SelectField from '@components/atoms/SelectField';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import OptionCard from '@components/molecules/OptionCard';
import TranscriptCard from '@components/molecules/TranscriptCard';
import OptionList, { OptionListItem } from '@components/organisms/OptionList';
import ScreenLayout from '@components/templates/ScreenLayout';
import { CATEGORIES, CATEGORY_ICONS } from '@/constants/categories';
import { useAccountsLoad } from '@/hooks/useAccountsLoad';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { transactionService } from '@/services/transactionService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { TransactionCategory, TransactionDraft } from '@/types/transaction';
import { getErrorMessage } from '@/utils/errors';
import { formatCurrency, formatDate, formatMonthName } from '@/utils/formatters';
import { findSameTransaction, parseTransactionDraft } from '@/utils/transactions';

const copy = strings.voice.review;

const CATEGORY_OPTIONS: OptionListItem<TransactionCategory>[] = CATEGORIES.expense.map((category) => ({
  value: category,
  title: strings.categories[category],
  icon: CATEGORY_ICONS[category],
}));

type Picker = 'category' | 'account';

const tryAgain = () => router.replace(ROUTES.voice.capture);

/** The form handed over from Interpreting Voice; a deep link without one starts over. */
const VoiceReviewScreen: React.FC = () => {
  const draft = useVoiceEntryStore((state) => state.draft);
  if (!draft) return <Redirect href={ROUTES.voice.entry} />;
  return <VoiceReviewForm initialDraft={draft} />;
};

/**
 * 06-04 · Review Voice Entry → 06-05 · Correct Voice Entry. Every detail heard is editable. A save
 * with a missing or invalid field switches to the correction state, which also asks the user to
 * tick that they verified the details. A reviewed expense that is already recorded opens 06-06
 * (link, no duplicate); anything else is saved as a new expense.
 */
const VoiceReviewForm: React.FC<{ initialDraft: TransactionDraft }> = ({ initialDraft }) => {
  const goBack = useGoBack(ROUTES.voice.entry);
  const isMounted = useIsMounted();
  const language = useVoiceEntryStore((state) => state.language);
  const [transcript, setTranscript] = useState(() => useVoiceEntryStore.getState().transcript);
  const [draft, setDraft] = useState(initialDraft);
  const [correcting, setCorrecting] = useState(false);
  const [verified, setVerified] = useState(false);
  const [openPicker, setOpenPicker] = useState<Picker | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  useAccountsLoad();

  const today = transactionService.getToday();
  const accounts = transactionService.getAccounts();
  const accountOptions = useMemo(() => accounts.map(({ id, label }) => ({ value: id, title: label })), [accounts]);

  // One stable handler per field: typing re-renders that field only.
  const change = useCallback((changes: Partial<TransactionDraft>) => {
    setDraft((current) => ({ ...current, ...changes }));
    setSaveError(null);
  }, []);
  const changeAmount = useCallback((amount: string) => change({ amount }), [change]);
  const changeMerchant = useCallback((title: string) => change({ title }), [change]);
  const changeDate = useCallback((date: string) => change({ date }), [change]);
  const toggleCategories = useCallback(() => setOpenPicker((open) => (open === 'category' ? null : 'category')), []);
  const toggleAccounts = useCallback(() => setOpenPicker((open) => (open === 'account' ? null : 'account')), []);
  const chooseCategory = useCallback(
    (category: TransactionCategory) => {
      change({ category });
      setOpenPicker(null);
    },
    [change],
  );
  const chooseAccount = useCallback(
    (accountId: string) => {
      change({ accountId });
      setOpenPicker(null);
    },
    [change],
  );
  const toggleVerified = useCallback(() => setVerified((value) => !value), []);

  const cancel = useCallback(() => {
    useVoiceEntryStore.getState().clearEntry();
    goBack();
  }, [goBack]);

  const parsed = useMemo(() => parseTransactionDraft(draft, 'expense', true, today), [draft, today]);
  const errors = correcting && 'errors' in parsed ? parsed.errors : {};
  const existing = useMemo(
    () => ('input' in parsed ? findSameTransaction(transactionService.getTransactions(), parsed.input) : undefined),
    [parsed],
  );

  const submit = async () => {
    if ('errors' in parsed || (correcting && !verified)) {
      setCorrecting(true);
      return;
    }
    const entry = useVoiceEntryStore.getState();
    entry.setTranscript(transcript.trim());
    entry.setDraft(draft);
    if (existing) {
      router.push({ pathname: ROUTES.voice.match, params: { id: existing.id } });
      return;
    }
    setSaving(true);
    try {
      const saved = await transactionService.createTransaction(parsed.input);
      entry.clearEntry();
      // Replace, not push: once saved, back never returns to the filled-in review.
      if (isMounted()) router.replace({ pathname: ROUTES.transactions.saved, params: { id: saved.id } });
    } catch (error) {
      if (isMounted()) setSaveError(getErrorMessage(error));
    } finally {
      if (isMounted()) setSaving(false);
    }
  };

  const label = (text: string) => (correcting ? copy.required(text) : text);
  const languageName = strings.voice.languages[language];
  const account = accounts.find(({ id }) => id === draft.accountId);

  return (
    <ScreenLayout
      title={correcting ? copy.correctTitle : copy.title}
      onBack={cancel}
      footer={
        correcting ? (
          <>
            <Button title={copy.reviewCorrections} loading={saving} onPress={submit} />
            <Button title={copy.tryAgain} variant="outline" onPress={tryAgain} />
            <Button title={copy.cancel} variant="outline" onPress={cancel} />
          </>
        ) : (
          <>
            <Button title={copy.save} loading={saving} onPress={submit} />
            <Button title={copy.cancel} variant="outline" onPress={cancel} />
            <Button title={copy.tryAgain} variant="outline" onPress={tryAgain} />
          </>
        )
      }
    >
      <Chip label={correcting ? copy.correctChip(languageName) : copy.chip(languageName)} />

      <TranscriptCard
        transcript={transcript}
        onChangeTranscript={correcting ? setTranscript : undefined}
        caption={correcting ? copy.correctCaption : copy.transcriptCaption}
      />

      <Input
        label={label(copy.amount)}
        value={draft.amount}
        onChangeText={changeAmount}
        keyboardType="decimal-pad"
        hasError={!!errors.amount}
        errorMessage={errors.amount}
      />
      <Input
        label={copy.merchant}
        value={draft.title}
        onChangeText={changeMerchant}
        hasError={!!errors.title}
        errorMessage={errors.title}
      />
      <SelectField
        label={label(copy.category)}
        value={draft.category ? strings.categories[draft.category] : undefined}
        placeholder={copy.categoryPlaceholder}
        onPress={toggleCategories}
        hasError={!!errors.category}
      />
      {openPicker === 'category' ? (
        <OptionList options={CATEGORY_OPTIONS} value={draft.category} onChange={chooseCategory} />
      ) : null}
      <Input
        label={label(copy.date(draft.date === formatDate(today)))}
        placeholder={copy.datePlaceholder}
        value={draft.date}
        onChangeText={changeDate}
        hasError={!!errors.date}
        errorMessage={errors.date}
      />
      <SelectField
        label={label(copy.account)}
        value={account?.label}
        placeholder={copy.accountPlaceholder}
        onPress={toggleAccounts}
        hasError={!!errors.accountId}
      />
      {openPicker === 'account' ? (
        <OptionList options={accountOptions} value={draft.accountId} onChange={chooseAccount} />
      ) : null}

      {saveError ? <FeedbackBanner tone="error" title={saveError} /> : null}

      {correcting ? (
        <>
          {'errors' in parsed || !verified ? (
            <FeedbackBanner tone="error" icon="circle-alert" title={copy.errorTitle} message={copy.errorMessage} />
          ) : null}
          <OptionCard
            kind="checkbox"
            title={copy.verifyTitle}
            description={verified ? copy.verifyDone : copy.verifyIdle}
            selected={verified}
            onPress={toggleVerified}
          />
          {existing ? (
            <FeedbackBanner
              title={copy.existingTitle}
              message={copy.existingMessage(
                existing.title,
                formatCurrency(Math.abs(existing.amount)),
                formatMonthName(existing.date),
              )}
            />
          ) : null}
        </>
      ) : (
        <FeedbackBanner title={copy.checkTitle} message={copy.checkMessage} />
      )}
    </ScreenLayout>
  );
};

export default VoiceReviewScreen;
