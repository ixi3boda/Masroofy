import React, { memo, useMemo } from 'react';
import Button from '@components/atoms/Button';
import Card from '@components/atoms/Card';
import { ChipProps } from '@components/atoms/Chip';
import SegmentedControl from '@components/atoms/SegmentedControl';
import TabPanel from '@components/atoms/TabPanel';
import AmountSummaryCard from '@components/molecules/AmountSummaryCard';
import FeedbackBanner, { FeedbackBannerProps } from '@components/molecules/FeedbackBanner';
import StateSummary from '@components/molecules/StateSummary';
import BottomTabBar from '@components/organisms/BottomTabBar';
import SpendingBreakdownCard from '@components/organisms/SpendingBreakdownCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { FIXED_COST_CATEGORIES } from '@/constants/categories';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useServiceData } from '@/hooks/useServiceData';
import { useTabParam } from '@/hooks/useTabParam';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { tabNavigator } from '@/navigation/tabs';
import { dashboardService } from '@/services/dashboardService';
import { insightsService } from '@/services/insightsService';
import { strings } from '@/strings';
import { MonthlySpending } from '@/types/insights';
import { formatCurrency, formatMonthName, formatMonthYear, formatNumber, formatPercent } from '@/utils/formatters';

const copy = strings.insights.overview;

const openCompare = () => router.push(ROUTES.insights.compare);
const bottomBar = (
  <BottomTabBar onTabPress={tabNavigator()} onAddPress={() => router.push(ROUTES.transactions.add)} />
);

/** Trend chip and caption under the total, against the month before. */
const comparison = (month: MonthlySpending, previous?: MonthlySpending) => {
  if (!previous) return { caption: copy.firstMonth };
  const name = formatMonthName(previous.month);
  const difference = month.expenses - previous.expenses;
  const percent = formatPercent(previous.expenses ? Math.abs(difference) / previous.expenses : 0);
  const previousTotal = formatCurrency(previous.expenses);
  const amount = formatCurrency(Math.abs(difference));

  if (difference < 0) {
    const status: ChipProps = { label: copy.lessThan(percent, name), tone: 'success', icon: 'trending-down' };
    return { status, caption: copy.lower(name, previousTotal, amount) };
  }
  if (difference > 0) {
    const status: ChipProps = { label: copy.moreThan(percent, name), tone: 'warning', icon: 'trending-up' };
    return { status, caption: copy.higher(name, previousTotal, amount) };
  }
  const status: ChipProps = { label: copy.sameAs(name), tone: 'info' };
  return { status, caption: copy.sameCaption(name, previousTotal) };
};

/** The month's takeaway; the current month also names the flexible cost to watch for the rest of its budget. */
const takeaway = (month: MonthlySpending, previous: MonthlySpending | undefined, remaining: number | null): FeedbackBannerProps => {
  const largest = month.categories[0];
  if (!previous) {
    return { title: copy.firstTitle, message: largest ? copy.firstMessage(strings.categories[largest.category]) : undefined };
  }
  const name = formatMonthName(previous.month);
  const difference = month.expenses - previous.expenses;
  const toWatch = month.categories.find(({ category }) => !FIXED_COST_CATEGORIES.includes(category));
  const watch =
    remaining !== null && remaining > 0 && toWatch
      ? copy.watch(strings.categories[toWatch.category], formatCurrency(remaining))
      : '';

  if (difference < 0) {
    return {
      tone: 'success',
      icon: 'trending-down',
      title: copy.lessTitle,
      message: copy.lessMessage(formatCurrency(-difference), name) + watch,
    };
  }
  if (difference > 0) {
    return {
      tone: 'warning',
      icon: 'trending-up',
      title: copy.moreTitle,
      message: copy.moreMessage(formatCurrency(difference), name) + watch,
    };
  }
  return { title: copy.sameTitle, message: copy.sameMessage(name) + watch };
};

interface MonthReportProps {
  month: MonthlySpending;
  previous?: MonthlySpending;
  /** What is left of the monthly budget; `null` for a past month or without a budget. */
  remaining: number | null;
}

/** One month's report. Memoized: the `?tab=` sync after a switch doesn't redraw the chart. */
const MonthReport = memo(function MonthReport({ month, previous, remaining }: MonthReportProps) {
  const { status, caption } = comparison(month, previous);
  const slices = month.categories.map(({ category, amount }) => ({
    label: strings.categories[category],
    value: amount,
    formattedValue: formatCurrency(amount),
    share: copy.share(formatPercent(month.expenses ? amount / month.expenses : 0)),
  }));

  return (
    <>
      <AmountSummaryCard
        overline={copy.totalOverline}
        amount={formatNumber(month.expenses)}
        amountVariant="display34"
        status={status}
        caption={caption}
      />
      {slices.length ? (
        <SpendingBreakdownCard
          title={copy.breakdownTitle}
          slices={slices}
          centerLabel={formatMonthName(month.month)}
          centerValue={formatNumber(month.expenses)}
          centerCaption={copy.centerCaption}
        />
      ) : (
        <Card>
          <StateSummary size="compact" icon="chart-column" heading={copy.emptyTitle} description={copy.emptyMessage} />
        </Card>
      )}
      <FeedbackBanner {...takeaway(month, previous, remaining)} />
    </>
  );
});

/**
 * 08-01 · Financial Insights: a month's total, where it went and how it compares with the month
 * before. The months are pinned tabs; switching slides the report in from the chosen side.
 */
const InsightsScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.app.home);
  const months = useServiceData(insightsService.getMonths);
  // Latest first, so a plain visit opens on the current month.
  const tabs = useMemo(() => months.map(({ month }) => month).reverse(), [months]);
  const [tab, changeTab] = useTabParam(tabs);
  const index = Math.max(0, months.findIndex(({ month }) => month === tab));
  const isCurrent = index === months.length - 1;

  const tabOptions = useMemo(
    () =>
      months.map(({ month }, position) => ({
        value: month,
        label: position === months.length - 1 ? formatMonthYear(month) : formatMonthName(month),
      })),
    [months],
  );
  const { budgetLimit, totalExpense } = dashboardService.getSummary();
  const remaining = isCurrent && budgetLimit > 0 ? budgetLimit - totalExpense : null;

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      toolbar={<SegmentedControl options={tabOptions} value={tab} onChange={changeTab} />}
      scrollKey={tab}
      bottomBar={bottomBar}
    >
      {months[index] ? (
        <TabPanel index={index}>
          <MonthReport month={months[index]} previous={months[index - 1]} remaining={remaining} />
        </TabPanel>
      ) : null}
      {months.length > 1 ? <Button title={copy.compare} variant="outline" onPress={openCompare} /> : null}
    </ScreenLayout>
  );
};

export default InsightsScreen;
