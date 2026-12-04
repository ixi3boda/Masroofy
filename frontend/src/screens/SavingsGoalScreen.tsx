import React, { useCallback } from 'react';
import { StyleSheet } from 'react-native';
import { Redirect, useLocalSearchParams } from 'expo-router';
import { colors } from '@theme/index';
import AppText from '@components/atoms/Text';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import Divider from '@components/atoms/Divider';
import ProgressRing from '@components/atoms/ProgressRing';
import AmountSummaryCard from '@components/molecules/AmountSummaryCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import MonthTimeline from '@components/molecules/MonthTimeline';
import DetailList from '@components/organisms/DetailList';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { useServiceData } from '@/hooks/useServiceData';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { savingsService } from '@/services/savingsService';
import { transactionService } from '@/services/transactionService';
import { strings } from '@/strings';
import { formatCurrency, formatDate, formatMonthSpan, formatShortMonth } from '@/utils/formatters';
import { getGoalPlan } from '@/utils/planning';

const savingsCopy = strings.planning.savings;
const copy = savingsCopy.detail;

/** A year of months fits the timeline; month labels repeat after that. */
const MAX_TIMELINE_MONTHS = 12;

/** 07-13 · Goal detail: how much is earmarked, and a monthly guide to plan the rest by the target. */
const SavingsGoalScreen: React.FC = () => {
  const { id } = useLocalSearchParams<{ id: string }>();
  const goBack = useGoBack(ROUTES.savings.goals);
  // Read again on every visit: Edit goal, pushed on top, may have changed it.
  const goal = useServiceData(useCallback(() => savingsService.getGoal(id), [id]));
  if (!goal) return <Redirect href={ROUTES.savings.goals} />;

  const plan = getGoalPlan(goal, transactionService.getToday());
  const progress = goal.target > 0 ? goal.saved / goal.target : 0;
  const saved = formatCurrency(goal.saved);
  const editGoal = () => router.push({ pathname: ROUTES.savings.form, params: { id: goal.id } });

  return (
    <ScreenLayout
      title={goal.name}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.edit} onPress={editGoal} />
          <Button title={copy.back} variant="outline" onPress={goBack} />
        </>
      }
    >
      {isMockSource('planning') ? <Chip label={savingsCopy.goals.previewChip} /> : null}

      <AmountSummaryCard
        style={styles.centered}
        header={<ProgressRing progress={progress} />}
        amount={saved}
        caption={copy.earmarked(formatCurrency(goal.target))}
      >
        <Divider />
        <DetailList
          details={[
            { label: copy.remaining, value: formatCurrency(Math.max(goal.target - goal.saved, 0)) },
            { label: copy.targetDate, value: goal.targetDate ? formatDate(goal.targetDate) : copy.noTargetDate },
          ]}
        />
      </AmountSummaryCard>

      {plan ? (
        <AmountSummaryCard
          header={<AppText variant="subheading16">{copy.guideTitle}</AppText>}
          amount={formatCurrency(plan.monthly)}
          caption={copy.guideCaption(plan.months.length, formatMonthSpan(plan.months[0], plan.months[plan.months.length - 1]))}
        >
          <MonthTimeline months={plan.months.slice(0, MAX_TIMELINE_MONTHS).map(formatShortMonth)} />
          <AppText variant="body12" color={colors.text.secondary}>
            {copy.guideFootnote(formatCurrency(plan.remaining))}
          </AppText>
        </AmountSummaryCard>
      ) : goal.saved >= goal.target ? (
        <FeedbackBanner tone="success" title={copy.reachedTitle} message={copy.reachedMessage} />
      ) : null}

      <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage(saved)} />
    </ScreenLayout>
  );
};

const styles = StyleSheet.create({
  centered: { alignItems: 'center' },
});

export default SavingsGoalScreen;
