# Masroofy — Mobile app (React Native + Expo)

Personal finance app for Egypt (amounts in EGP). Built with **Expo SDK 58**, **Expo Router**, **TypeScript** and **Zustand**, following an **atomic design** component structure. Design source: the Masroofy Figma file (`Masroofy1`, page "Visual design light").

---

## 1. Project status

| Area | Status |
|---|---|
| **Reusable components** | ✅ **Almost all ready.** Every section of the Figma file (01 → 11) was reviewed and the components it needs are built, deduplicated and following atomic structure — 88 components in total. New screens should mostly be composition of existing pieces. |
| 01 · Welcome, Authentication & Onboarding | ✅ Screens built (8), running on mocks or the real backend |
| 02 · Home Dashboard | ✅ Screen built, running on mocks or the real backend |
| 03 · Transactions | ✅ Screens built (9 screens for the 18 frames), running on mocks or the real backend (add, list and details; edit and delete on mocks only) — see §2 |
| 04 · SMS Capture | ✅ Screens built (9 screens for the 10 frames), running on mocks or the real backend — see `src/screens/Sms*` |
| 05 · Receipt Scanning | ✅ Screens built (9 screens for the 9 frames), running on mocks — see `src/screens/Receipt*` |
| 06 · Voice Transactions | ✅ Screens built (8 screens for the 9 frames, one recording can hold several expenses and income), running on mocks or the real backend — see `src/screens/Voice*` |
| 07 · Budgets & Planning | ✅ Screens built (13 screens for the 15 frames: salary plan, category budgets, savings goals), running on mocks |
| 08 · Insights & Reports | ✅ Screens built (2), running on mocks — see `InsightsScreen`, `MonthlyComparisonScreen` |
| 09 · Stocks & Gold | ✅ Screens built (4 screens for the 5 frames; gold shows 18K, 21K and 24K), running on mocks — see `Markets*`, `StockDetailScreen`, `GoldScreen` |
| 10 · Notifications & Settings → 11 · Shared States | 🧩 Components ready, **screens not built yet** |
| Backend / API | ✅ Connected for auth, dashboard, transactions, SMS and voice, chosen per service in `.env.local` (template: [`.env.example`](.env.example)). Everything else, and the default with nothing set, runs on in-memory mocks (see §5) |

---

## 2. Running the app

```bash
cd frontend
npm install
npx expo start          # then press w (web), a (Android) or i (iOS)
npx expo lint           # lint
npx tsc --noEmit        # typecheck
npm test                # Jest: every screen opens, every Transactions / SMS button navigates, performance guards
```

> `tsconfig.json` sets `ignoreDeprecations: "6.0"` until `baseUrl` is removed (deprecated in TypeScript 6).
>
> Tests live in `__tests__/` (never in `src/app`, where every file is a route). `navigation.test.tsx` renders the real `src/app` with `expo-router/testing-library` on mock data; `performance.test.tsx` guards bundle size (per-icon Lucide imports) and re-renders (typing re-renders only the edited field, a tab switch renders its screen at most twice, an unchanged Home skips its sections); `router.test.ts` checks the double-tap guard.

Always add packages with `npx expo install <package>` (keeps versions compatible with the Expo SDK).

### Test accounts (mock mode)

| Email | Password | Use for |
|---|---|---|
| `demo@masroofy.app` | `Passw0rd!` | Log in happy path |
| `taken@masroofy.app` | `Passw0rd!` | "Email already exists" on sign-up |
| `a@masroofy.app` | `Passw0rd!` | Masked-email edge case |

Verification / password-reset code everywhere: **`123456`**. These live in `src/mocks/data/authAccounts.ts`.

### Transactions on the real API

Every Transactions and SMS button is live. On `EXPO_PUBLIC_TRANSACTIONS_SOURCE=api` the backend can only add, so the list holds what was saved in this session: a Home recent transaction saved earlier opens and steps straight back, and edit / delete show an error until those APIs exist.

### Transactions (mock mode)

Open from Home: **Add Transaction** / the **+** button, **View All**, or any recent transaction. "Today" is 28 Oct 2026, so the sample month matches Figma. Adds, edits and deletes update Home's totals and balances and reset when the app reloads.

| Frames | Screen (`/transactions/…`) | How to reach it |
|---|---|---|
| 03-01 | `list` | Home → View All |
| 03-02 | `filters` | All Transactions → Filters |
| 03-03, 03-04 | `filtered` | Groceries + Expense → Apply · Groceries + Income → Apply (no match) |
| 03-05, 03-05B | `details` | Tap any transaction · Delete transaction |
| 03-05A, 03-05B, 03-05C | `edit` | Details → Edit transaction · change a field, then Cancel |
| 03-06, 03-08, 03-10, 03-12, 03-14 | `add` (`?tab=income`) | Expense / Income tabs · save with an empty amount · save with the merchant **`Retry test`** (fails once, Retry works) |
| 03-07, 03-11 | `category` | Add or Edit → Category |
| 03-09, 03-13 | `saved` | Save a valid entry |
| 03-17 | `search` | All Transactions → Search transactions |

### SMS capture (mock mode)

Log in, then tap **SMS Detection** on Home. Three sample bank messages (`src/mocks/data/smsMessages.ts`) cover every review path:

| Message | Opens | Why |
|---|---|---|
| CIB · EGP 850 at Carrefour | 04-04 → 04-05 | Same amount, merchant, card and day as the Carrefour expense on Home → confirm links it, no duplicate |
| NBE · EGP 500 cash withdrawal | 04-07 → 04-08 | Withdrawals must be classified (cash / transfer / needs clarification) |
| Banque Misr · EGP 240 at Electricity | 04-06 → 04-08 | No matching record, card not mapped to an account → user verifies everything |

"Import a bank SMS" parses any pasted text with an amount (`EGP 120.00`) and a date (`28/10/2026 09:05`), e.g. `Your card ending 4821 was used for EGP 120.00 at UBER on 28/10/2026 09:05.` (matches the Uber expense). Text without them opens 04-10. "Share a selected message" fills in a sample message. Statuses reset when the app reloads.

### Voice entry (mock mode)

Home → **Voice Entry**. The mock never opens the microphone: after 2 seconds of "recording" it hears the sample phrase `I spent 120 pounds on Uber today` — the Uber expense already recorded on 28 Oct. Recording past 6 seconds hears `I paid 100 at Carrefour, got 200 from freelance work and spent another 500 on Talabat` instead: one transaction per amount said, each an expense or an income (English or Egyptian Arabic).

| Frames | Screen (`/voice/…`) | How to reach it |
|---|---|---|
| 06-01 | `entry` | Home → Voice Entry (tick consent before Start). There is no language switch: Arabic, English and a mix are all understood |
| 06-02 | `capture` | Start recording preview |
| 06-03 | `processing` | Review transcript (or tap the microphone) after 2 s |
| 06-04, 06-05 | `review` | Interpretation done · clear a field and save → correction state with the "I verified…" check · switch Expense / Income |
| 06-06 | `match` | Save the Uber review → link to the existing record (no duplicate) or save a second expense |
| 06-07 | `error` | Stop recording before 2 s |
| 06-08 | `review-all` (item: `review?index=`) | Record past 6 s → three transactions heard · Talabat needs an account → tap it, pick one, Done · remove or switch an item to income |
| 06-09 | `saved` | Save 3 transactions → each added (or linked when already recorded), month totals updated |

Change the amount or merchant on the review and it is saved as a new expense instead (→ Transaction saved).

### Budgets & Planning (mock mode)

| Frames | Screen | How to reach it |
|---|---|---|
| 07-01, 07-03 | `/salary/setup` | Home → Salary Setup · clear the amount and save |
| 07-02 | `/salary/schedule` | Tap Frequency, Payday, Deposit account or Start date |
| 07-04 | `/salary/saved` | Save salary plan |
| 07-05 | `/budgets/overview` | Home → Budgets (most used first) |
| 07-06, 07-07 | `/budgets/edit` | Any **Edit →** · enter an empty budget or a threshold above 100 |
| 07-08 | `/budgets/saved` | Save budget |
| 07-09 | `/budgets/threshold-alert` | Budget Saved → Review budget, for a budget still within its limit (e.g. Groceries) |
| 07-10 | `/budgets/exceeded-limit` | Budget Saved → Review budget, for a used-up budget (e.g. Rent) |
| 07-14, 07-15 | `/budgets/create`, `/budgets/created` | CREATE BUDGET → pick a category without a budget (e.g. Entertainment) |
| 07-11 | `/savings/goals` | Home → Savings, or the Savings tab |
| 07-12 | `/savings/form` | Add a goal · Edit goal (same form, `?id=`) |
| 07-13 | `/savings/goal` | Tap a goal |

Category spending follows the mock transactions, so an expense added in section 03 shows on its budget. Everything resets when the app reloads.

### Receipt scanning (mock mode)

Home → **Scan Receipt**. The mock never opens the camera or the photo library: the shutter captures a sample Carrefour receipt, and the picker offers three sample photos ("Choose another photo" moves to the next one). A receipt matches a recorded expense on the same total and day.

| Frames | Screen (`/receipts/…`) | How to reach it |
|---|---|---|
| 05-01 | `scan` | Home → Scan Receipt |
| 05-02 | `upload` | Upload from photos |
| 05-03 | `processing` | Shutter, or Use selected receipt (reads for 1.2 s) |
| 05-04 | `review` | The Carrefour receipt (shutter or first photo): matches the EGP 850 Carrefour expense. Change the total → "No matching transaction" |
| 05-05 | `attached` | Confirm & attach receipt — no duplicate expense |
| 05-06 | `review-new` | The Spinneys photo (EGP 320, no match) · Save without the checks → errors |
| 05-07 | `saved` | Save new expense |
| 05-08 | `unreadable` | The blurry photo |
| 05-09 | `attach-failed` | On 05-04, set the merchant to `Retry test` and confirm: the first attempt fails, Retry succeeds |

### Insights & Reports (mock mode)

| Frames | Screen | How to reach it |
|---|---|---|
| 08-01 | `/insights/overview` | Home → Insights. October (this month) opens first; September is the other tab |
| 08-02 | `/insights/compare` | Compare months |

October follows the mock transactions and the Home totals, so an expense added anywhere (e.g. a receipt) shows here.

### Stocks & Gold (mock mode)

Sample quotes from 28 Oct 2026, never live.

| Frames | Screen (`/markets/…`) | How to reach it |
|---|---|---|
| 09-01 | `overview` | Home → Markets |
| 09-02, 09-03 | `stock` | Tap COMI or FWRY (no price history supplied → compact "history unavailable" state) |
| 09-04 | `gold` | Tap a karat row (18K, 21K, 24K) or Explore gold prices. Switch karats in the top tabs and 1W–1Y under Price trend |
| 09-05 | `unavailable` | The refresh icon on Markets: the first refresh fails, Retry succeeds |

---

## 3. Folder structure (`src/`)

```
src/
├── app/            Expo Router routes — thin files that re-export a screen
├── screens/        One file per screen (all layout, state and logic for that screen)
├── components/     Reusable UI, atomic design (see §4)
│   ├── atoms/
│   ├── molecules/
│   ├── organisms/
│   └── templates/
├── theme/          Design tokens: colors, typography, spacing, radii, shadows, gradients
├── strings/        ALL user-facing text, grouped by feature (auth, dashboard, sms, transactions, common, validation, categories)
├── constants/      Non-text app constants (currency, code length, resend cooldown, password rules)
├── navigation/     routes.ts — every route path (ROUTES.auth.login, ROUTES.app.home…)
├── services/       The ONLY data entry points screens use (auth, dashboard, sms, transaction, voice, salary, budget, savings)
├── mocks/          Fake data (mocks/data) + in-memory service implementations (mocks/services)
├── store/          Zustand stores (sessionStore = signed-in user, smsReviewStore = SMS review in progress, transactionDraftStore / transactionFilterStore = section 03 forms, voiceEntryStore = voice entry in progress: transcript and one draft per transaction heard, salaryPlanDraftStore = salary setup ↔ schedule, receiptScanStore = receipt being scanned and reviewed)
├── hooks/          Reusable hooks (useGoBack, useHardwareBack, useCountdown, useTabParam, useServiceData…)
├── types/          Shared domain types (auth, dashboard, sms, transaction)
└── utils/          Pure helpers (formatters, validators, AppError / getErrorMessage)
```

### Rules — never hard-code these in screens or components

| Need | Use |
|---|---|
| A color, font size, spacing, radius, shadow | `@theme/index` → `colors`, `typography`, `spacing`, `radii`, `shadows` |
| Any text the user sees | `strings.<feature>.<key>` from `@/strings` (dynamic text is a function: `strings.common.resendCodeIn(30)`) |
| A route path | `ROUTES.<group>.<screen>` from `@/navigation/routes` |
| A fixed number / rule | `@/constants/app` |
| Data from the backend | a service in `@/services/*` — never import from `@/mocks` in a screen (only exception: on-screen QA hints like the demo login text) |
| A user-facing error message | `getErrorMessage(error)` from `@/utils/errors` |
| Back button behavior | `useGoBack(fallbackRoute)` / `useHardwareBack(handler)` from `@/hooks/useBackNavigation` |

---

## 4. Component library (atomic design)

Layering rule: **atoms** import only atoms · **molecules** import only atoms · **organisms** may use molecules, atoms and other organisms · **templates** are page shells. Every layer has an `index.ts` barrel.

Before building any UI, look here first — extend an existing component instead of creating a near-duplicate.

### Atoms (26)
`Avatar` · `Button` (primary / outline / danger / link / dangerLink, sizes md / sm) · `CalendarDay` (one day of the date picker) · `Card` (default / brand gradient) · `ChartBar` · `Checkbox` · `Chip` (info / success / error / warning, optional icon) · `Divider` · `Fab` · `Icon` (lucide, named set) · `IconBadge` (brand / error) · `IconButton` · `IconTile` · `Input` (label, hint, error, icons, multiline) · `OtpDigitBox` · `ProgressBar` (brand / danger) · `ProgressRing` · `Radio` · `SegmentedControl` (sliding highlight; `scrollable` inside scrolling content) · `SelectField` (tap-to-pick field, optional icon, hint / error line) · `ShutterButton` · `Skeleton` · `Switch` · `TabPanel` (animated body of the selected tab) · `Text` (`AppText`) · `Waveform`

### Molecules (30)
`ActionChip` · `AmountSummaryCard` (one big figure + header/children) · `BarChartColumn` · `BrandMark` · `CalendarMonth` (month grid with arrows; Saturday-first, min / max) · `DividedCard` (rows separated by dividers) · `DonutChart` · `EmailPreviewRow` · `FeedbackBanner` (info / success / error / warning) · `FieldRow` (side-by-side fields) · `InlineLoader` · `LegendItem` · `ListRow` (the universal row: settings, details, messages, quotes…) · `MonthTimeline` · `NotificationCard` · `OptionCard` (radio / checkbox) · `OtpCodeField` · `PageIntro` (heading + supporting line opening a form) · `ProfileSummary` · `ProgressSummary` · `QuickActionTile` · `ReceiptPreview` · `RecentSearchItem` · `RequirementList` (live rule checklist, e.g. password) · `SectionHeader` · `SkeletonRow` · `StatCard` · `StateSummary` (hero / compact, brand / error) · `TabBarItem` · `TranscriptCard` · `TrendChart`

### Organisms (29)
`ActionChipGroup` · `AmountEntryCard` · `BankMessageCard` (imported SMS in the messages list) · `BottomTabBar` · `BudgetProgressCard` · `CapturePanel` (receipt camera) · `ConfirmDialog` · `DatePickerField` (every date in the app: a field that opens the calendar, never typed) · `DateRangeCard` (From / To pickers that limit each other) · `DeleteTransactionDialog` · `DetailList` (key–value block) · `GroupedBarChartCard` · `IncomeExpenseChartCard` · `OptionList` · `ProgressItemCard` (budgets / goals) · `QuickActionsGrid` · `ReceiptPhotoPreview` (a picked photo: its receipt, or the unreadable-image state) · `RecentTransactions` · `ScreenHeader` · `SpendingBreakdownCard` · `StatCardRow` · `SummaryCard` · `SwitchListCard` (on/off settings rows) · `TransactionForm` (add / edit fields) · `TransactionGroupCard` · `TransactionHistory` (dated groups) · `TransactionItem` · `TransactionRecordCard` · `VoiceCaptureCard`

### Templates (1)
`ScreenLayout` — header (back / left / right slots, centered or start title) → optional pinned `toolbar` (e.g. tabs; `scrollKey` scrolls back to top when the tab changes) → keyboard-aware scroll body → optional sticky footer buttons and/or bottom tab bar.

**Tabbed screens** (e.g. Bank Messages): get the tab from `useTabParam(TAB_ORDER)`, put the `SegmentedControl` in `toolbar`, pass the tab as `scrollKey`, and wrap the tab's content in `<TabPanel index={…}>` so it slides in from the chosen side. Keep the footer and tab bar the same on every tab.

### Which components each upcoming section uses

| Figma section | Main building blocks |
|---|---|
| 03 Transactions ✅ | `SegmentedControl`, `Input` (search), `TransactionGroupCard`, `AmountEntryCard`, `SelectField`, `OptionList`, `DateRangeCard`, `TransactionRecordCard`, `ReceiptPreview`, `ConfirmDialog`, `RecentSearchItem` |
| 04 SMS Capture ✅ | `BankMessageCard`, `Input` (multiline), `OptionCard` (checkbox), `DividedCard` + `ListRow` (messages, steps), `FeedbackBanner` (warning), `OptionList`, `SelectField`, `StateSummary`, `TransactionRecordCard` |
| 05 Receipt Scanning ✅ | `CapturePanel`, `ReceiptPreview`, `OptionCard`, `DividedCard`, `StateSummary` (error tone) |
| 06 Voice Transactions ✅ | `VoiceCaptureCard`, `TranscriptCard`, `SegmentedControl`, `TransactionRecordCard` |
| 07 Budgets & Planning ✅ | `ProgressItemCard`, `SwitchListCard`, `AmountSummaryCard`, `ProgressSummary`, `ListRow` + `Switch`, `ProgressRing`, `MonthTimeline`, `OptionList` |
| 08 Insights & Reports ✅ | `SpendingBreakdownCard`, `GroupedBarChartCard`, `AmountSummaryCard`, `Chip` (trend icon) |
| 09 Stocks & Gold ✅ | `TrendChart`, `AmountSummaryCard`, `DividedCard` + `ListRow` (quotes), `SegmentedControl` (18K/21K/24K, 1W/1M/3M/1Y), `StateSummary` (compact) |
| 10 Notifications & Settings | `NotificationCard`, `ProfileSummary`, `DividedCard` + `ListRow` (+ `Switch` / `Radio` / chevron), `FieldRow`, `AmountSummaryCard` |
| 11 Shared States | `StateSummary`, `Skeleton`, `SkeletonRow`, `InlineLoader`, `DividedCard` |

**Known gaps (intentionally not componentized):** the decorative barcode on the receipt slip and the one-off "first use" illustration on the empty Home state — build those inside the screen when needed.

---

## 5. Connecting the backend — instructions

The app is already shaped so the backend can be plugged in **without touching any screen**. Everything currently runs on mocks; **keep the mocks** (they are used for testing).

### How data flows today

```
Screen ──► src/services/authService.ts ──► src/mocks/services/mockAuthService.ts
Screen ──► src/services/dashboardService.ts ──► src/mocks/data/dashboard.ts
```

Screens only ever import from `src/services/*`. The service file decides where the data comes from.

### Step by step

1. **Add the API base URL** as an Expo public env variable, e.g. in `frontend/.env.local` (git-ignored):
   ```
   EXPO_PUBLIC_API_URL=https://your-backend.example.com
   ```
   Read it with `process.env.EXPO_PUBLIC_API_URL`.

2. **Implement the real service** next to the existing one, keeping the **exact same method names, parameters and return types** as the mock. The contract the screens rely on:

   **`authService`** (`src/services/authService.ts`, types in `src/types/auth.ts`)

   | Method | Returns | Used by |
   |---|---|---|
   | `signUp({ fullName, email, password })` | `{ email }` | Sign up |
   | `verifySignUpCode(email, code)` | `AuthUser` (`{ fullName, email }`) — user is signed in after this | Verify email |
   | `resendSignUpCode(email)` | `void` | Verify email |
   | `logIn(email, password)` | `AuthUser` | Log in |
   | `requestPasswordReset(email)` | `{ email }` | Forgot password |
   | `verifyResetCode(email, code)` | `{ email }` | Check email |
   | `resendResetCode(email)` | `void` | Check email |
   | `resetPassword(email, newPassword)` | `{ email }` | Set new password |

   **`dashboardService`** (`src/services/dashboardService.ts`, types in `src/types/dashboard.ts`)

   | Method | Returns |
   |---|---|
   | `getSummary()` | `DashboardSummary` |

   > ⚠️ `getSummary()` is **synchronous** today because the mock is. A real request is async — change it to `async getSummary(): Promise<DashboardSummary>` and give `DashboardScreen` a loading state (`SkeletonRow` / `InlineLoader`) and an error state (`StateSummary` with `tone="error"`).

3. **Errors:** when the backend returns a message that is safe to show the user, throw `new AppError(message)` (from `src/utils/errors.ts`). Screens already display it via `getErrorMessage(error)`; anything else shows the generic "Something went wrong" text.

4. **Switch the service over** — change the single export line in the service file, e.g.:
   ```ts
   // src/services/authService.ts
   export const authService = httpAuthService; // was: mockAuthService
   ```
   To keep testing on mocks, just point it back. Do **not** delete `src/mocks/`.

5. **Auth session / tokens:** the signed-in user is stored in `src/store/sessionStore.ts` (`signIn(user)`), and the root layout (`src/app/_layout.tsx`) uses it to guard the `(auth)` and `(app)` route groups. If the backend returns an access token, add it to this store (and persist it with `expo-secure-store` if sessions should survive app restarts).

6. **New endpoints for future screens:** add a new file in `src/services/` (e.g. `transactionsService.ts`) with its types in `src/types/`. Optionally add matching fake data in `src/mocks/` so the screen can be built and tested before the endpoint exists.

7. **Verify:** `npx expo lint`, `npx tsc --noEmit`, `npm test`, then run through sign-up → verify → home, log in (right and wrong password) and the forgot-password flow.

---

## 6. Navigation & back button

- Routes live in `src/app/` and are listed in `src/navigation/routes.ts` — add new screens to both.
- Navigate with `router` from `@/navigation/router` (not `expo-router`): it ignores a second tap within 400 ms, so a double-tap opens or closes one screen, not two.
- Use `useGoBack(ROUTES.x.y)` for header back buttons: it goes back when there is history and otherwise falls back to the given route (deep links, web refresh).
- Use `useHardwareBack(handler)` when the Android back button must do something custom (e.g. "Password updated" always returns to Login) It only listens while its screen is focused, so screens pushed on top keep the normal back.
- In multi-step flows, `router.replace` a step that should not be returned to (SMS: Import → Processing → Review), so the plain back arrow and Android back already land on the right screen.
- After sign-in, the auth screens are removed from history by the guarded route groups, so back can never return to Login from inside the app.
