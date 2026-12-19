import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import ComingSoonHost from '@components/organisms/ComingSoonHost';
import { isMockSource } from '@/config/env';
import { openFeature } from '@/navigation/featureGate';
import { useComingSoonStore } from '@/store/comingSoonStore';
import { strings } from '@/strings';

jest.mock('@/config/env', () => {
  const actual = jest.requireActual('@/config/env');
  return { ...actual, isMockSource: jest.fn(actual.isMockSource) };
});

const mockSource = jest.mocked(isMockSource);
const copy = strings.comingSoon;

/** A real account: auth and transactions on the backend. */
const onBackend = () => mockSource.mockImplementation(() => false);
/** The all-mock demo. */
const onMocks = () => mockSource.mockImplementation(() => true);

afterEach(async () => {
  await act(() => useComingSoonStore.getState().hide());
});

describe('openFeature', () => {
  it('opens a feature the backend has no API for only in the all-mock demo', () => {
    const open = jest.fn();
    onMocks();
    openFeature('budgets', open);
    expect(open).toHaveBeenCalledTimes(1);
    expect(useComingSoonStore.getState().feature).toBeNull();

    onBackend();
    openFeature('budgets', open);
    expect(open).toHaveBeenCalledTimes(1);
    expect(useComingSoonStore.getState().feature).toBe('budgets');
  });

  it('allows editing and deleting transactions only on the mock transactions', () => {
    const open = jest.fn();
    onMocks();
    openFeature('editTransaction', open);
    openFeature('deleteTransaction', open);
    expect(open).toHaveBeenCalledTimes(2);

    onBackend();
    openFeature('deleteTransaction', open);
    expect(open).toHaveBeenCalledTimes(2);
    expect(useComingSoonStore.getState().feature).toBe('deleteTransaction');
  });

  it('always shows the sheet for features that are not built yet', () => {
    onMocks();
    for (const feature of ['reminders', 'accounts', 'settings', 'profile'] as const) {
      openFeature(feature, jest.fn());
      expect(useComingSoonStore.getState().feature).toBe(feature);
    }
  });
});

describe('ComingSoonHost', () => {
  it('shows the feature’s copy and closes on Got it', async () => {
    await render(
      <SafeAreaProvider
        initialMetrics={{ frame: { x: 0, y: 0, width: 390, height: 844 }, insets: { top: 0, left: 0, right: 0, bottom: 0 } }}
      >
        <ComingSoonHost />
      </SafeAreaProvider>
    );
    await act(() => useComingSoonStore.getState().show('receipts'));

    const receipts = copy.features.receipts;
    expect(screen.getByText(receipts.title)).toBeTruthy();
    expect(screen.getByText(copy.badge)).toBeTruthy();
    expect(screen.getByText(receipts.highlights![0])).toBeTruthy();
    expect(screen.getByText(receipts.tip!)).toBeTruthy();

    await fireEvent.press(screen.getByText(copy.dismiss));
    expect(useComingSoonStore.getState().feature).toBeNull();
  });
});
