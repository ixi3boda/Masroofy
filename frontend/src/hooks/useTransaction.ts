import { useCallback, useState } from 'react';
import { useFocusEffect } from 'expo-router';
import { transactionService } from '@/services/transactionService';
import { getErrorMessage } from '@/utils/errors';
import { keepIfSame } from '@/utils/equality';

/**
 * One transaction and the accounts (for its account label), loaded again whenever the screen is
 * shown, so a change made elsewhere appears. A record already known (the mock, or an earlier load)
 * shows at once and is refreshed in the background; a failed refresh keeps it and reports `error`.
 * `gone` is true once this showing's load found that the record doesn't exist (any more).
 */
export const useTransaction = (id: string) => {
  const [transaction, setTransaction] = useState(() => transactionService.getTransaction(id));
  const [accounts, setAccounts] = useState(transactionService.getAccounts);
  const [gone, setGone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useFocusEffect(
    useCallback(() => {
      let active = true;
      setTransaction(keepIfSame(transactionService.getTransaction(id)));
      setGone(false);
      Promise.all([transactionService.loadTransaction(id), transactionService.loadAccounts()]).then(
        ([nextTransaction, nextAccounts]) => {
          if (!active) return;
          setTransaction(keepIfSame(nextTransaction));
          setAccounts(keepIfSame(nextAccounts));
          setGone(!nextTransaction);
          setError(null);
        },
        (loadError) => {
          if (!active) return;
          setError(getErrorMessage(loadError));
        },
      );
      return () => {
        active = false;
      };
      // `attempt` re-runs the load on Retry.
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [id, attempt]),
  );

  const retry = useCallback(() => {
    setError(null);
    setAttempt((count) => count + 1);
  }, []);

  return { transaction, accounts, gone, error, retry };
};
