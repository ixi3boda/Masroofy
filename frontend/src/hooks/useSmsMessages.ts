import { useCallback, useState } from 'react';
import { useFocusEffect } from 'expo-router';
import { smsService } from '@/services/smsService';
import { getErrorMessage } from '@/utils/errors';
import { keepIfSame } from '@/utils/equality';

type LoadStatus = 'loading' | 'ready' | 'failed';

/**
 * The imported bank messages, loaded again whenever the screen is shown (a review on top may
 * have changed them). Messages already known (the mock, or an earlier load) show at once and
 * are refreshed in the background; a failed refresh keeps them and reports `error`.
 */
export const useSmsMessages = () => {
  const [messages, setMessages] = useState(smsService.getMessages);
  const [status, setStatus] = useState<LoadStatus>(() => (smsService.getMessages().length > 0 ? 'ready' : 'loading'));
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useFocusEffect(
    useCallback(() => {
      let active = true;
      setMessages(keepIfSame(smsService.getMessages()));
      smsService.loadMessages().then(
        (next) => {
          if (!active) return;
          setMessages(keepIfSame(next));
          setStatus('ready');
          setError(null);
        },
        (loadError) => {
          if (!active) return;
          setError(getErrorMessage(loadError));
          setStatus((current) => (current === 'ready' ? current : 'failed'));
        },
      );
      return () => {
        active = false;
      };
      // `attempt` re-runs the load on Retry.
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [attempt]),
  );

  const retry = useCallback(() => {
    setStatus((current) => (current === 'ready' ? current : 'loading'));
    setError(null);
    setAttempt((count) => count + 1);
  }, []);

  return { messages, status, error, retry };
};
