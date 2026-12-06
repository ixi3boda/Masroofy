import { fireEvent, screen } from 'expo-router/testing-library';
import { mockCameraPhoto } from '@/mocks/data/receipts';
import { ROUTES } from '@/navigation/routes';
import { marketsService } from '@/services/marketsService';
import { transactionService } from '@/services/transactionService';
import { useReceiptScanStore } from '@/store/receiptScanStore';
import { strings } from '@/strings';
import { expectScreen, open, press, signIn, tap, tapLabel, wait } from './support/router';

const dashboard = strings.dashboard;
const receipts = strings.receipts;
const insights = strings.insights;
const markets = strings.markets;

/** The mock text recognition takes 1.2 s; Reading Receipt also waits out the double-tap guard. */
const READ_MS = 1600;
/** The mock market feed answers after 800 ms; the margin also clears the double-tap guard. */
const REFRESH_MS = 1300;

/** A scan in progress, as the shutter leaves it: the receipts' review screens need one. */
const primeScan = () => {
  const { startScan, setReceipt } = useReceiptScanStore.getState();
  startScan(mockCameraPhoto);
  if (mockCameraPhoto.receipt) setReceipt(mockCameraPhoto.receipt);
};

beforeEach(() => {
  signIn();
  useReceiptScanStore.getState().clear();
});

describe('every screen of sections 05, 08 and 09 opens', () => {
  const SCREENS: [route: string, params: string, title: string][] = [
    [ROUTES.receipts.scan, '', receipts.scan.intro],
    [ROUTES.receipts.upload, '', receipts.upload.title],
    [ROUTES.receipts.review, '', receipts.review.title],
    [ROUTES.receipts.reviewNew, '', receipts.reviewNew.title],
    [ROUTES.receipts.attachFailed, '?id=txn-1', receipts.attachFailed.heading],
    [ROUTES.receipts.unreadable, '', receipts.unreadable.heading],
    [ROUTES.insights.overview, '', insights.overview.title],
    [ROUTES.insights.compare, '', insights.compare.title],
    [ROUTES.markets.overview, '', markets.overview.title],
    [ROUTES.markets.stock, '?symbol=COMI', markets.stock.noHistoryTitle],
    [ROUTES.markets.gold, '', markets.gold.title('21K')],
    [ROUTES.markets.gold, '?tab=18k', markets.gold.title('18K')],
    [ROUTES.markets.gold, '?tab=24k', markets.gold.title('24K')],
    [ROUTES.markets.unavailable, '', markets.unavailable.heading],
  ];

  it.each(SCREENS)('%s%s', async (route, params, title) => {
    primeScan();
    await open(route, params);
    await expectScreen(route, title);
  });

  it('a review screen without a scan in progress goes back to the camera', async () => {
    await open(ROUTES.receipts.review);
    await expectScreen(ROUTES.receipts.scan, receipts.scan.intro);
  });
});

describe('05 · Receipt scanning', () => {
  it('Home → Scan → shutter → Reading → matching record → attach → Receipt attached → View transaction', async () => {
    await open(ROUTES.app.home);
    await tap(dashboard.quickActions.scanReceipt);
    await expectScreen(ROUTES.receipts.scan, receipts.scan.intro);

    await tapLabel(strings.common.a11y.takePhoto);
    await expectScreen(ROUTES.receipts.processing, receipts.processing.heading);

    await wait(READ_MS);
    await expectScreen(ROUTES.receipts.review, receipts.review.matchTitle);

    await tap(receipts.review.confirm);
    await expectScreen(ROUTES.receipts.attached, receipts.attached.heading);
    expect(transactionService.getTransaction('txn-1')?.receipt?.merchant).toBe('Carrefour');

    await tap(receipts.attached.viewTransaction);
    await expectScreen(ROUTES.transactions.details, strings.transactions.details.title);
  });

  it('a total that matches nothing is reviewed as a new expense', async () => {
    primeScan();
    await open(ROUTES.receipts.review);
    await fireEvent.changeText(await screen.findByLabelText(receipts.review.total), '851');
    expect(await screen.findByText(receipts.review.noMatchTitle)).toBeTruthy();

    await tap(receipts.review.reviewNew);
    await expectScreen(ROUTES.receipts.reviewNew, receipts.reviewNew.title);
  });

  it('Upload → Spinneys (no match) → checks required → Save → New expense saved → Home', async () => {
    const before = transactionService.getTransactions().length;
    await open(ROUTES.receipts.scan);
    await tap(receipts.scan.upload);
    await expectScreen(ROUTES.receipts.upload, receipts.upload.title);

    await tap(receipts.upload.another);
    expect(await screen.findByText('Spinneys receipt')).toBeTruthy();
    await tap(receipts.upload.use);
    await wait(READ_MS);
    await expectScreen(ROUTES.receipts.reviewNew, receipts.reviewNew.title);

    // Nothing is saved until the category, the account and the check are given.
    await tap(receipts.reviewNew.save);
    expect(await screen.findByText(receipts.reviewNew.checkRequired)).toBeTruthy();
    expect(transactionService.getTransactions()).toHaveLength(before);

    await tap(receipts.reviewNew.categoryPlaceholder);
    await tap(strings.categories.groceries);
    await tap(receipts.reviewNew.accountPlaceholder);
    await tap('Cash');
    await tap(receipts.reviewNew.checkTitle);
    await tap(receipts.reviewNew.save);

    await expectScreen(ROUTES.receipts.saved, receipts.saved.heading);
    expect(transactionService.getTransactions()).toHaveLength(before + 1);

    await tap(receipts.saved.backHome);
    await expectScreen(ROUTES.app.home, dashboard.title);
  });

  it('a blurry photo → Couldn’t read → Upload another → back on the picker', async () => {
    await open(ROUTES.receipts.scan);
    await tap(receipts.scan.upload);
    await tap(receipts.upload.another);
    await tap(receipts.upload.another);
    expect(await screen.findByText('Blurry receipt photo')).toBeTruthy();
    await tap(receipts.upload.use);
    await wait(READ_MS);
    await expectScreen(ROUTES.receipts.unreadable, receipts.unreadable.heading);

    await tap(receipts.unreadable.upload);
    await expectScreen(ROUTES.receipts.upload, receipts.upload.title);
  });

  it('Couldn’t read → Enter manually opens Add Transaction', async () => {
    primeScan();
    await open(ROUTES.receipts.unreadable);
    await tap(receipts.unreadable.manual);
    await expectScreen(ROUTES.transactions.add, strings.transactions.form.expense.screenTitle);
  });

  it('an attachment that fails → Receipt not attached → Retry → Receipt attached', async () => {
    primeScan();
    await open(ROUTES.receipts.review);
    await fireEvent.changeText(await screen.findByLabelText(receipts.review.merchant), 'Retry test');
    await tap(receipts.review.confirm);
    await expectScreen(ROUTES.receipts.attachFailed, receipts.attachFailed.heading);

    await tap(receipts.attachFailed.retry);
    await expectScreen(ROUTES.receipts.attached, receipts.attached.heading);
  });
});

describe('08 · Insights & Reports', () => {
  it('Home → Insights (current month first) → September → Compare months', async () => {
    await open(ROUTES.app.home);
    await tap(dashboard.moreActions.insights);
    await expectScreen(ROUTES.insights.overview, insights.overview.lessTitle);

    await tapLabel('September');
    expect(await screen.findByText(insights.overview.firstTitle)).toBeTruthy();
    expect(screen).toHavePathname('/insights/overview');

    await tap(insights.overview.compare);
    await expectScreen(ROUTES.insights.compare, insights.compare.stronger('October'));
  });
});

describe('09 · Stocks & Gold', () => {
  it('Home → Markets → COMI → its history is unavailable → Back to markets', async () => {
    await open(ROUTES.app.home);
    await tap(dashboard.moreActions.markets);
    await expectScreen(ROUTES.markets.overview, markets.overview.title);

    await tap('COMI');
    await expectScreen(ROUTES.markets.stock, markets.stock.noHistoryTitle);
    await tap(markets.stock.back);
    await expectScreen(ROUTES.markets.overview, markets.overview.goldTitle);
  });

  it('every karat is listed and opens its own tab; the karat and range switches stay on Gold', async () => {
    await open(ROUTES.markets.overview);
    for (const karat of ['18K', '21K', '24K']) {
      expect(await screen.findByText(markets.overview.goldRow(karat))).toBeTruthy();
    }

    await tap(markets.overview.goldRow('18K'));
    await expectScreen(ROUTES.markets.gold, markets.gold.title('18K'));
    expect(screen).toHaveSearchParams({ tab: '18k' });

    await tapLabel('24K');
    expect(await screen.findByText(markets.gold.title('24K'))).toBeTruthy();
    expect(screen).toHaveSearchParams({ tab: '24k' });

    // 24K: 1Y history scaled from 21K on the pure-gold basis, ending at today's 6,400 quote.
    await tapLabel(markets.gold.ranges['1y']);
    expect(await screen.findByText(/→ 6,400\/g/)).toBeTruthy();
  });

  it('a refresh without fresh data → No fresh market data → Retry → back on Markets', async () => {
    const refreshing = jest.spyOn(marketsService, 'refresh');
    await open(ROUTES.markets.overview);
    await press(await screen.findByLabelText(markets.overview.refresh), REFRESH_MS);
    await expectScreen(ROUTES.markets.unavailable, markets.unavailable.heading);

    await press((await screen.findAllByText(markets.unavailable.retry))[0], REFRESH_MS);
    await expectScreen(ROUTES.markets.overview, markets.overview.title);
    expect(refreshing).toHaveBeenCalledTimes(2);
    refreshing.mockRestore();
  });
});
