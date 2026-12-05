import React, { memo, useMemo } from 'react';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Card from '@components/atoms/Card';
import Chip from '@components/atoms/Chip';
import SegmentedControl from '@components/atoms/SegmentedControl';
import TabPanel from '@components/atoms/TabPanel';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import InlineLoader from '@components/molecules/InlineLoader';
import SectionHeader from '@components/molecules/SectionHeader';
import StateSummary from '@components/molecules/StateSummary';
import BankMessageCard from '@components/organisms/BankMessageCard';
import BottomTabBar, { TabKey } from '@components/organisms/BottomTabBar';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useSmsMessages } from '@/hooks/useSmsMessages';
import { useTabParam } from '@/hooks/useTabParam';
import { ROUTES, SMS_REVIEW_ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { dashboardService } from '@/services/dashboardService';
import { transactionService } from '@/services/transactionService';
import { strings } from '@/strings';
import { BankMessage } from '@/types/sms';
import { formatCurrency, formatDateTime, formatMonthName } from '@/utils/formatters';
import { reviewTypeOf } from '@/utils/sms';

const TAB_ORDER = ['new', 'reviewed'] as const;

const copy = strings.sms.messages;

const openImport = () => router.push(ROUTES.sms.import);
/** Its details were extracted on import, so the message opens its review directly. */
const openReview = (message: BankMessage) =>
  router.push({ pathname: SMS_REVIEW_ROUTES[reviewTypeOf(message)], params: { id: message.id } });
const openAdd = () => router.push(ROUTES.transactions.add);
const openTransaction = (id: string) => router.push({ pathname: ROUTES.transactions.details, params: { id } });
const goHome = () => router.dismissTo(ROUTES.app.home);
const openTab = (key: TabKey) => {
  if (key === 'home') goHome();
};

/** "NBE", "NBE and Banque Misr", "CIB, NBE and Banque Misr" */
const joinNames = (names: string[]) =>
  names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}` : names.join('');

/** Status chip and hint for a message still waiting in the "Still new" list. */
const pendingSummary = (message: BankMessage) => {
  if (message.kind === 'withdrawal') return { label: copy.statusWithdrawal, meta: copy.metaWithdrawal };
  if (message.match) return { label: copy.statusMatch, meta: copy.metaMatch(message.match.merchant) };
  return { label: copy.statusUnmatched, meta: copy.metaUnmatched(message.merchant ?? message.bank) };
};

interface TabProps {
  newMessages: BankMessage[];
  reviewedMessages: BankMessage[];
}

/** 04-02: every message still waiting for review. Memoized: the `?tab=` sync after a switch doesn't redraw the list. */
const NewTab = memo(function NewTab({ newMessages }: TabProps) {
  // Each bank once: "CIB and NBE", not "CIB, NBE and CIB".
  const unmatchedBanks = [...new Set(newMessages.filter((message) => !message.match).map((message) => message.bank))];

  return (
    <>
      <FeedbackBanner icon="shield-check" title={copy.guidanceTitle} message={copy.guidanceMessage} />
      <AppText variant="body12" color={colors.text.secondary}>
        {copy.listCaption}
      </AppText>
      {newMessages.length === 0 ? (
        <Card>
          <StateSummary size="compact" icon="sms" heading={copy.emptyNewTitle} description={copy.emptyNewMessage} />
        </Card>
      ) : null}
      {newMessages.map((message) => (
        <BankMessageCard
          key={message.id}
          bank={message.bank}
          receivedAt={formatDateTime(message.receivedAt)}
          amount={formatCurrency(message.amount)}
          body={message.body}
          notice={
            message.match ? (
              <FeedbackBanner
                tone="warning"
                icon="copy-check"
                title={copy.duplicateTitle}
                message={copy.duplicateMessage(message.match.merchant)}
              />
            ) : null
          }
          status={{ label: copy.newChip, tone: 'info' }}
          actionLabel={copy.reviewMessage}
          onAction={() => openReview(message)}
        />
      ))}
      {unmatchedBanks.length > 0 ? (
        <AppText variant="body12" color={colors.text.secondary}>
          {copy.newFootnote(joinNames(unmatchedBanks))}
        </AppText>
      ) : null}
    </>
  );
});

/** 04-09: what was already linked, then the messages that are still new. Memoized like `NewTab`. */
const ReviewedTab = memo(function ReviewedTab({ newMessages, reviewedMessages }: TabProps) {
  const { totalExpense, primaryAccount, cashBalance } = dashboardService.getSummary();
  const latest = reviewedMessages[0];

  return (
    <>
      {latest?.match ? (
        <FeedbackBanner
          tone="success"
          title={copy.reviewedTitle(latest.bank)}
          message={copy.reviewedMessage(latest.match.merchant)}
        />
      ) : null}
      {reviewedMessages.length === 0 ? (
        <Card>
          <StateSummary
            size="compact"
            icon="circle-check"
            heading={copy.emptyReviewedTitle}
            description={copy.emptyReviewedMessage}
          />
        </Card>
      ) : null}
      {reviewedMessages.map(({ id, bank, merchant, match, receivedAt, amount, body }) => {
        // Linked to an existing record (the match path), or reviewed on the backend without one.
        const shownMerchant = match?.merchant ?? merchant;
        return (
          <Card key={id}>
            <Chip label={match ? copy.reviewedChip : copy.reviewedSavedChip} tone="success" />
            <ListRow
              title={shownMerchant ? copy.reviewedRowTitle(bank, shownMerchant) : bank}
              subtitle={formatDateTime(receivedAt)}
              trailing={formatCurrency(amount)}
            />
            <AppText variant="body14" color={colors.text.secondary}>
              {body}
            </AppText>
            {match ? (
              <AppText variant="body12" color={colors.text.secondary}>
                {copy.reviewedMeta(strings.categories[match.category], match.account.shortLabel)}
              </AppText>
            ) : null}
            {match && transactionService.getTransaction(match.transactionId) ? (
              <Button
                title={copy.viewTransaction}
                variant="outline"
                onPress={() => openTransaction(match.transactionId)}
              />
            ) : null}
          </Card>
        );
      })}
      {newMessages.length > 0 ? (
        <>
          <SectionHeader title={copy.stillNew(newMessages.length)} />
          <DividedCard>
            {newMessages.map((message) => {
              const { label, meta } = pendingSummary(message);
              return (
                <ListRow
                  key={message.id}
                  title={message.bank}
                  subtitle={formatDateTime(message.receivedAt)}
                  trailing={formatCurrency(message.amount)}
                  status={{ label, tone: 'info' }}
                  meta={meta}
                  onPress={() => openReview(message)}
                />
              );
            })}
          </DividedCard>
          <AppText variant="body12" color={colors.text.secondary}>
            {copy.reviewedFootnote(
              formatMonthName(newMessages[0].receivedAt),
              formatCurrency(totalExpense),
              formatCurrency(primaryAccount.balance + cashBalance),
            )}
          </AppText>
        </>
      ) : null}
    </>
  );
});

/**
 * 04-02 / 04-09 · Bank Messages: imported SMS split into "New" and "Reviewed".
 * The tabs stay pinned under the header; switching slides the list in from the chosen tab's side.
 */
const SmsMessagesScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.app.home);
  const [tab, changeTab] = useTabParam(TAB_ORDER);
  // Statuses change on the review screens; loaded again whenever the list is shown again.
  const { messages, status, error, retry } = useSmsMessages();

  // `messages` keeps its identity until a review changes it, so a tab switch recomputes nothing.
  const tabProps = useMemo(
    () => ({
      newMessages: messages.filter((message) => message.status === 'new'),
      // Most recently linked first, so the banner names the message just reviewed.
      reviewedMessages: messages
        .filter((message) => message.status === 'reviewed')
        .sort((a, b) => (b.reviewedAt ?? '').localeCompare(a.reviewedAt ?? '')),
    }),
    [messages],
  );
  const { newMessages, reviewedMessages } = tabProps;
  const tabOptions = useMemo(
    () => [
      { value: 'new' as const, label: copy.tabNew(newMessages.length) },
      { value: 'reviewed' as const, label: copy.tabReviewed(reviewedMessages.length) },
    ],
    [newMessages.length, reviewedMessages.length],
  );

  // Same header, tabs, footer and tab bar on both tabs: only the list in between changes.
  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      toolbar={<SegmentedControl options={tabOptions} value={tab} onChange={changeTab} />}
      scrollKey={tab}
      footer={<Button title={copy.importButton} onPress={openImport} />}
      bottomBar={<BottomTabBar activeTab="home" onAddPress={openAdd} onTabPress={openTab} />}
    >
      {error ? (
        <>
          <FeedbackBanner tone="error" title={copy.loadFailed} message={error} />
          <Button title={copy.retry} variant="outline" onPress={retry} />
        </>
      ) : null}
      {status === 'ready' ? (
        <TabPanel index={TAB_ORDER.indexOf(tab)}>
          {tab === 'new' ? <NewTab {...tabProps} /> : <ReviewedTab {...tabProps} />}
        </TabPanel>
      ) : status === 'loading' ? (
        <InlineLoader label={copy.loading} />
      ) : null}
    </ScreenLayout>
  );
};

export default SmsMessagesScreen;
