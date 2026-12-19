import React, { useCallback, useMemo, useState } from 'react';
import { DevSettings, Platform } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { spacing } from '@theme/index';
import Button from '@components/atoms/Button';
import IconButton from '@components/atoms/IconButton';
import { ActionChipProps } from '@components/molecules/ActionChip';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import { QuickActionTileProps } from '@components/molecules/QuickActionTile';
import StateSummary from '@components/molecules/StateSummary';
import ActionChipGroup from '@components/organisms/ActionChipGroup';
import BottomTabBar from '@components/organisms/BottomTabBar';
import BudgetProgressCard from '@components/organisms/BudgetProgressCard';
import IncomeExpenseChartCard from '@components/organisms/IncomeExpenseChartCard';
import QuickActionsGrid from '@components/organisms/QuickActionsGrid';
import RecentTransactions from '@components/organisms/RecentTransactions';
import StatCardRow from '@components/organisms/StatCardRow';
import ScreenLayout from '@components/templates/ScreenLayout';
import { CATEGORY_ICONS } from '@/constants/categories';
import { useSmsMessages } from '@/hooks/useSmsMessages';
import { ROUTES } from '@/navigation/routes';
import { featureHandler } from '@/navigation/featureGate';
import { router } from '@/navigation/router';
import { tabNavigator } from '@/navigation/tabs';
import { authService } from '@/services/authService';
import { dashboardService } from '@/services/dashboardService';
import { useSessionStore } from '@/store/sessionStore';
import { strings } from '@/strings';
import { getErrorMessage } from '@/utils/errors';
import { keepIfSame } from '@/utils/equality';
import { formatCurrency, formatDayMonth, formatSignedCurrency } from '@/utils/formatters';

const copy = strings.dashboard;

const openAdd = () => router.push(ROUTES.transactions.add);
const openTransactions = () => router.push(ROUTES.transactions.list);
const openSms = () => router.push(ROUTES.sms.messages);
const openVoice = () => router.push(ROUTES.voice.entry);
const openReceiptScan = featureHandler('receipts', () => router.push(ROUTES.receipts.scan));
const openDetails = (id: string) => router.push({ pathname: ROUTES.transactions.details, params: { id } });

const MORE_ACTIONS: ActionChipProps[] = [
  {
    label: copy.moreActions.savings,
    icon: 'piggy-bank',
    variant: 'brand',
    onPress: featureHandler('savings', () => router.push(ROUTES.savings.goals)),
  },
  { label: copy.moreActions.reminders, icon: 'bell', onPress: featureHandler('reminders') },
  {
    label: copy.moreActions.insights,
    icon: 'chart-column',
    onPress: featureHandler('insights', () => router.push(ROUTES.insights.overview)),
  },
  {
    label: copy.moreActions.budgets,
    icon: 'wallet',
    onPress: featureHandler('budgets', () => router.push(ROUTES.budgets.overview)),
  },
  {
    label: copy.moreActions.markets,
    icon: 'trending-up',
    onPress: featureHandler('markets', () => router.push(ROUTES.markets.overview)),
  },
  { label: copy.moreActions.accounts, icon: 'landmark', onPress: featureHandler('accounts') },
  {
    label: copy.moreActions.salarySetup,
    icon: 'salary',
    onPress: featureHandler('salary', () => router.push(ROUTES.salary.setup)),
  },
];

const profileButton = (
  <IconButton name="user" accessibilityLabel={strings.common.a11y.profile} onPress={featureHandler('profile')} />
);
const bottomBar = <BottomTabBar activeTab="home" onTabPress={tabNavigator('home')} onAddPress={openAdd} />;

/** The SMS tile shows a dot while bank messages are waiting for review. */
const quickActions = (hasNewSms: boolean): QuickActionTileProps[] => [
  { label: copy.quickActions.addTransaction, icon: 'plus', onPress: openAdd },
  { label: copy.quickActions.smsDetection, icon: 'sms', hasAlert: hasNewSms, onPress: openSms },
  { label: copy.quickActions.scanReceipt, icon: 'scan', onPress: openReceiptScan },
  { label: copy.quickActions.voiceEntry, icon: 'mic', onPress: openVoice },
];

/**
 * TEMPORARY, dev builds only (`__DEV__`): log out from Home for manual testing.
 * The app restarts afterwards, so no cached data of this user (accounts, summary) reaches the next one.
 * Remove once a real profile / log-out screen exists.
 */
const DevLogOutButton: React.FC = () => {
  const [busy, setBusy] = useState(false);
  const logOut = async () => {
    setBusy(true);
    await authService.logOut();
    useSessionStore.getState().signOut();
    if (Platform.OS === 'web') (globalThis as { location?: { reload(): void } }).location?.reload();
    else DevSettings.reload();
  };
  return <Button title={copy.devLogOut} variant="outline" loading={busy} onPress={logOut} />;
};

const DashboardScreen: React.FC = () => {
  const [summary, setSummary] = useState(dashboardService.getSummary);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  // Reload every time Home is shown: a screen pushed on top may have changed the numbers.
  useFocusEffect(
    useCallback(() => {
      let active = true;
      dashboardService.loadSummary().then(
        (next) => {
          if (!active) return;
          // Every focus reloads; an unchanged summary must not re-render the whole dashboard.
          setSummary(keepIfSame(next));
          setLoadError(null);
        },
        (error) => {
          if (active) setLoadError(getErrorMessage(error));
        }
      );
      return () => {
        active = false;
      };
      // `attempt` re-runs the load on Try again.
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [attempt])
  );

  const retry = useCallback(() => {
    setLoadError(null);
    setAttempt((count) => count + 1);
  }, []);

  const {
    periodLabel,
    totalSalary,
    totalExpense,
    budgetLimit,
    primaryAccount,
    cashBalance,
    currentBalance,
    recentTransactions,
  } = summary;
  // Loaded on focus too, so the dot follows reviews made in the SMS screens.
  const { messages: smsMessages } = useSmsMessages();
  const hasNewSms = smsMessages.some((message) => message.status === 'new');
  // Nothing loaded yet: only on the first visit with the dashboard on the real API. Until then the
  // data sections keep their shape with placeholders; the actions need no data and work at once.
  const loaded = periodLabel !== '';
  const loading = !loaded;

  // Memoized from data that keeps its identity while unchanged, so the memoized sections below skip re-renders.
  const salaryStats = useMemo(
    () => [
      { label: copy.totalSalary, value: formatCurrency(totalSalary), icon: 'wallet' as const, loading },
      {
        label: copy.totalExpense,
        value: formatCurrency(totalExpense),
        icon: 'wallet' as const,
        variant: 'brand' as const,
        loading,
      },
    ],
    [totalSalary, totalExpense, loading],
  );
  const balanceStats = useMemo(
    () => [
      { label: copy.currentBalance, value: formatCurrency(currentBalance), variant: 'brand' as const, loading },
      {
        label: primaryAccount.name,
        value: formatCurrency(primaryAccount.balance),
        caption: copy.cashBalance(formatCurrency(cashBalance)),
        loading,
      },
    ],
    [currentBalance, primaryAccount.name, primaryAccount.balance, cashBalance, loading],
  );
  const actions = useMemo(() => quickActions(hasNewSms), [hasNewSms]);
  const transactions = useMemo(
    () =>
      recentTransactions.map(({ id, title, category, date, amount }) => ({
        id,
        title,
        meta: `${strings.categories[category]} • ${formatDayMonth(date)}`,
        amount: formatSignedCurrency(amount),
        icon: CATEGORY_ICONS[category],
        onPress: () => openDetails(id),
      })),
    [recentTransactions],
  );

  return (
    <ScreenLayout
      title={copy.title}
      titleAlign="start"
      gap={spacing.xxl}
      headerRight={profileButton}
      bottomBar={bottomBar}
    >
      {loading && loadError ? (
        <>
          <StateSummary icon="wifi-off" tone="error" heading={copy.firstLoadFailed} description={loadError} />
          <Button title={copy.retry} onPress={retry} />
        </>
      ) : (
        <>
          {loadError ? <FeedbackBanner tone="error" title={copy.loadFailed} message={loadError} /> : null}
          <StatCardRow items={salaryStats} />
          <ActionChipGroup title={copy.moreActions.title} actions={MORE_ACTIONS} />
          <QuickActionsGrid title={copy.quickActions.title} actions={actions} />
          <StatCardRow items={balanceStats} />
          {loaded && budgetLimit > 0 ? (
            <BudgetProgressCard spent={totalExpense} limit={budgetLimit} periodLabel={periodLabel} />
          ) : null}
          <IncomeExpenseChartCard
            income={totalSalary}
            expense={totalExpense}
            periodLabel={periodLabel}
            loading={loading}
          />
          <RecentTransactions transactions={transactions} onViewAll={openTransactions} loading={loading} />
        </>
      )}
      {__DEV__ ? <DevLogOutButton /> : null}
    </ScreenLayout>
  );
};

export default DashboardScreen;
