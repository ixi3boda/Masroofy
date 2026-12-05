# Masroofy Backend

Spring Boot 3.5 (Java 21) API for the Masroofy mobile app (React Native). This module covers **authentication and authorization**
(screens 01-01 to 01-08).

- **Firebase Authentication** stores the credentials (password hashing, sign-in, ID and refresh tokens).
- **PostgreSQL**, accessed with **JdbcTemplate**, stores the `users` profile and the one-time `auth_codes`.
- **Flyway** creates the schema (`src/main/resources/db/migration`).
- **Market prices** for the savings screens (gold, silver, exchange rates, EGX stocks) are fetched three times a day
  and served without login. See [Market prices](#market-prices-gold-silver-currencies-egx-stocks).

## Project layout

```
src/main/java/com/masroofy/backend
├── config/       Firebase, Security, CORS, Clock, typed @ConfigurationProperties
├── controller/   AuthController, UserController, ... (REST endpoints only); MarketDataController, PricesController
├── fetch/        Market-price sources: AllRatesFetcher, GoldApiFetcher, TradingViewFetcher, StockFetcher
├── dto/
│   ├── request/  Validated request bodies
│   └── response/ Response bodies sent to the app
├── service/      AuthService, AuthCodeService, PasswordPolicy, EmailService (+ SMTP / log implementations);
│                 UpdateService / UpdateJob (market-price schedule), PriceHistory, MetalCalculator
├── repository/   JdbcTemplate repositories (UserRepository, AuthCodeRepository); Spring Data JPA for the
│                 market prices (LatestFxRateRepository, StockPriceRepository, MetalPriceRepository, PricePointRepository)
├── model/        Entities (User, AuthCode, AuthCodePurpose; FxRate, StockPrice, MetalPrice, PricePoint)
├── exception/    ErrorCode, ApiException, ErrorResponse, GlobalExceptionHandler
├── security/     FirebaseTokenFilter, AuthenticatedUser, ErrorResponseWriter
├── firebase/     FirebaseIdentityClient (Admin SDK + Auth REST API)
└── util/         EmailUtils (normalise and mask), SecureCodes (codes, tokens, HMAC)

src/main/resources
├── application.yml   settings (every value can come from an environment variable)
├── market.yml        market-price schedule and sources (imported by application.yml)
├── db/migration/     Flyway migrations
├── demo/             demo ledger (development only)
└── static/           prices page (/) and charts (/charts.html)
```

## Running with Docker (recommended)

Everything Docker-related lives in this `Backend/` folder. Run these commands from `Backend/`.

**New team member?** Follow the step-by-step guide at the top of [`.env.example`](.env.example). In short:

1. `cp .env.example .env` (`.env` is git-ignored, so everyone makes their own).
2. Get access to the team's Firebase project, then put the service-account key at
   `Backend/secrets/firebase-service-account.json` and the Web API key in `FIREBASE_WEB_API_KEY`.
3. Fill in `DB_PASSWORD` (anything) and `AUTH_CODE_SECRET` (`openssl rand -hex 32`).
   Keep `MAIL_PROVIDER=log` to read codes from `docker compose logs backend` instead of email.
4. Start everything:

```bash
docker compose up -d --build
```

- API: http://localhost:8080 (port is `BACKEND_PORT`)
- **Swagger UI: http://localhost:8080/swagger-ui.html**. Click **Authorize** and paste the `accessToken` from login.
- **Frontend API docs:** [../docs/frontend-api/](../docs/frontend-api/00-instructions-for-claude.md), instructions plus one file per API.
- OpenAPI JSON: http://localhost:8080/v3/api-docs
- PostgreSQL: `localhost:5432` (port is `DB_PORT`); data persists in the `db-data` volume.

| File | Purpose |
|---|---|
| `Backend/Dockerfile` | Multi-stage: Maven build, then a JRE runtime as a non-root user. amd64 and arm64. |
| `../Database/Dockerfile` | PostgreSQL 16, UTC. Flyway in the backend creates the tables. |
| `docker-compose.yml` | Runs both services (builds `.` and `../Database`). Every setting comes from `.env`; the Firebase key is a compose secret. |
| `.env.example` | Every variable, documented. |
| `scripts/smoke-test.sh` | End-to-end check of every endpoint against the running stack (needs `MAIL_PROVIDER=log`). |

## Running without Docker

```bash
export FIREBASE_CREDENTIALS_PATH=/path/to/service-account.json   # or FIREBASE_CREDENTIALS_BASE64=<base64 of the JSON>
export FIREBASE_WEB_API_KEY=your-web-api-key AUTH_CODE_SECRET=$(openssl rand -hex 32)
export DB_URL=jdbc:postgresql://localhost:5432/masroofy DB_USERNAME=masroofy DB_PASSWORD=masroofy
SPRING_PROFILES_ACTIVE=dev ./mvnw spring-boot:run
```

With the `dev` profile (or `MAIL_PROVIDER=log`), emails are not sent. The codes are printed to the log instead.

### Environment variables

| Variable | Required | Purpose |
|---|---|---|
| `FIREBASE_CREDENTIALS_PATH` / `FIREBASE_CREDENTIALS_BASE64` | one of them (or Application Default Credentials) | Service-account JSON |
| `FIREBASE_WEB_API_KEY` | yes | Firebase REST sign-in and token refresh |
| `FIREBASE_PROJECT_ID` | no | Overrides the project ID in the credentials |
| `DB_URL`, `DB_USERNAME`, `DB_PASSWORD` | yes | PostgreSQL |
| `AUTH_CODE_SECRET` | yes (32+ chars) | HMAC key for stored codes and tokens |
| `MAIL_PROVIDER` | no (`smtp`) | `smtp`, or `log` for development |
| `MAIL_HOST`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_FROM` | when `smtp` | SMTP server. Gmail: `smtp.gmail.com`, `587`, your address, and an [App Password](https://myaccount.google.com/apppasswords). `MAIL_FROM` empty = send as `MAIL_USERNAME`. The app refuses to start if `smtp` is chosen without credentials. |
| `CORS_ALLOWED_ORIGINS` | no | Comma-separated browser origins. Native apps do not need this; Expo web in development needs `http://localhost:8081`. |
| `SWAGGER_ENABLED` | no (`true`) | Set `false` to hide Swagger UI and `/v3/api-docs` |
| `MARKET_UPDATE_ON_STARTUP` | no (`true`) | Also fetch market prices once at startup (the schedule runs either way) |

## Tests

```bash
./mvnw test
```

Docker must be running. Database tests (repositories and the full sign-up → reset flow) run against a real
**PostgreSQL 16 started by Testcontainers**. Firebase and SMTP are mocked in tests; the live check against real
Firebase is `scripts/smoke-test.sh`.

## API (v1)

The base path is `/api/v1`. All bodies are JSON and all timestamps are ISO-8601 UTC.
Protected endpoints need the header `Authorization: Bearer <accessToken>`.

| Screen | Method & path | Auth | Success |
|---|---|---|---|
| 01-02 Create an account | `POST /auth/register` | – | `201` `RegisterResponse` |
| 01-03 Verify signup email | `POST /auth/email-verification/verify` | – | `200` `{email, emailVerified}` |
| 01-03 Resend code | `POST /auth/email-verification/resend` | – | `202` `CodeDispatchResponse` |
| 01-04 Log in | `POST /auth/login` | – | `200` `AuthTokensResponse` |
| (silent) | `POST /auth/token/refresh` | – | `200` `AuthTokensResponse` |
| Log out | `POST /auth/logout` | Bearer | `204` |
| 01-05 Forgot password / 01-06 Resend | `POST /auth/password/forgot` | – | `202` `CodeDispatchResponse` |
| 01-06 Check your email | `POST /auth/password/verify-code` | – | `200` `{resetToken, expiresInSeconds}` |
| 01-07 Set new password → 01-08 | `POST /auth/password/reset` | – | `200` `{message}` |
| Home header / profile | `GET /users/me` | Bearer | `200` `UserResponse` |
| 02-01 Home dashboard | `GET /dashboard?month=YYYY-MM&recentLimit=3` | Bearer | `200` `DashboardResponse` |
| 03 Add Transaction: account picker | `GET /accounts` | Bearer | `200` `AccountResponse[]` |
| 03 Add Transaction: category picker | `GET /categories?kind=expense\|income` | Bearer | `200` `CategoryResponse[]` |
| 03-06 → 03-14 Save / Retry | `POST /transactions` | Bearer | `201` `TransactionResponse` (+ `Location`); `200` on a repeated `clientRequestId` |
| 03-09 / 03-13 Transaction saved | `GET /transactions/{id}` | Bearer | `200` `TransactionResponse` |

### Request bodies

```jsonc
// POST /auth/register
{ "fullName": "Mariam Ali", "email": "mariam@example.com", "password": "Sunny-Nile9", "acceptedTerms": true }
// POST /auth/login
{ "email": "mariam@example.com", "password": "Sunny-Nile9" }
// POST /auth/email-verification/verify  and  POST /auth/password/verify-code
{ "email": "mariam@example.com", "code": "042517" }
// POST /auth/email-verification/resend  and  POST /auth/password/forgot
{ "email": "mariam@example.com" }
// POST /auth/password/reset
{ "resetToken": "<from verify-code>", "newPassword": "Fresh-Start7", "confirmPassword": "Fresh-Start7" }
// POST /auth/token/refresh
{ "refreshToken": "<from login>" }
```

### Response bodies

```jsonc
// UserResponse
{ "id": "uuid", "fullName": "Mariam Ali", "email": "mariam@example.com", "baseCurrency": "EGP",
  "locale": "en", "timezone": "Africa/Cairo", "emailVerified": true,
  "emailVerifiedAt": "2026-11-19T10:05:00Z", "createdAt": "2026-11-19T10:00:00Z" }   // phone omitted when null

// CodeDispatchResponse: show maskedEmail, draw codeLength boxes, disable "Resend" for resendAvailableInSeconds
{ "maskedEmail": "m***@example.com", "codeLength": 6, "expiresInSeconds": 600, "resendAvailableInSeconds": 60 }

// RegisterResponse
{ "user": { ...UserResponse }, "verification": { ...CodeDispatchResponse }, "verificationEmailSent": true }

// AuthTokensResponse: refresh before expiresIn (seconds) runs out
{ "accessToken": "...", "refreshToken": "...", "tokenType": "Bearer", "expiresIn": 3600, "user": { ...UserResponse } }
```

### Errors

Every error has the same shape. The app should switch on `code`, not on `message`.

```json
{
  "timestamp": "2026-11-19T10:00:00Z",
  "status": 400,
  "code": "WEAK_PASSWORD",
  "message": "The password does not meet the requirements.",
  "path": "/api/v1/auth/register",
  "fieldErrors": [ { "field": "password", "code": "NUMBER_OR_SYMBOL", "message": "Include a number or symbol" } ],
  "details": { "failedRules": ["NUMBER_OR_SYMBOL"] }
}
```

| Code | HTTP | When | Extra |
|---|---|---|---|
| `VALIDATION_FAILED` | 400 | Missing or invalid field, or terms not accepted | `fieldErrors` |
| `MALFORMED_REQUEST` | 400 | Body is not valid JSON | |
| `WEAK_PASSWORD` | 400 | Breaks 01-07 rules: `MIN_LENGTH`, `NUMBER_OR_SYMBOL`, `UPPERCASE`, `MAX_LENGTH`. (`COMMON_PASSWORD` and `NO_PERSONAL_INFO` were removed and are no longer sent) | `fieldErrors[].code` |
| `PASSWORDS_DO_NOT_MATCH` | 400 | `newPassword` ≠ `confirmPassword` | |
| `PASSWORD_REUSED` | 400 | The new password equals the current one | |
| `INVALID_CODE` | 400 | Wrong code | `details.remainingAttempts` |
| `INVALID_OR_EXPIRED_CODE` | 400 | No valid code. Ask for a new one. | |
| `INVALID_RESET_TOKEN` | 400 | Reset session expired or already used. Restart at 01-05. | |
| `INVALID_CREDENTIALS` | 401 | Wrong email or password | |
| `INVALID_REFRESH_TOKEN` | 401 | Refresh failed. Send the user to log in. | |
| `UNAUTHORIZED` | 401 | Missing, invalid, expired or revoked access token | |
| `EMAIL_NOT_VERIFIED` | 403 | Login or API call before verifying. Go to 01-03. | `details.maskedEmail` |
| `ACCOUNT_DISABLED` | 403 | Disabled in Firebase | |
| `EMAIL_ALREADY_IN_USE` | 409 | Sign-up with an existing email | |
| `EMAIL_ALREADY_VERIFIED` | 409 | Verify called again. Go to log in. | |
| `NOT_FOUND` | 404 | `GET /transactions/{id}`: no such transaction for this user | |
| `IDEMPOTENCY_KEY_REUSED` | 409 | `POST /transactions` with a `clientRequestId` already used for a different transaction | |
| `FX_RATE_UNAVAILABLE` | 422 | `POST /transactions` on an account whose currency has no exchange rate to the base currency | |
| `TOO_MANY_ATTEMPTS` | 429 | 5 wrong codes. The code is burned. | |
| `RESEND_COOLDOWN` | 429 | Asked for a new code within 60 s | `details.retryAfterSeconds`, `Retry-After` header |
| `RATE_LIMITED` | 429 | Firebase throttled sign-in | |
| `EMAIL_DELIVERY_FAILED` | 503 | SMTP failure | |
| `AUTH_PROVIDER_UNAVAILABLE` | 503 | Firebase unreachable or misconfigured | |
| `SERVICE_UNAVAILABLE` | 503 | Database unreachable (fails after 5 s) | |

### Security notes

- Passwords never touch the database. Codes and reset tokens are stored only as HMAC-SHA256 hashes.
  Each code is single-use, expires after 10 minutes and allows 5 attempts. Asking for a new code cancels the old one.
- Forgot password and resend give the same answer for unknown emails, so they do not reveal which emails have accounts.
  The 60 s cooldown is kept per email address (table `code_dispatches`, keyed by an HMAC of the email) and checked
  before the account lookup, so the second call answers `429` for unknown emails too.
- Concurrency: code checks and code issuing lock the user's row, so parallel guesses still count toward the
  5 attempts and parallel resends get one code. Sign-up takes a PostgreSQL advisory lock per email, so parallel
  sign-ups create one Firebase account; a failed sign-up's Firebase account is deleted with retries.
- Resetting the password signs the user out everywhere, and so does logout. Both raise the user's `session_version`
  (DB column and Firebase custom claim) and revoke Firebase refresh tokens. Access tokens and refresh tokens issued
  before that are rejected immediately, even one issued a moment earlier. Firebase's own check
  (`app.firebase.check-revoked`) works in whole seconds and misses those.
- `refreshToken` is opaque: the backend wraps Firebase's token as `<sessionVersion>.<HMAC>.<token>`.
- Users whose email is not verified are authenticated but cannot reach any data endpoint.

## Home dashboard (02-01)

`GET /api/v1/dashboard` returns everything the home screen shows, read from **one database snapshot** (a read-only
REPEATABLE READ transaction), so Total Expense, the budget's "spent" and the chart always agree.

| Query | Default | Meaning |
|---|---|---|
| `month` | current month | `YYYY-MM` in the user's time zone. Future months → `400`. |
| `recentLimit` | `3` | Recent transactions to return, `1`-`20`. |

```jsonc
{
  "period":   { "month": "2026-11", "label": "Nov 2026", "startDate": "2026-11-01", "endDate": "2026-11-30",
                "timezone": "Africa/Cairo", "asOf": "2026-11-25T10:00:00Z", "currentMonth": true },
  "baseCurrency": "EGP",
  "summary":  { "totalIncome": "30000.00", "totalExpense": "12450.00", "net": "17550.00" },   // "Total Salary" card = totalIncome
  "balance":  { "total": "39100.00", "unconvertedCurrencies": [],
                "accounts": [ { "id": "…", "name": "CIB Account", "type": "bank", "currency": "EGP", "cardLast4": "4821",
                                "balance": "20550.00", "balanceInBase": "20550.00" },
                              { "id": "…", "name": "Payoneer USD", "type": "e_wallet", "currency": "USD",
                                "balance": "300.00", "balanceInBase": "14550.00", "fxRate": "48.500000" } ] },
  "budget":   { "id": "…", "amount": "18000.00", "carriedOver": "0.00", "limit": "18000.00", "spent": "12450.00",
                "remaining": "5550.00", "usedPercent": 69, "alertThresholdPct": 80, "status": "ON_TRACK", "rollover": false },
  "recentTransactions": [
    { "id": "…", "type": "EXPENSE", "title": "Carrefour", "merchant": "Carrefour",
      "category": { "id": "…", "key": "groceries", "name": "Groceries" }, "account": { "id": "…", "name": "CIB Account" },
      "amount": "850.00", "signedAmount": "-850.00", "currency": "EGP", "amountInBase": "850.00",
      "date": "2026-11-24", "time": "12:38", "occurredAt": "2026-11-24T10:38:00Z" } ],
  "badges":   { "pendingReview": 1 }
}
```

Rules that keep the numbers accurate:

- **Money is a string** with two decimals. Parse it with a decimal type, never a float.
- **What counts:** only `confirmed`, non-deleted transactions. Transfers between the user's own accounts are neither
  income nor expense. Items waiting for review (SMS, receipt, voice) only show in `badges.pendingReview`.
- **Months use the user's time zone** (default Africa/Cairo); timestamps are stored in UTC.
- **Currencies:** totals are in the user's base currency, converting each transaction with the rate stored on it
  (`fx_rate_to_base`). Account balances are converted with the latest rate in `price_quotes` at `asOf`; an account
  whose currency has no rate is listed with no `balanceInBase` and named in `unconvertedCurrencies`.
- **Balances are computed** from the transactions (opening balance + money in − money out), never stored, so they
  cannot drift.
- **Budget:** the overall monthly budget in force for the month. `NEAR_LIMIT` from `alertThresholdPct`, `OVER` past
  100% (`remaining` goes negative). With `rollover`, unspent amounts of earlier months are added; overspending is not.
  `budget` is absent when the user has none.
- **Recent transactions:** newest first; a transfer appears once with `account` (from) and `toAccount`.
  `signedAmount` is absent for transfers. `category.key` is the app's category key (`groceries`, `salary`, …).

Absent fields: `null` values are left out of the response (`budget`, `fxRate`, `toAccount`, …).

### Database (migration V4)

`accounts`, `categories` (14 system categories with the app's keys), `transfers`, `transactions`, `budgets`,
`assets` and `price_quotes` (currency pairs such as `USD-EGP`). The database itself rejects inconsistent data:
amounts must be positive; a transaction must use an account of the same user **and** the same currency; a category
must be the user's or a system one and match income/expense; a transfer must be exactly one outgoing and one incoming
leg (checked at commit); one overall budget per month, starting on the 1st.

### Demo data (development only)

So the dashboard is never empty while the app is being built, the backend can fill accounts with two months of
realistic data. The data lives in one file, `src/main/resources/demo/demo-ledger.sql`, used by both the backend and the
script below. It has three profiles, so each demo account shows a different dashboard:

| Profile | Used for | This month |
|---|---|---|
| `standard` | new sign-ups, `load-demo-data.sh` (default) | the Figma frame, same as the app's mock: income 30,000, expense 12,450, CIB 20,550 + Cash 4,000, budget 18,000 (69%), recent Carrefour / Uber / Vodafone |
| `saver` | demo user 1 (`DEMO_USER_PROFILE`) | income 43,200, expense 10,065, CIB 43,830 + Cash 3,305, budget 15,000 (67%), recent Gourmet Egypt / Costa Coffee / Careem |
| `freelancer` | demo user 2 (`DEMO_USER2_PROFILE`) | income 34,125 (EGP + USD clients), expense 30,937.50, NBE 31,880 + Cash 3,350, budget 25,000 (123%, over), recent Talabat / Kiosk / InDrive |
| `student` | by hand (`load-demo-data.sh`) | income 11,000, expense 4,580, Banque Misr 15,685 + Cash 2,035, budget 6,000 (76%), recent KFC / Microbus / Kazyon |
| `family` | by hand (`load-demo-data.sh`) | income 62,000, expense 45,980, QNB 34,130 + Cash 4,890, budget 50,000 (91%, near the limit), recent Seoudi Market / Car wash / Abou El Sid |

Every profile also has a USD wallet (Payoneer USD) to show multi-currency.

| Setting (`.env`) | What it does |
|---|---|
| `DEMO_DATA_ENABLED=true` | At every start, creates or updates the demo users (`DEMO_USER_*`, `DEMO_USER2_*`) in **Firebase and PostgreSQL** (email already verified, linked by Firebase uid) and reloads their data, so the current month is always full. Log in with them right away. |
| `DEMO_DATA_FOR_NEW_USERS=true` | Every new sign-up also gets the demo data on their own account. |

Both are `false` unless set (see `application.yml`), so production never seeds. The demo users are shared by the team
because the Firebase project is shared; their data is replaced at every start of anyone's backend.
A restart reuses the existing Firebase users and only resets a password if it no longer matches the configured one.

To (re)load the data for any other existing account by hand:

```bash
./scripts/load-demo-data.sh you@example.com            # standard
./scripts/load-demo-data.sh you@example.com saver      # or freelancer / student / family
```

Running it again replaces that user's accounts, transactions, transfers and budgets; other users are not touched.

## Add Transaction (03-06 → 03-14)

Full spec, design choices and test list: [docs/add-transaction.md](docs/add-transaction.md). The app reaches the form
from Home's **"+"**, Home's "Add transaction" quick action, the SMS messages screen and "Add another" on the Saved
screen; all of them end in `POST /api/v1/transactions`.

```jsonc
// POST /api/v1/transactions
{ "clientRequestId": "6f1c0b9e-…", "type": "EXPENSE", "amount": "850.00", "title": "Carrefour",
  "categoryKey": "groceries", "date": "2026-11-26", "time": "11:51", "accountId": "…", "note": "Weekly groceries" }
// 201 Created, Location: /api/v1/transactions/{id}; the same fields as the dashboard's recentTransactions[] plus
// source, status, createdAt.
```

- **Amount** is positive with at most 2 decimals; `type` (`EXPENSE` / `INCOME`) gives the direction. The currency is
  the account's; `fx_rate_to_base` is fixed from `price_quotes` at the moment of the transaction.
- **Category:** `categoryKey` (the app's key) or `categoryId`, exactly one; its kind must match `type`.
- **Date** in the user's time zone, from 2000-01-01 to today. Without `time`: today → now, an earlier day → 12:00.
- **Retry is safe:** the same `clientRequestId` again returns the first transaction with `200`; the same id with a
  different transaction is `409 IDEMPOTENCY_KEY_REUSED`. A unique index makes this hold under concurrent requests.
- **Audit:** every create writes an `audit_log` row (`action = create`, `after` = the row as JSON) in the same
  database transaction.
- **Field errors** (`VALIDATION_FAILED`): `NotNull`, `Pattern`, `Positive`, `Digits`, `NotBlank`, `Size` (format),
  then `Invalid`, `InFuture`, `NotFound`, `KindMismatch` (checked against the database).
- **Accounts:** every user has a **Cash** account: V5 adds one to existing users without accounts, and new sign-ups
  get one from `DefaultAccountListener`. `GET /accounts` lists open accounts oldest first.

### Database (migration V5)

`audit_log` (entity doc `AUDIT_LOG`, with a CHECK that `create` has only `after`, `update` both, `delete` only
`before`); `transactions.client_request_id` with a unique index per user; the Cash backfill.

## Market prices (gold, silver, currencies, EGX stocks)

The backend fetches exchange rates for every currency, EGX stock prices and the EGX30 index, and gold and silver
prices at **09:00, 15:00 and 21:00 Cairo time** (and once at startup), saves them in PostgreSQL and serves them as
JSON. The schedule is a Spring `@Scheduled` cron with `zone = Africa/Cairo` (`app.update.*` in
`src/main/resources/market.yml`), so it is right whatever the server's timezone is, summer time included.
Run **one** copy of the backend: two copies would both run the schedule.

| What | Source (`fetch/`) |
|---|---|
| Exchange rates | `AllRatesFetcher`: AllRatesToday daily reference rate, free, no key |
| EGX stocks and EGX30 | `TradingViewFetcher` (today's prices), plus `StockFetcher` (Yahoo Finance and egx.com.eg) when they answer |
| Gold and silver | `GoldApiFetcher`: gold-api.com, US$ per ounce, turned into EGP per gram by `MetalCalculator` |

One failing source does not stop the others; `/api/status` shows how each did in the last run.

**Web pages** (no login): http://localhost:8080/ shows today's prices and a savings calculator;
http://localhost:8080/charts.html shows a chart of every item (1M / 3M / 6M / 1Y / All). The page's source code is
in the separate `prices-web` project (React + TypeScript); `static/` holds its build.

### Database (migration V6)

`fx_rates`, `stock_prices` and `metal_prices` hold the current price of each thing (one row per currency, per
ticker, and one for gold and silver; a price older than the saved one is ignored). Every saved price also goes into
`price_history`, one price per item per day: the day's latest, so the three runs of a day update the same point.
Nothing is fetched from the sources' history APIs: the history is what this backend has saved, day by day.
These four tables are JPA entities; Flyway creates them and Hibernate only validates them (`ddl-auto: validate`).

### API (all GET, no token needed; `date` in each answer is the day the price is for, YYYY-MM-DD)

| Path | Returns |
|---|---|
| `/api/prices` | the current price of everything, grouped as gold, silver, currencies, stocks (used by the web page) |
| `/api/fx/latest` | current rate of every currency |
| `/api/stocks/latest` | current price of every ticker and EGX30 |
| `/api/metals/latest` | current gold and silver prices together (404 before the first fetch) |
| `/api/history?kind=gold&item=21&from=&to=` | one item's price per day, oldest first (used by the charts) |
| `/api/status` | how each source did in the last update |

These paths are unversioned (not under `/api/v1`) because the prices page already calls them. As in the rest of
the API, `null` fields are left out of the JSON.

`/api/history`: `kind` is `gold`, `silver`, `currencies` or `stocks`; `item` is the key that `/api/prices` uses
(`24`, `21`, `18`, `pound`; `999`, `925`, `800`; `USD`, `EUR`, ...; `COMI.CA`, ..., `EGX30`). `from` and `to`
(YYYY-MM-DD) are optional; without `from` you get every saved day. Answer:
`[{"date":"2026-11-25","price":5341.2},{"date":"2026-11-26","price":5357.26}]`. Prices are EGP (per gram for gold
and silver, per coin for the pound, per 1 unit of a currency, per share; points for EGX30). An unknown `kind` gives
400.

`/api/fx/latest` item: `{"date":"2026-11-26","currency":"USD","buy":54.8438,"sell":54.8438,"source":"allratestoday","fetchedAt":"..."}`

### Exchange rates

Rates in EGP for **every currency** in the AllRatesToday daily reference rate (160+), per 1 unit of the currency
(also the yen), from `https://allratestoday.com/api/open/reference-rate` (`app.fx.allrates-url`). The answer is one
table per day, sampled at 16:00 London, with USD as the base, so EGP per 1 unit of X = value(EGP) / value(X). It is a
single median rate with no spread, so `buy` and `sell` are the same number. The table changes once a day, so the
three runs of a day usually save the same rates. Currencies that drop out of the table are deleted.

AllRatesToday says this is a reference rate, not the WM/Refinitiv fix or a regulated benchmark, and not for settling
financial instruments. Its terms: public pages that show the rates need a visible link to allratestoday.com (the
prices page has one).

### Gold and silver

    {"date":"2026-11-22","pricedAt":"2026-11-22T04:26:39",
     "gold":  {"ounceUsd":3539.0,"24":6122.67,"21":5357.33,"18":4592.0,"pound":42858.67},
     "silver":{"ounceUsd":41.08,"999":71.0,"925":65.74,"800":56.86},
     "usdEgp":53.81075,"usdEgpDate":"2026-11-19","source":"gold-api.com","fetchedAt":"..."}

World prices come from gold-api.com (`/price/XAU` for gold, `/price/XAG` for silver, US$ per troy ounce). They are
turned into EGP per gram with the newest USD rate (average of buy and sell): 24K = ounce x rate / 31.1035; 21K and
18K are 21/24 and 18/24 of that; the gold pound is 8 g of 21K. Silver 999, 925 and 800 are 99.9%, 92.5% and 80%
pure. These are world-market values: shop prices in Egypt are usually a little higher, and jewellery adds
workmanship. `pricedAt` is when gold-api.com last updated the gold price (Cairo time).
