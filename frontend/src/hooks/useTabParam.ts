import { useCallback, useEffect, useRef, useState } from 'react';
import { router, useLocalSearchParams } from 'expo-router';

/**
 * The selected tab of a tabbed screen, first of `tabs` by default. A tap switches
 * in the same frame from local state; `?tab=` only mirrors it, and is followed
 * when another screen opens this one on a given tab.
 *
 * The tap is kept with the `?tab=` it was made on, so once the URL catches up
 * the param simply agrees with it: a switch renders the screen twice (tap, URL),
 * never a third time to sync state during render. `changeTab` never changes, so
 * the memoized tab control isn't re-rendered for a new handler.
 */
export const useTabParam = <T extends string>(tabs: readonly T[]) => {
  const params = useLocalSearchParams<{ tab?: string }>();
  const requested = tabs.find((value) => value === params.tab) ?? tabs[0];
  const [picked, setPicked] = useState<{ tab: T; on?: string } | null>(null);

  const tab = picked && picked.on === params.tab ? picked.tab : requested;

  // The param a tap is made on, read at tap time without making `changeTab` depend on it.
  const currentParam = useRef(params.tab);
  useEffect(() => {
    currentParam.current = params.tab;
  }, [params.tab]);

  const changeTab = useCallback((value: T) => {
    setPicked({ tab: value, on: currentParam.current });
    router.setParams({ tab: value as string });
  }, []);

  return [tab, changeTab] as const;
};
