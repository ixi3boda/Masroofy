import { useSessionStore } from '@/store/sessionStore';

/**
 * The API services keep what they loaded in memory, and that data belongs to the signed-in user.
 * A sign-out (the user's own, or a session that ended by itself, which doesn't restart the app)
 * must leave nothing for the next user who signs in on this device.
 */

let signOuts = 0;

const signedOut = (forget: () => void) =>
  useSessionStore.subscribe((state, previous) => {
    if (previous.user && !state.user) forget();
  });

// Registered first, so the count is already up when the services forget their data.
signedOut(() => {
  signOuts += 1;
});

/** Empties a service's cache at every sign-out. */
export const forgetAtSignOut = (forget: () => void) => {
  signedOut(forget);
};

/**
 * Call when a request starts; `isCurrent()` is false once a sign-out happened since, so the
 * answer for the previous user is not kept.
 */
export const startedInSession = () => {
  const at = signOuts;
  return { isCurrent: () => at === signOuts };
};
