import React, { useMemo } from 'react';
import { Redirect } from 'expo-router';
import Chip, { ChipProps } from '@components/atoms/Chip';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import PageIntro from '@components/molecules/PageIntro';
import BottomTabBar from '@components/organisms/BottomTabBar';
import DetailList from '@components/organisms/DetailList';
import GroupedBarChartCard, { BarSeries } from '@components/organisms/GroupedBarChartCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useServiceData } from '@/hooks/useServiceData';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { tabNavigator } from '@/navigation/tabs';
import { insightsService } from '@/services/insightsService';
import { strings } from '@/strings';
import { MonthlySpending } from '@/types/insights';
import { formatCurrency, formatMonthName, formatMonthYear, formatPercent, formatShortMonth } from '@/utils/formatters';

const copy = strings.insights.compare;

const SERIES: BarSeries[] = [
  { label: copy.income, tone: 'primary' },
  { label: copy.expenses, tone: 'accent' },
];

const bottomBar = (
  <BottomTabBar onTabPress={tabNavigator()} onAddPress={() => router.push(ROUTES.transactions.add)} />
);

const netSavings = ({ income, expenses }: MonthlySpending) => income - expenses;
const shareOf = (part: number, whole: number) => formatPercent(whole ? Math.abs(part / whole) : 0);

/** "Income stayed steady while spending fell by EGP 1,550. Net savings are …" */
const explanation = (previous: MonthlySpending, current: MonthlySpending) => {
  const incomeChange = current.income - previous.income;
  const spendingChange = current.expenses - previous.expenses;
  const income =
    incomeChange === 0
      ? copy.incomeSteady
      : incomeChange > 0
        ? copy.incomeUp(formatCurrency(incomeChange))
        : copy.incomeDown(formatCurrency(-incomeChange));
  const spending =
    spendingChange === 0
      ? copy.spendingSame
      : spendingChange < 0
        ? copy.spendingFell(formatCurrency(-spendingChange))
        : copy.spendingRose(formatCurrency(spendingChange));
  return income + spending + copy.netNote;
};

/** One month's income, expenses and what was left, as in the chart. */
const MonthSummary: React.FC<{ month: MonthlySpending; chip?: Pick<ChipProps, 'label' | 'tone'> }> = ({ month, chip }) => (
  <DividedCard title={formatMonthYear(month.month)} action={chip ? <Chip {...chip} /> : undefined}>
    <DetailList
      details={[
        { label: copy.income, value: formatCurrency(month.income) },
        { label: copy.expenses, value: formatCurrency(month.expenses) },
      ]}
    />
    <ListRow title={copy.netSavings} trailing={formatCurrency(netSavings(month))} />
  </DividedCard>
);

/** 08-02 · Monthly Comparison: the last two months side by side on one scale. */
const MonthlyComparisonScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.insights.overview);
  const months = useServiceData(insightsService.getMonths);
  const [previous, current] = months.slice(-2);

  const groups = useMemo(
    () =>
      months.slice(-2).map((month) => ({
        label: `${formatShortMonth(month.month)} ${month.month.slice(0, 4)}`,
        values: [month.income, month.expenses],
      })),
    [months],
  );

  if (!previous || !current) return <Redirect href={ROUTES.insights.overview} />;

  const name = formatMonthName(current.month);
  const savingsChange = netSavings(current) - netSavings(previous);
  const savingsPercent = shareOf(savingsChange, netSavings(previous));
  const expensesChange = current.expenses - previous.expenses;
  const expensesPercent = shareOf(expensesChange, previous.expenses);
  const peak = Math.max(...groups.flatMap(({ values }) => values));

  return (
    <ScreenLayout title={copy.title} onBack={goBack} bottomBar={bottomBar}>
      <PageIntro
        size="page"
        heading={savingsChange >= 0 ? copy.stronger(name) : copy.tighter(name)}
        description={copy.subtitle(formatMonthYear(previous.month), formatMonthYear(current.month))}
      />

      <GroupedBarChartCard
        title={copy.chartTitle}
        subtitle={copy.chartSubtitle(formatCurrency(peak))}
        series={SERIES}
        groups={groups}
      />

      <MonthSummary month={previous} />
      <MonthSummary
        month={current}
        chip={
          savingsChange >= 0
            ? { label: copy.savingsUp(formatCurrency(savingsChange), savingsPercent), tone: 'success' }
            : { label: copy.savingsDown(formatCurrency(-savingsChange), savingsPercent), tone: 'warning' }
        }
      />

      <FeedbackBanner
        tone={expensesChange > 0 ? 'warning' : 'success'}
        icon={expensesChange > 0 ? 'trending-up' : 'trending-down'}
        title={
          expensesChange === 0
            ? copy.expensesSame
            : expensesChange < 0
              ? copy.expensesDown(expensesPercent)
              : copy.expensesUp(expensesPercent)
        }
        message={explanation(previous, current)}
      />
    </ScreenLayout>
  );
};

export default MonthlyComparisonScreen;
