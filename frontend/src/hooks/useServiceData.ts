import { useCallback, useState } from 'react';
import { useFocusEffect } from 'expo-router';
import { keepIfSame } from '@/utils/equality';

/**
 * A synchronous service read that is repeated whenever the screen is shown again,
 * because screens pushed on top may have changed it. `read` must be stable.
 * Unchanged data keeps its old reference, so opening or returning to a screen
 * re-renders it only when something actually changed.
 */
export const useServiceData = <T>(read: () => T): T => {
  const [data, setData] = useState(read);
  useFocusEffect(
    useCallback(() => {
      setData(keepIfSame(read()));
    }, [read]),
  );
  return data;
};
