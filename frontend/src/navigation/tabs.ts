import type { TabKey } from '@components/organisms/BottomTabBar';
import { ROUTES } from './routes';
import { router } from './router';

/**
 * The bottom bar's tab handler for a screen showing `current`. Home is always at the
 * bottom of the stack, so it is dismissed back to; tabs without a screen yet stay put.
 */
export const tabNavigator =
  (current?: TabKey) =>
  (tab: TabKey): void => {
    if (tab === current) return;
    if (tab === 'home') router.dismissTo(ROUTES.app.home);
    else if (tab === 'savings') router.push(ROUTES.savings.goals);
  };
