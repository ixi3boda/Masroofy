import React from 'react';
import { Redirect, useLocalSearchParams } from 'expo-router';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import StateSummary from '@components/molecules/StateSummary';
import DetailList from '@components/organisms/DetailList';
import ProgressItemCard from '@components/organisms/ProgressItemCard';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { budgetService } from '@/services/budgetService';
import { strings } from '@/strings';
import { BudgetCategory } from '@/types/planning';
import { formatCurrency } from '@/utils/formatters';
import { getBudgetShare, getThresholdAmount, toBudgetSummary } from '@/utils/planning';

const budgetCopy = strings.planning.budgets;
const copy = budgetCopy.thresholdPreview;

const backToBudgets = () => router.dismissTo(ROUTES.budgets.overview);

/** 07-09 · Threshold Alert Preview: what the category's threshold alert says, next to where spending stands. */
const BudgetThresholdAlertScreen: React.FC = () => {
  const { category } = useLocalSearchParams<{ category: BudgetCategory }>();
  const goBack = useGoBack(ROUTES.budgets.overview);
  const budget = budgetService.getBudget(category);
  if (!budget) return <Redirect href={ROUTES.budgets.overview} />;

  const name = strings.categories[budget.category];
  const alertAt = getThresholdAmount(budget);
  const reached = budget.spent >= alertAt;
  const percent = Math.round(getBudgetShare(budget) * 100);
  const spent = formatCurrency(budget.spent);
  const summary = toBudgetSummary(budget, budgetService.getOverview().month);
  const editThreshold = () => router.replace({ pathname: ROUTES.budgets.edit, params: { category: budget.category } });

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.review} onPress={backToBudgets} />
          <Button title={copy.editThreshold} variant="outline" onPress={editThreshold} />
        </>
      }
    >
      <Chip label={reached ? copy.chipReached : copy.chipNotReached} tone="warning" />

      <StateSummary icon="bell" heading={copy.heading(name)} description={copy.description(budget.thresholdPercent)} />

      <DividedCard title={copy.messageTitle} footnote={copy.messageFootnote}>
        <AppText variant="subheading14">{copy.message(name)}</AppText>
        <ListRow
          title={copy.trigger}
          trailing={budgetCopy.thresholdValue(budget.thresholdPercent, formatCurrency(alertAt))}
        />
      </DividedCard>

      <ProgressItemCard {...summary.card}>
        <DetailList details={summary.details} />
      </ProgressItemCard>

      <FeedbackBanner
        tone={reached ? 'warning' : 'info'}
        title={reached ? copy.reachedTitle : copy.notReachedTitle}
        message={
          reached
            ? copy.reachedMessage(spent, percent)
            : copy.notReachedMessage(spent, percent, formatCurrency(alertAt - budget.spent))
        }
      />
    </ScreenLayout>
  );
};

export default BudgetThresholdAlertScreen;
