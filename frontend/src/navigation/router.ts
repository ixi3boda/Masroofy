import { router as expoRouter } from 'expo-router';

/**
 * A navigation started less than this long after the previous one is dropped, so a
 * double-tap opens (or closes) one screen, not two. Shorter than any real
 * tap → read → tap sequence, longer than a stack transition.
 */
export const NAVIGATION_COOLDOWN_MS = 400;

let lastNavigationAt = 0;

/** Navigates and starts the cooldown, so a tap right after it is still ignored. */
const unguarded =
  <A extends unknown[]>(navigate: (...args: A) => void) =>
  (...args: A) => {
    lastNavigationAt = Date.now();
    navigate(...args);
  };

const guarded = <A extends unknown[]>(navigate: (...args: A) => void) => {
  const go = unguarded(navigate);
  return (...args: A) => {
    if (Date.now() - lastNavigationAt < NAVIGATION_COOLDOWN_MS) return;
    go(...args);
  };
};

/** Expo Router's `router`, with repeated taps ignored. Screens and hooks navigate through this, never `expo-router` directly. */
export const router = {
  push: guarded((...args: Parameters<typeof expoRouter.push>) => expoRouter.push(...args)),
  replace: guarded((...args: Parameters<typeof expoRouter.replace>) => expoRouter.replace(...args)),
  dismissTo: guarded((...args: Parameters<typeof expoRouter.dismissTo>) => expoRouter.dismissTo(...args)),
  back: guarded(() => expoRouter.back()),
  canGoBack: () => expoRouter.canGoBack(),
};

/**
 * For navigations the app starts by itself, not on a tap (e.g. leaving a screen whose record turned out
 * to be gone). They often come right after a tap, so the double-tap guard would drop them.
 */
export const automaticRouter = {
  replace: unguarded((...args: Parameters<typeof expoRouter.replace>) => expoRouter.replace(...args)),
  back: unguarded(() => expoRouter.back()),
};
