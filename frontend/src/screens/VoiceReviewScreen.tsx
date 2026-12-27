import React, { useCallback, useMemo, useState } from 'react';
import { Redirect, useLocalSearchParams } from 'expo-router';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import Input from '@components/atoms/Input';
import SegmentedControl, { SegmentOption } from '@components/atoms/SegmentedControl';
import SelectField from '@components/atoms/SelectField';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import OptionCard from '@components/molecules/OptionCard';
import TranscriptCard from '@components/molecules/TranscriptCard';
import DatePickerField from '@components/organisms/DatePickerField';
import OptionList, { OptionListItem } from '@components/organisms/OptionList';
import ScreenLayout from '@components/templates/ScreenLayout';
import { CATEGORIES, CATEGORY_ICONS } from '@/constants/categories';
import { useAccountsLoad } from '@/hooks/useAccountsLoad';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { restartVoiceEntry as tryAgain } from '@/navigation/voice';
import { transactionService } from '@/services/transactionService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { TransactionCategory, TransactionType } from '@/types/transaction';
import { VoiceDraft } from '@/types/voice';
import { getErrorMessage } from '@/utils/errors';
import { formatCurrency, formatDate, formatMonthName, parseDate } from '@/utils/formatters';
import { findSameTransaction, parseTransactionDraft } from '@/utils/transactions';

const copy = strings.voice.review;

const TYPES: TransactionType[] = ['expense', 'income'];
const TYPE_OPTIONS: SegmentOption<TransactionType>[] = TYPES.map((type) => ({
  value: type,
  label: strings.transactions.types[type],
}));

const toCategoryOptions = (type: TransactionType): OptionListItem<TransactionCategory>[] =>
  CATEGORIES[type].map((category) => ({
    value: category,
    title: strings.categories[category],
    icon: CATEGORY_ICONS[category],
  }));
const CATEGORY_OPTIONS: Record<TransactionType, OptionListItem<TransactionCategory>[]> = {
  expense: toCategoryOptions('expense'),
  income: toCategoryOptions('income'),
};

type Picker = 'category' | 'account';


/** Which transaction of the recording is under review: the only one, or one of several (`?index=`). */
const VoiceReviewScreen: React.FC = () => {
  const { index } = useLocalSearchParams<{ index?: string }>();
  const drafts = useVoiceEntryStore((state) => state.drafts);

  if (index === undefined) {
    if (drafts.length > 1) return <Redirect href={ROUTES.voice.reviewAll} />;
    if (!drafts[0]) return <Redirect href={ROUTES.voice.entry} />;
    return <VoiceReviewForm initialDraft={drafts[0]} item={null} />;
  }
  const position = Number(index);
  const draft = drafts[position];
  if (!draft) return <Redirect href={ROUTES.voice.reviewAll} />;
  return <VoiceReviewForm key={position} initialDraft={draft} item={{ index: position, count: drafts.length }} />;
};

interface VoiceReviewFormProps {
  initialDraft: VoiceDraft;
  /** Set when the recording held several transactions: this form edits one of them for 06-08. */
  item: { index: number; count: number } | null;
}

/**
 * 06-04 · Review Voice Entry → 06-05 · Correct Voice Entry. Every detail heard is editable, the type
 * included. A save with a missing or invalid field switches to the correction state, which also asks
 * the user to tick that they verified the details.
 *
 * Alone, the transaction is saved from here: one already recorded opens 06-06 (link, no duplicate).
 * One of several is handed back to Review Voice Entries (06-08), which saves them all together.
 */
const VoiceReviewForm: React.FC<VoiceReviewFormProps> = ({ initialDraft, item }) => {
  const goBack = useGoBack(item ? ROUTES.voice.reviewAll : ROUTES.voice.entry);
  const isMounted = useIsMounted();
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
  const change = useCallback((changes: Partial<VoiceDraft>) => {
    setDraft((current) => ({ ...current, ...changes }));
    setSaveError(null);
  }, []);
  const changeType = useCallback(
    (type: TransactionType) =>
      setDraft((current) => ({
        ...current,
        type,
        // A category of the other type doesn't carry over: the user picks one that fits.
        category: current.category && CATEGORIES[type].includes(current.category) ? current.category : null,
      })),
    [],
  );
  const changeAmount = useCallback((amount: string) => change({ amount }), [change]);
  const changeMerchant = useCallback((title: string) => change({ title }), [change]);
  const changeDate = useCallback((date: string) => change({ date: formatDate(date) }), [change]);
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
  const toggleKeepSeparate = useCallback(() => setDraft((current) => ({ ...current, keepSeparate: !current.keepSeparate })), []);

  const cancel = useCallback(() => {
    useVoiceEntryStore.getState().clearEntry();
    goBack();
  }, [goBack]);
  const remove = useCallback(() => {
    if (!item) return;
    useVoiceEntryStore.getState().removeDraft(item.index);
    goBack();
  }, [goBack, item]);

  const parsed = useMemo(() => parseTransactionDraft(draft, draft.type, true, today), [draft, today]);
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
    if (item) {
      entry.updateDraft(item.index, draft);
      goBack();
      return;
    }
    entry.setTranscript(transcript.trim());
    entry.setDrafts([draft]);
    if (existing) {
      router.push({ pathname: ROUTES.voice.match, params: { id: existing.id } });
      return;
    }
    setSaving(true);
    try {
      const saved = await transactionService.createTransaction(parsed.input, 'voice');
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
  const account = accounts.find(({ id }) => id === draft.accountId);
  const saveTitle = item ? copy.done : correcting ? copy.reviewCorrections : draft.type === 'income' ? copy.saveIncome : copy.save;
  const title = item ? copy.itemTitle(item.index + 1, item.count) : correcting ? copy.correctTitle : copy.title;

  return (
    <ScreenLayout
      title={title}
      onBack={item ? goBack : cancel}
      footer={
        item ? (
          <>
            <Button title={saveTitle} onPress={submit} />
            <Button title={copy.remove} variant="outline" onPress={remove} />
            <Button title={copy.cancel} variant="outline" onPress={goBack} />
          </>
        ) : correcting ? (
          <>
            <Button title={saveTitle} loading={saving} onPress={submit} />
            <Button title={copy.tryAgain} variant="outline" onPress={tryAgain} />
            <Button title={copy.cancel} variant="outline" onPress={cancel} />
          </>
        ) : (
          <>
            <Button title={saveTitle} loading={saving} onPress={submit} />
            <Button title={copy.cancel} variant="outline" onPress={cancel} />
            <Button title={copy.tryAgain} variant="outline" onPress={tryAgain} />
          </>
        )
      }
    >
      <Chip label={correcting ? copy.correctChip : copy.chip} />

      <TranscriptCard
        transcript={transcript}
        onChangeTranscript={correcting && !item ? setTranscript : undefined}
        caption={item ? copy.itemCaption : correcting ? copy.correctCaption : copy.transcriptCaption}
      />

      <AppText variant="label12" color={colors.text.secondary}>
        {copy.type}
      </AppText>
      <SegmentedControl options={TYPE_OPTIONS} value={draft.type} onChange={changeType} scrollable />

      <Input
        label={label(copy.amount)}
        value={draft.amount}
        onChangeText={changeAmount}
        keyboardType="decimal-pad"
        hasError={!!errors.amount}
        errorMessage={errors.amount}
      />
      <Input
        label={draft.type === 'income' ? copy.source : copy.merchant}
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
        <OptionList options={CATEGORY_OPTIONS[draft.type]} value={draft.category} onChange={chooseCategory} />
      ) : null}
      <DatePickerField
        label={label(copy.date(draft.date === formatDate(today)))}
        value={parseDate(draft.date)}
        onChange={changeDate}
        today={today}
        max={today}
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

      {correcting && ('errors' in parsed || !verified) ? (
        <FeedbackBanner tone="error" icon="circle-alert" title={copy.errorTitle} message={copy.errorMessage} />
      ) : null}
      {correcting ? (
        <OptionCard
          kind="checkbox"
          title={copy.verifyTitle}
          description={verified ? copy.verifyDone : copy.verifyIdle}
          selected={verified}
          onPress={toggleVerified}
        />
      ) : null}
      {existing && (correcting || item) ? (
        <FeedbackBanner
          title={copy.existingTitle}
          message={copy.existingMessage(
            existing.title,
            formatCurrency(Math.abs(existing.amount)),
            formatMonthName(existing.date),
            copy.totals[draft.type],
          )}
        />
      ) : null}
      {existing && item ? (
        <OptionCard
          kind="checkbox"
          title={copy.keepSeparateTitle}
          description={copy.keepSeparateDescription}
          selected={draft.keepSeparate}
          onPress={toggleKeepSeparate}
        />
      ) : null}
      {correcting ? null : <FeedbackBanner title={copy.checkTitle} message={copy.checkMessage} />}
    </ScreenLayout>
  );
};

export default VoiceReviewScreen;
