import React, { useMemo } from 'react';
import Button from '@components/atoms/Button';
import Card from '@components/atoms/Card';
import Chip from '@components/atoms/Chip';
import AmountSummaryCard from '@components/molecules/AmountSummaryCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import SectionHeader from '@components/molecules/SectionHeader';
import StateSummary from '@components/molecules/StateSummary';
import BottomTabBar from '@components/organisms/BottomTabBar';
import ProgressItemCard from '@components/organisms/ProgressItemCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useServiceData } from '@/hooks/useServiceData';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { tabNavigator } from '@/navigation/tabs';
import { dashboardService } from '@/services/dashboardService';
import { savingsService } from '@/services/savingsService';
import { strings } from '@/strings';
import { formatCurrency, formatDate, formatNumber, formatPercent } from '@/utils/formatters';
import { getGoalIcon } from '@/utils/planning';

const copy = strings.planning.savings.goals;

const openGoal = (id: string) => router.push({ pathname: ROUTES.savings.goal, params: { id } });
const addGoal = () => router.push(ROUTES.savings.form);
const bottomBar = (
  <BottomTabBar
    activeTab="savings"
    onTabPress={tabNavigator('savings')}
    onAddPress={() => router.push(ROUTES.transactions.add)}
  />
);

/** 07-11 · Savings goals: what is earmarked in total, then each goal's progress. Nothing is moved. */
const SavingsGoalsScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.app.home);
  const goals = useServiceData(savingsService.getGoals);

  // Rebuilt only when the goals change, so the memoized cards skip re-renders on refocus.
  const cards = useMemo(
    () =>
      goals.map((goal) => {
        const progress = goal.target > 0 ? goal.saved / goal.target : 0;
        return {
          key: goal.id,
          icon: getGoalIcon(goal.name),
          title: goal.name,
          subtitle: goal.targetDate ? copy.target(formatDate(goal.targetDate)) : copy.noDate,
          summaryLabel: formatCurrency(goal.saved),
          summaryValue: formatPercent(progress),
          progress,
          caption: copy.ofTarget(formatCurrency(goal.target)),
          onPress: () => openGoal(goal.id),
        };
      }),
    [goals],
  );
  const total = goals.reduce((sum, goal) => sum + goal.saved, 0);

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={<Button title={copy.add} onPress={addGoal} />}
      bottomBar={bottomBar}
    >
      {isMockSource('planning') ? <Chip label={copy.previewChip} /> : null}

      <AmountSummaryCard
        overline={copy.overline}
        amount={formatNumber(total)}
        amountVariant="display34"
        caption={copy.caption(formatCurrency(dashboardService.getSummary().currentBalance))}
      />

      <SectionHeader title={copy.heading} trailingText={copy.count(goals.length)} />
      {cards.length ? (
        cards.map(({ key, ...card }) => <ProgressItemCard key={key} iconTone="brand" {...card} />)
      ) : (
        <Card>
          <StateSummary size="compact" icon="piggy-bank" heading={copy.emptyTitle} description={copy.emptyMessage} />
        </Card>
      )}

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} />
    </ScreenLayout>
  );
};

export default SavingsGoalsScreen;
