import { act, fireEvent, renderRouter, screen } from 'expo-router/testing-library';
import { useSessionStore } from '@/store/sessionStore';

/** Helpers shared by the flow tests that drive the real router over the mock services. */

export const APP_DIR = './src/app';

/** `/(app)/transactions/list` → `/transactions/list`: groups never show in the URL. */
export const toUrl = (route: string) => route.replace(/\/\([^)]+\)/g, '');

/**
 * `renderRouter` runs on Jest's fake timers, so the clock only moves when a test moves it. Moving it
 * past the router's 400 ms double-tap guard (`navigation/router.ts`) also finishes the mock services' delays.
 */
const NAVIGATION_COOLDOWN_MS = 450;
export const pause = () =>
  act(async () => {
    jest.advanceTimersByTime(NAVIGATION_COOLDOWN_MS);
  });

/**
 * Presses, letting an async handler (a mock save, then a navigation) finish before the next step.
 * A handler waiting on a slower mock needs `ms` of fake time to answer.
 */
export const press = async (target: Parameters<typeof fireEvent.press>[0], ms = NAVIGATION_COOLDOWN_MS) => {
  await pause();
  const pressing = fireEvent.press(target);
  await jest.advanceTimersByTimeAsync(ms);
  await pressing;
  await pause();
};

/** Buttons may end in an arrow, e.g. "Review message →". */
export const startsWith = (text: string) => new RegExp(`^${text}`);

export const signIn = () =>
  useSessionStore.setState({ user: { fullName: 'Demo User', email: 'demo@masroofy.app' }, sessionChecked: true });
export const signOut = () => useSessionStore.setState({ user: null, sessionChecked: true });

export const open = async (route: string, params = '') => {
  await renderRouter(APP_DIR, { initialUrl: `${toUrl(route)}${params}` });
};

export const tap = async (text: string | RegExp) => press((await screen.findAllByText(text))[0]);

export const tapLabel = async (label: string) => press(await screen.findByLabelText(label));

export const expectScreen = async (route: string, title: string | RegExp) => {
  expect((await screen.findAllByText(title)).length).toBeGreaterThan(0);
  expect(screen).toHavePathname(toUrl(route));
};

/** Lets the mock recording, reading and saves run for `ms` of fake time. */
export const wait = (ms: number) =>
  act(async () => {
    await jest.advanceTimersByTimeAsync(ms);
  });
