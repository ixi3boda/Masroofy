import { useCallback, useState } from 'react';
import { useFocusEffect } from 'expo-router';
import { transactionService } from '@/services/transactionService';
import { getErrorMessage } from '@/utils/errors';
import { keepIfSame } from '@/utils/equality';

type LoadStatus = 'loading' | 'ready' | 'failed';

/**
 * The user's transactions and accounts, loaded again whenever the screen is shown (an SMS
 * confirmed or an entry added since must appear). Transactions already known (the mock, or an
 * earlier load) show at once and are refreshed in the background; a failed refresh keeps them
 * and reports `error`. `refreshed` is true once this showing's load has succeeded.
 */
export const useTransactions = () => {
  const [transactions, setTransactions] = useState(transactionService.getTransactions);
  const [accounts, setAccounts] = useState(transactionService.getAccounts);
  const [status, setStatus] = useState<LoadStatus>(() =>
    transactionService.getTransactions().length > 0 ? 'ready' : 'loading',
  );
  const [refreshed, setRefreshed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useFocusEffect(
    useCallback(() => {
      let active = true;
      setTransactions(keepIfSame(transactionService.getTransactions()));
      setRefreshed(false);
      Promise.all([transactionService.loadTransactions(), transactionService.loadAccounts()]).then(
        ([nextTransactions, nextAccounts]) => {
          if (!active) return;
          setTransactions(keepIfSame(nextTransactions));
          setAccounts(keepIfSame(nextAccounts));
          setStatus('ready');
          setRefreshed(true);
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

  return { transactions, accounts, status, refreshed, error, retry };
};
