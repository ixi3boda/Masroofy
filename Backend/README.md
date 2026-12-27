# Masroofy Backend

Spring Boot 3.5 (Java 17) API for the Masroofy mobile app (React Native). This module covers **authentication and authorization**
(screens 01-01 to 01-08).

- **Firebase Authentication** stores the credentials (password hashing, sign-in, ID and refresh tokens).
- **PostgreSQL**, accessed with **JdbcTemplate**, stores the `users` profile and the one-time `auth_codes`.
- **Flyway** creates the schema (`src/main/resources/db/migration`).

## Project layout

```
src/main/java/com/masroofy/backend
├── config/       Firebase, Security, CORS, Clock, typed @ConfigurationProperties
├── controller/   AuthController, UserController (REST endpoints only)
├── dto/
│   ├── request/  Validated request bodies
│   └── response/ Response bodies sent to the app
├── service/      AuthService, AuthCodeService, PasswordPolicy, EmailService (+ SMTP / log implementations)
├── repository/   JdbcTemplate repositories (UserRepository, AuthCodeRepository)
├── model/        Entities (User, AuthCode, AuthCodePurpose)
├── exception/    ErrorCode, ApiException, ErrorResponse, GlobalExceptionHandler
├── security/     FirebaseTokenFilter, AuthenticatedUser, ErrorResponseWriter
├── firebase/     FirebaseIdentityClient (Admin SDK + Auth REST API)
└── util/         EmailUtils (normalise and mask), SecureCodes (codes, tokens, HMAC)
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

Running it again replaces that user's accounts, transactions, transfers, budgets and stored SMS; other users are not
touched.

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

## SMS (04 / SMS Capture)

The app sends each bank or wallet SMS to the backend; the SMS model reads it; a transaction is kept as a **pending
transaction** until the user confirms it (it becomes a real transaction) or ignores it. All endpoints need the
Bearer token and only ever see the caller's own SMS (another user's id is `404`).

| Endpoint | What it does |
|---|---|
| `POST /api/v1/sms/parse` | Reads the SMS. A transaction is stored as `pending` → **201** with its `id`. OTPs, ads, declined / pending payments, reminders → **200** `transaction: false`, **not stored**. The same SMS text again → **200** with the row already stored (its current status); never stored twice. |
| `GET /api/v1/sms/pending?status=pending&limit=50` | The review list, newest first. `status`: `pending` (default), `confirmed`, `ignored` or `all`; `limit` 1–200. |
| `GET /api/v1/sms/pending/{id}` | One stored SMS. |
| `POST /api/v1/sms/pending/{id}/confirm` | Creates the transaction (`source: sms`) and marks the SMS `confirmed`, in one database transaction → **201** `{ pending, transaction }`. Confirming again → **200**, same transaction. Ignored SMS → **409**. |
| `POST /api/v1/sms/pending/{id}/ignore` | Marks it `ignored`; no transaction. Again → 200. Already confirmed → **409**. |

```jsonc
// POST /api/v1/sms/parse
{ "sender": "CIB", "body": "CIB: Purchase of EGP 850.00 at CARREFOUR using card **4821 on 28 Oct 2026 14:32" }
// 201, Location: /api/v1/sms/pending/{id}
{ "id": "…", "status": "pending", "transaction": true, "type": "debit", "direction": "OUT", "amount": "850.00",
  "currency": "EGP", "merchant": "CARREFOUR", "channel": "card", "date": "2026-10-28", "time": "14:32",
  "accountLast4": "4821", "account": { "id": "…", "name": "CIB Account" }, "confidence": 0.98 }

// POST /api/v1/sms/pending/{id}/confirm — only the category is required
{ "categoryKey": "groceries" }
// 201, Location: /api/v1/transactions/{transactionId}
{ "pending": { "id": "…", "status": "confirmed", "transactionId": "…", … },
  "transaction": { "id": "…", "type": "EXPENSE", "amount": "850.00", "title": "CARREFOUR", "source": "sms", … } }
```

Confirm takes the same optional fields as Add Transaction (`type`, `amount`, `title`, `accountId`, `date`, `time`,
`note`, `categoryKey` or `categoryId`); each one the app leaves out comes from the SMS:

- **type:** `EXPENSE` when money left (`direction: OUT`), `INCOME` when it arrived (`IN`). Type `other` has no
  direction, so the app must send `type`.
- **account:** the account whose card matched; without one the app must send `accountId`.
- **amount:** the SMS amount, **plus its fee** for an expense (what left the account). When the SMS currency is not
  the account's (a USD purchase on an EGP card), the app must send the amount the account was charged
  (`amount: CurrencyMismatch` otherwise).
- **title:** the merchant / person in the SMS, else the sender. **date/time:** the SMS's; without a date, when the
  SMS reached the backend.
- Then the Add Transaction rules apply (category kind, date not in the future, exchange rate, `audit_log`). One `400`
  lists everything still missing. The pending id is the transaction's `clientRequestId`, so a retry, or several
  confirms at once, create exactly one transaction.

Other details: `direction` is `OUT` for debit, transfer_out, atm_withdrawal, bill_payment and `IN` for credit,
transfer_in; money is a string with two decimals; absent fields are unknown. Errors: `400 VALIDATION_FAILED`,
`404 NOT_FOUND`, `409 PENDING_TRANSACTION_RESOLVED`, `503 SMS_MODEL_UNAVAILABLE` (model not running; nothing stored).

### Database (migration V6)

`pending_transactions`: the SMS as received (`body`, `sender`), what the model read (`model_type`, `direction`,
`amount`, `currency`, `fee`, `balance_after`, `merchant`, `channel`, `sms_date`, `sms_time`, `account_last4`,
`confidence`), the matched `account_id`, and the review (`status` pending / confirmed / ignored, `transaction_id`,
`resolved_at`). Flyway creates it at startup, locally and in Docker alike. The database rejects inconsistent rows:
only a confirmed row has a transaction, a resolved row has `resolved_at`, amounts are positive, and
`(user_id, body_sha256)` is unique so the same SMS cannot be stored twice. Deleting a user deletes their SMS.

The model runs as its own service, `sms-model` in `docker-compose.yml` (see `../Agents/sms/README.md`). It loads
the model once at startup; when its container exists the backend waits for it to be healthy (the dependency is
`required: false`, so `docker compose start backend` still works without it and only `POST /sms/parse` fails) and
calls it at `SMS_MODEL_URL` (`http://sms-model:8000` in Docker, `http://localhost:8001` when the backend runs outside
Docker).

## Voice entry (06 / Voice)

The app sends a sentence (typed, or the phone speech recognizer's text) to the backend; the **voice model** reads it
and the backend returns a draft. Nothing is stored until the user reviews the draft and confirms it, which saves a
normal transaction with `source: voice`. Unlike SMS there is **no pending table**: the draft lives in the app. Both
endpoints need the Bearer token.

| Endpoint | What it does |
|---|---|
| `POST /api/v1/voice/parse` | Reads the sentence (typed, or speech with the recognizer's other guesses and confidence) → **200** draft: `type`, `amount`, `currency`, `merchant`, `categoryKey` (the app's key), `date`, `time`, `note`, `transcript`, `needsReview`, `confidence`, `expenseCount`, `items`. **Nothing is stored.** No amount heard is not an error: `amount` is absent and `needsReview` contains it. |
| `POST /api/v1/voice/confirm` | The **same body and rules as `POST /api/v1/transactions`** (Add Expense / Add Income) → **201** + `Location`, the transaction with `source: voice`. The same `clientRequestId` again → **200**, same transaction; with different content → **409 `IDEMPOTENCY_KEY_REUSED`**. The voice model is not called. |

```jsonc
// POST /api/v1/voice/parse (typed)
{ "text": "صرفت 250 على groceries امبارح" }
// POST /api/v1/voice/parse (the phone's speech recognizer)
{ "text": "دفعت ١٥٠ جنيه في اوبر امبارح", "source": "speech",
  "alternatives": ["دفعت ١٥ جنيه في اوبر امبارح"], "speechConfidence": 0.87 }
// 200
{ "type": "EXPENSE", "amount": "250.00", "currency": "EGP", "categoryKey": "groceries", "date": "2026-12-05",
  "transcript": "صرفت 250 على groceries امبارح", "needsReview": [], "confidence": 0.75, "expenseCount": 1 }

// POST /api/v1/voice/confirm — the reviewed values
{ "clientRequestId": "6f1c0b9e-3d1a-4a57-9d55-0d3c2c8f4a10", "type": "EXPENSE", "amount": "250.00",
  "title": "Groceries", "categoryKey": "groceries", "date": "2026-12-05", "accountId": "…" }
// 201, Location: /api/v1/transactions/{id}
{ "id": "…", "type": "EXPENSE", "amount": "250.00", "title": "Groceries", "source": "voice", … }
```

Details:

- `text`: 1–1000 characters (the voice model's limit). Egyptian Arabic, English or a mix.
- `source`: `typed` (default) or `speech` (the phone's speech recognizer wrote `text`; the phone does
  speech-to-text, the voice model only reads text).
- Speech only (with `typed` → `400 VALIDATION_FAILED` on that field):
  - `alternatives`: the recognizer's other guesses, best first. At most 5, none blank, each at most 1000 characters.
    The model reads the guess that gives the most complete expense; `transcript` is the guess it used, which may
    differ from `text`.
  - `speechConfidence`: the recognizer's confidence in `text`, 0 to 1. Below 0.5 `needsReview` contains `amount`
    (in every item too). Ignored when another guess was used. Leave it out when the recognizer gives none (Android
    reports 0 or -1).
- Words like "yesterday" are resolved in the user's time zone. A date in the future is dropped (then `needsReview`
  contains `date`).
- Money is a string with two decimals; amounts that are not positive or too large are dropped.
- `categoryKey`: the voice model's categories mapped to the app's keys. `food_dining` → `dining`;
  `fuel` / `travel` → `transport`; `electronics` / `personal_care` → `shopping`;
  `bills_utilities` / `mobile_internet` / `subscriptions` → `bills`; `housing` → `rent`; anything else → `other`.
  An income → `otherIncome`.
- `needsReview` uses this API's field names. Several expenses in one sentence ("200 at Carrefour and 50 on Uber")
  → `expenseCount` > 1 and `items` holds each one; the top-level fields are the first one. Confirm each one
  separately, with its own `clientRequestId`.
- Errors: `400 VALIDATION_FAILED`, `401`, `422 FX_RATE_UNAVAILABLE` (confirm), and
  `503 VOICE_MODEL_UNAVAILABLE` (model not running; nothing stored, and confirm still works).

The model runs as its own service, `voice-model` in `docker-compose.yml` (see `../Agents/voice-model/README.md`),
like `sms-model`. The dependency is `required: false`, so without it only `POST /voice/parse` fails. The model is
text only (the phone does speech-to-text). The backend calls only its `POST /v1/expenses/parse-text` (rules extractor,
no LLM; `source`, and for speech `alternatives` / `speech_confidence`), at `VOICE_MODEL_URL`:
`http://voice-model:8000` in Docker, `http://localhost:8002` when the backend runs outside Docker. It never calls the
model's confirm, list or stats endpoints, so the model's own SQLite stays unused and transactions live only in
PostgreSQL. The backend's integration test uses the light image `../Agents/voice-model/Dockerfile.test` (no LLM
package).
