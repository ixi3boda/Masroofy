import React, { memo, useMemo, useState } from 'react';
import { Redirect } from 'expo-router';
import Button from '@components/atoms/Button';
import Chip, { ChipProps } from '@components/atoms/Chip';
import IconTile from '@components/atoms/IconTile';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import TranscriptCard from '@components/molecules/TranscriptCard';
import DetailList from '@components/organisms/DetailList';
import ScreenLayout from '@components/templates/ScreenLayout';
import { CATEGORY_ICONS } from '@/constants/categories';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useIsMounted } from '@/hooks/useIsMounted';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { restartVoiceEntry as tryAgain } from '@/navigation/voice';
import { transactionService } from '@/services/transactionService';
import { voiceService } from '@/services/voiceService';
import { useVoiceEntryStore } from '@/store/voiceEntryStore';
import { strings } from '@/strings';
import { VoiceDraft } from '@/types/voice';
import { getErrorMessage } from '@/utils/errors';
import { formatCurrency, formatSignedCurrency } from '@/utils/formatters';
import { parseAmount } from '@/utils/validators';
import { VoiceDraftStatus, getVoiceDraftStatus } from '@/utils/voice';

const copy = strings.voice.reviewAll;

const openItem = (index: number) => router.push({ pathname: ROUTES.voice.review, params: { index: String(index) } });

const STATUS_CHIPS: Record<VoiceDraftStatus['kind'], Pick<ChipProps, 'label' | 'tone'>> = {
  incomplete: { label: copy.incomplete, tone: 'warning' },
  recorded: { label: copy.recorded, tone: 'info' },
  ready: { label: copy.ready, tone: 'success' },
};

const signedAmount = ({ type, amount }: VoiceDraft) => {
  const value = parseAmount(amount) ?? 0;
  return formatSignedCurrency(type === 'expense' ? -value : value);
};

/** One heard transaction. Memoized: editing one transaction redraws its own row only. */
const HeardRow = memo(function HeardRow({
  draft,
  index,
  status,
}: {
  draft: VoiceDraft;
  index: number;
  status: VoiceDraftStatus['kind'];
}) {
  const { type, title, category, date } = draft;
  return (
    <ListRow
      leading={<IconTile name={category ? CATEGORY_ICONS[category] : 'audio-lines'} />}
      title={title.trim() || copy.untitled[type]}
      subtitle={copy.meta(strings.transactions.types[type], category ? strings.categories[category] : copy.noCategory, date)}
      trailing={signedAmount(draft)}
      status={STATUS_CHIPS[status]}
      showChevron
      onPress={() => openItem(index)}
    />
  );
});

/**
 * 06-08 · Review Voice Entries: a recording that held several transactions ("I paid 100, got 200 and
 * spent another 500") lists each one with its type and amount. Tapping one opens its review; saving
 * adds every transaction at once, linking any already recorded instead of adding it twice (06-09).
 */
const VoiceReviewListScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.voice.entry);
  const isMounted = useIsMounted();
  const drafts = useVoiceEntryStore((state) => state.drafts);
  const transcript = useVoiceEntryStore((state) => state.transcript);
  const [attempted, setAttempted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  // Kept across attempts, so a save that stopped halfway still lists everything on 06-09.
  const [handled, setHandled] = useState<{ added: string[]; linked: string[] }>({ added: [], linked: [] });

  const today = transactionService.getToday();
  const statuses = useMemo(
    () => drafts.map((draft) => getVoiceDraftStatus(draft, transactionService.getTransactions(), today)),
    [drafts, today],
  );
  const totals = useMemo(() => {
    const sum = (type: VoiceDraft['type']) => {
      const ofType = drafts.filter((draft) => draft.type === type);
      return { count: ofType.length, amount: ofType.reduce((total, { amount }) => total + (parseAmount(amount) ?? 0), 0) };
    };
    return { expense: sum('expense'), income: sum('income') };
  }, [drafts]);

  if (!drafts.length) return <Redirect href={ROUTES.voice.entry} />;

  const incomplete = statuses.filter(({ kind }) => kind === 'incomplete').length;
  const recorded = statuses.some(({ kind }) => kind === 'recorded');

  const cancel = () => {
    useVoiceEntryStore.getState().clearEntry();
    goBack();
  };

  const save = async () => {
    setAttempted(true);
    if (incomplete) return;
    setSaving(true);
    setSaveError(null);
    const done = { added: [...handled.added], linked: [...handled.linked] };
    let saved = 0;
    try {
      for (const status of statuses) {
        if (status.kind === 'recorded') {
          await voiceService.linkToExisting(status.existing.id);
          done.linked.push(status.existing.id);
        } else if (status.kind === 'ready') {
          const transaction = await transactionService.createTransaction(status.input, 'voice');
          done.added.push(transaction.id);
        }
        saved += 1;
      }
      // The drafts stay until 06-09 has replaced this screen: it clears them.
      router.replace({
        pathname: ROUTES.voice.saved,
        params: { added: done.added.join(','), linked: done.linked.join(',') },
      });
    } catch (error) {
      // Only what is left is saved again: the transactions already handled leave the list.
      for (let index = 0; index < saved; index += 1) useVoiceEntryStore.getState().removeDraft(0);
      if (!isMounted()) return;
      setHandled(done);
      setSaveError(copy.saveFailedMessage(getErrorMessage(error)));
    } finally {
      if (isMounted()) setSaving(false);
    }
  };

  return (
    <ScreenLayout
      title={copy.title}
      onBack={cancel}
      footer={
        <>
          <Button title={copy.save(drafts.length)} loading={saving} onPress={save} />
          <Button title={copy.tryAgain} variant="outline" disabled={saving} onPress={tryAgain} />
          <Button title={copy.cancel} variant="outline" disabled={saving} onPress={cancel} />
        </>
      }
    >
      <Chip label={copy.chip(drafts.length)} />

      <TranscriptCard transcript={transcript} caption={copy.transcriptCaption} />

      <DividedCard title={copy.totalsTitle}>
        <DetailList
          details={[
            { label: copy.expenses(totals.expense.count), value: formatCurrency(totals.expense.amount) },
            { label: copy.income(totals.income.count), value: formatCurrency(totals.income.amount) },
          ]}
        />
      </DividedCard>

      <DividedCard title={copy.listTitle} subtitle={copy.listSubtitle}>
        {drafts.map((draft, index) => (
          // Position is the identity: the same words can be said twice in one recording.
          <HeardRow key={index} draft={draft} index={index} status={statuses[index].kind} />
        ))}
      </DividedCard>

      {saveError ? <FeedbackBanner tone="error" title={copy.saveFailed} message={saveError} /> : null}
      {incomplete ? (
        <FeedbackBanner
          tone={attempted ? 'error' : 'warning'}
          icon="circle-alert"
          title={copy.incompleteTitle(incomplete)}
          message={copy.incompleteMessage}
        />
      ) : null}
      {recorded ? <FeedbackBanner title={copy.recordedTitle} message={copy.recordedMessage} /> : null}
      {incomplete || recorded ? null : <FeedbackBanner title={copy.checkTitle} message={copy.checkMessage} />}
    </ScreenLayout>
  );
};

export default VoiceReviewListScreen;
