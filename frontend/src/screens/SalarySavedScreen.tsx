import React from 'react';
import { Redirect } from 'expo-router';
import Button from '@components/atoms/Button';
import IconTile from '@components/atoms/IconTile';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import StateSummary from '@components/molecules/StateSummary';
import DetailList from '@components/organisms/DetailList';
import ScreenLayout from '@components/templates/ScreenLayout';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES } from '@/navigation/routes';
import { router } from '@/navigation/router';
import { dashboardService } from '@/services/dashboardService';
import { salaryService } from '@/services/salaryService';
import { transactionService } from '@/services/transactionService';
import { strings } from '@/strings';
import { formatCurrency, formatDate, formatMonthName, formatOrdinal } from '@/utils/formatters';
import { getNextPayday } from '@/utils/planning';

const salaryCopy = strings.planning.salary;
const copy = salaryCopy.saved;

const viewPlan = () => router.replace(ROUTES.salary.setup);
// There is no Accounts screen yet; its entry point is Home.
const backToAccounts = () => router.dismissTo(ROUTES.app.home);

/** 07-04 · Salary Plan Saved: the plan and its next payday. No income is recorded. */
const SalarySavedScreen: React.FC = () => {
  const goBack = useGoBack(ROUTES.app.home);
  const plan = salaryService.getPlan();
  if (!plan) return <Redirect href={ROUTES.salary.setup} />;

  const today = transactionService.getToday();
  const account = salaryService.getAccounts().find(({ id }) => id === plan.accountId);

  return (
    <ScreenLayout
      title={copy.title}
      onBack={goBack}
      footer={
        <>
          <Button title={copy.viewPlan} onPress={viewPlan} />
          <Button title={copy.backToAccounts} variant="outline" onPress={backToAccounts} />
        </>
      }
    >
      <StateSummary icon="calendar-check" heading={copy.heading} description={copy.description} />

      <DividedCard>
        <ListRow leading={<IconTile name="salary" />} title={copy.planTitle} trailing={formatCurrency(plan.amount)} />
        <DetailList
          details={[
            { label: copy.payday, value: salaryCopy.paydayValue(formatOrdinal(plan.payday)) },
            { label: copy.account, value: account?.shortLabel ?? strings.transactions.details.noAccount },
            { label: copy.startDate, value: formatDate(plan.startDate) },
            { label: copy.reminder, value: plan.reminder ? copy.reminderOn : copy.reminderOff },
          ]}
        />
      </DividedCard>

      <DividedCard footnote={copy.recurrence(formatDate(plan.startDate))}>
        <ListRow title={copy.nextPayday} trailing={formatDate(getNextPayday(plan, today))} />
      </DividedCard>

      <FeedbackBanner
        tone="success"
        title={copy.bannerTitle}
        message={copy.bannerMessage(formatMonthName(today), formatCurrency(dashboardService.getSummary().totalSalary))}
      />
    </ScreenLayout>
  );
};

export default SalarySavedScreen;
