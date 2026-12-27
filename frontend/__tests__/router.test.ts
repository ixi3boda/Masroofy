import { router as expoRouter } from 'expo-router';
import { automaticRouter, router } from '@/navigation/router';
import { ROUTES } from '@/navigation/routes';

jest.mock('expo-router', () => ({
  router: { push: jest.fn(), replace: jest.fn(), dismissTo: jest.fn(), back: jest.fn(), canGoBack: jest.fn() },
}));

/** The guard reads `Date.now()`; each test starts well past the previous test's last navigation. */
let now = 0;
jest.spyOn(Date, 'now').mockImplementation(() => now);
const wait = (ms: number) => {
  now += ms;
};

describe('navigation guard', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    wait(10_000);
  });

  it('a double tap opens one screen, not two', () => {
    router.push(ROUTES.transactions.list);
    wait(50);
    router.push(ROUTES.transactions.list);
    router.back();
    expect(expoRouter.push).toHaveBeenCalledTimes(1);
    expect(expoRouter.back).not.toHaveBeenCalled();
  });

  it('a later tap still navigates', () => {
    router.push(ROUTES.sms.messages);
    wait(400);
    router.push(ROUTES.sms.import);
    expect(expoRouter.push).toHaveBeenCalledTimes(2);
  });

  it('a step back the app takes by itself is never dropped, even right after a tap', () => {
    router.push(ROUTES.transactions.details);
    wait(20);
    automaticRouter.back();
    automaticRouter.replace(ROUTES.transactions.list);
    expect(expoRouter.back).toHaveBeenCalledTimes(1);
    expect(expoRouter.replace).toHaveBeenCalledTimes(1);
  });

  it('a tap right after an automatic step back is still ignored', () => {
    automaticRouter.back();
    wait(50);
    router.push(ROUTES.transactions.list);
    expect(expoRouter.push).not.toHaveBeenCalled();
  });
});
