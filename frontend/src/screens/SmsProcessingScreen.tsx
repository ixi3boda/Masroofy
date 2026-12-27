import React, { useEffect } from 'react';
import { Href, Redirect, useLocalSearchParams } from 'expo-router';
import Button from '@components/atoms/Button';
import Chip from '@components/atoms/Chip';
import DividedCard from '@components/molecules/DividedCard';
import FeedbackBanner from '@components/molecules/FeedbackBanner';
import ListRow from '@components/molecules/ListRow';
import StateSummary from '@components/molecules/StateSummary';
import ScreenLayout from '@components/templates/ScreenLayout';
import { isMockSource } from '@/config/env';
import { useGoBack } from '@/hooks/useBackNavigation';
import { ROUTES, SMS_REVIEW_ROUTES } from '@/navigation/routes';
import { NAVIGATION_COOLDOWN_MS, router } from '@/navigation/router';
import { smsService } from '@/services/smsService';
import { strings } from '@/strings';

const copy = strings.sms.processing;

/**
 * The hand-off waits at least this long. The real API extracts instantly, and a replace within the router's
 * double-tap cooldown of the import's own replace would be dropped, leaving this screen up for good.
 */
const MINIMUM_SHOWN_MS = NAVIGATION_COOLDOWN_MS + 100;

/**
 * 04-03 · Reviewing Message: shown right after an SMS is imported. It extracts the details, then
 * replaces itself with the review that fits the message. Messages already in the list skip it and
 * open their review directly. It always sits right above Bank Messages, so back = Cancel review.
 */
const SmsProcessingScreen: React.FC = () => {
  const { id } = useLocalSearchParams<{ id: string }>();
  const message = smsService.getMessage(id);
  const messageId = message?.id;
  const cancelReview = useGoBack(ROUTES.sms.messages);

  useEffect(() => {
    if (!messageId) return undefined;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const minimumShown = new Promise((resolve) => {
      timer = setTimeout(resolve, MINIMUM_SHOWN_MS);
    });
    const next = smsService.extractDetails(messageId).then(
      (review): Href => ({ pathname: SMS_REVIEW_ROUTES[review], params: { id: messageId } }),
      (): Href => ROUTES.sms.importFailed,
    );
    Promise.all([next, minimumShown]).then(([href]) => {
      if (active) router.replace(href);
    });
    // Leaving the screen (Cancel review / back) stops the hand-off to the review screen.
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [messageId]);

  if (!message) return <Redirect href={ROUTES.sms.messages} />;

  const isMock = isMockSource('sms');

  return (
    <ScreenLayout
      title={copy.title}
      onBack={cancelReview}
      footer={<Button title={copy.cancel} variant="outline" onPress={cancelReview} />}
    >
      {isMock ? <Chip label={copy.previewChip} tone="info" /> : null}

      <StateSummary icon="scan-text" heading={copy.heading} description={copy.description} />

      <DividedCard>
        <ListRow title={copy.source} trailing={message.bank} body={message.body} />
        {copy.steps.map((step) => (
          <ListRow key={step.label} title={step.label} trailing={step.status} />
        ))}
      </DividedCard>

      {isMock ? <FeedbackBanner title={copy.bannerTitle} message={copy.bannerMessage} /> : null}
    </ScreenLayout>
  );
};

export default SmsProcessingScreen;
