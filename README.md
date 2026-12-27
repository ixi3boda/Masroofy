<div align="center">

<img src="docs/screenshots/logo.png" width="88" alt="Masroofy logo">

# Masroofy · مصروفي

**Say it, paste it or type it, and your spending is tracked.**

A personal finance app built for Egypt that turns everyday Arabic and English into clean transactions.

![Tests](https://img.shields.io/badge/tests-1%2C403_passing-2ea44f)
![React Native](https://img.shields.io/badge/React_Native-Expo_58-1f6feb)
![Spring Boot](https://img.shields.io/badge/Spring_Boot-3.5-6db33f)
![Python](https://img.shields.io/badge/Python-FastAPI-009688)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169e1)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ed)

[See it work](#see-it-work) · [Architecture](#architecture) · [Results](#results-including-the-unflattering-ones) · [Run it](#run-it)

</div>

<table>
  <tr>
    <td><img src="docs/screenshots/home.png" width="250" alt="Home dashboard with monthly totals and quick actions"></td>
    <td><img src="docs/screenshots/voice-review.png" width="250" alt="One spoken sentence split into three transactions"></td>
    <td><img src="docs/screenshots/sms-messages.png" width="250" alt="Bank messages, one flagged as a possible duplicate"></td>
  </tr>
  <tr>
    <td align="center"><b>Your month at a glance</b></td>
    <td align="center"><b>One sentence, three transactions</b></td>
    <td align="center"><b>Bank SMS, duplicates caught</b></td>
  </tr>
</table>

## The problem

Expense trackers fail for a boring reason: nobody keeps typing in expenses. In Egypt there's a second one. A single
sentence can mix Egyptian Arabic, English and brand names, and bank messages come in dozens of formats.

Masroofy attacks both. You say *"دفعت 200 جنيه في كارفور و 50 جنيه في أوبر امبارح"*, and get two dated, categorised
expenses to confirm.

**One rule runs through the whole app: the AI drafts, you decide.** Nothing a model reads counts as spending until you
confirm it.

## See it work

These are real outputs from the models in this repo, trimmed to the main fields.

**🎙️ One sentence in, several transactions out**

> "I paid 100 at Carrefour, got 200 from freelance work and spent another 500 on Talabat"

| Type | Amount | Merchant | Category |
|---|---|---|---|
| Expense | EGP 100 | Carrefour | Groceries |
| Income | EGP 200 | – | Income |
| Expense | EGP 500 | Talabat | Food & Dining |

**💬 It knows which bank messages matter**

| Message | Result |
|---|---|
| `CIB: Purchase of EGP 850.00 at CARREFOUR using card **4821 on 28 Oct 2026 14:32` | ✅ EGP 850 · CARREFOUR · card 4821 · 28 Oct, 14:32 |
| `تم خصم 120.00 جنيه من بطاقتك المنتهية بـ 4821 عند UBER يوم 28/10/2026 09:05` | ✅ EGP 120 · UBER · card 4821 · 28 Oct, 09:05 |
| `Your OTP is 482913 for a purchase of EGP 850.00. Do not share it.` | 🚫 Not a transaction, even though it names a purchase and an amount |

## By the numbers

| | |
|---|---|
| **1,403** | automated tests passing across the app, backend and three AI services |
| **64** | app screens, built from **88** reusable components |
| **23** | REST endpoints, on a **12-table** PostgreSQL schema |
| **3,707** | labelled SMS from **122** senders in the training set |
| **~1.6 ms** | average time for the voice model to parse a sentence on a laptop, with no LLM |

## Architecture

```mermaid
flowchart LR
    U([User]) -->|speaks, types,<br/>pastes an SMS| APP[Mobile app<br/>React Native + Expo]
    APP <-->|REST + JWT| API[Backend<br/>Spring Boot 3.5]
    API <--> DB[(PostgreSQL 16)]
    API <--> FB[Firebase Auth]
    API -->|sentence| V[Voice service<br/>FastAPI]
    API -->|bank SMS| M[SMS service<br/>FastAPI + scikit-learn]
    R[Receipt scanner<br/>FastAPI + PaddleOCR]
    API -.->|next integration| R
```

Each model runs in its own container. If one goes down, the rest of the app keeps working, and the user gets a clear
message instead of a crash.

| Part | What it does | Built with |
|---|---|---|
| [`frontend/`](frontend) | The mobile app; voice uses the phone's own speech recognizer | React Native, Expo 58, TypeScript, Zustand |
| [`Backend/`](Backend) | Accounts, ledger, dashboard and the review flow | Java 17, Spring Boot 3.5, Flyway, Firebase Auth |
| [`Agents/voice-model/`](Agents/voice-model) | Sentence → transactions | FastAPI, rules plus a small trained classifier |
| [`Agents/sms/`](Agents/sms) | Bank SMS → transaction, or "ignore this" | FastAPI, scikit-learn |
| [`Agents/receipt_scanner/`](Agents/receipt_scanner) | Receipt photo → merchant, date, total and items | FastAPI, PaddleOCR, Tesseract |

## Engineering we're proud of

**Tapping Save twice never records it twice.** Every save carries a request ID backed by a unique database index, so a
retry on a bad connection returns the original transaction.

**The database refuses bad money.** Negative amounts, another user's account, mismatched currencies and one-sided
transfers are rejected by PostgreSQL itself, not only by application code.

**Totals that can't drift.** Balances are calculated from transactions, never stored, and the dashboard is read from a
single database snapshot, so its numbers always agree with each other.

**Security tested under attack.** Tests fire parallel wrong codes, resends and sign-ups at the API to prove the limits
hold. One-time codes are stored only as HMAC hashes, and passwords never reach our database.

**Tests against the real thing.** Integration tests start a real PostgreSQL and the real SMS and voice services in
containers. Only Firebase and email are mocked.

**A boring model that wins.** For voice we chose rules with a small classifier as backup instead of an LLM. It is fast,
runs on a CPU, has no per-request API fee, and its answers are easy to trace.

## Results, including the unflattering ones

A score is only useful if you know how it was measured, so here is both.

| Service | Tested on | Result |
|---|---|---|
| **SMS** | 2,462 messages modelled on real Egyptian senders, all **left out of training** | **0.94 F1** at spotting transactions · **99.9%** of amounts correct |
| **Voice** | 90 labelled sentences in Arabic, English and a mix | **96.7%** fully correct · **100%** of amounts correct |
| **Voice** | 24 sentences holding several transactions | **24 of 24** split correctly |
| **Receipts** | 22 receipts (4 real, 18 synthetic) | **90.9%** of totals correct · **every** wrong header field flagged for review |

**What these numbers don't say:**

- The SMS dataset is AI-written in the style of Egyptian senders, not collected from real phones, so real-world
  scores may be lower. Merchant names are the weak spot (69%), and in that same test only 39% of messages had *every*
  field right. That is why you review each one.
- The team wrote the voice sentences and used them while improving the rules, so read that score as an upper bound.
- Voice categories look strong at first: 88% on a deliberately hard test, using rules plus our classifier. When we removed
  every test item from the training data, that fell to 55%. We published both, and unsure guesses go to the user.
- 22 receipts is a small sample.

Full methodology: [SMS](Agents/sms/README.md) · [Voice](Agents/voice-model/docs/LIMITATIONS.md) ·
[Category classifier](Agents/voice-model/training/category_classifier/RESULTS.md) ·
[Receipts](Agents/receipt_scanner/outputs/benchmark/report.md)

## What's live today

| Feature | Status |
|---|---|
| Sign-up, email verification, login, password reset | ✅ App + backend |
| Dashboard, accounts, adding and listing transactions | ✅ App + backend |
| Bank SMS: read, review, confirm or ignore | ✅ App + backend + model |
| Voice and typed entry | ✅ App + backend + model |
| Receipt scanning | 🔧 The service works on its own; the app screens use sample data |
| Budgets, savings goals, insights, markets | 🎨 App screens built, on sample data |
| Editing and deleting transactions | 🎨 In the app's sample mode only |

<table>
  <tr>
    <td><img src="docs/screenshots/insights.png" width="250" alt="Spending breakdown by category"></td>
    <td><img src="docs/screenshots/budgets.png" width="250" alt="Category budgets with progress bars"></td>
    <td><img src="docs/screenshots/markets.png" width="250" alt="Egyptian stocks and gold, marked as sample prices"></td>
  </tr>
  <tr>
    <td align="center"><b>Insights</b></td>
    <td align="center"><b>Budgets</b></td>
    <td align="center"><b>Markets</b></td>
  </tr>
</table>

<sub>All screenshots come from the app's sample mode.</sub>

## Run it

**Just want to look around?** The app runs on sample data with no backend, no keys and no accounts. You need Node.js.

```bash
git clone https://github.com/ixi3boda/Masroofy.git
cd Masroofy/frontend
npm install
npx expo start
```

Press `w` to open it in the browser, then log in with `demo@masroofy.app` and `Passw0rd!`.

**Want the full stack?** You need Docker and your own Firebase project.

```bash
cd Masroofy/Backend
cp .env.example .env
```

Fill in `.env` and add your Firebase key ([`.env.example`](Backend/.env.example) walks you through it), then start
everything:

```bash
docker compose up -d --build
```

That gives you the database, the backend, and the SMS and voice services, with interactive API docs at
`http://localhost:8080/swagger-ui.html`. To point the app at the backend, follow
[`frontend/.env.example`](frontend/.env.example).

<details>
<summary><b>Run the tests</b></summary>

<br>

| Suite | Passing | Command |
|---|---|---|
| Backend | 410 | `./mvnw test` in `Backend/` (Docker must be running) |
| Mobile app | 199 | `npm test` in `frontend/` |
| Voice service | 550 | `pytest -q` in `Agents/voice-model/` |
| Receipt scanner | 221 | `pytest -q` in `Agents/receipt_scanner/` (1 more needs Tesseract) |
| SMS service | 23 | `python -m pytest -q` in `Agents/sms/` |

Counted by running every suite on 27 December 2026. Setup for each Python service is in its own README.

</details>

## What's next

- Connect the receipt scanner to the app
- Bring budgets, savings goals and insights onto the backend
- Measure the models on real, consented messages and receipts

## The team

Masroofy is a graduation project in Computer and Communications Engineering at the Faculty of Engineering, Alexandria
University (2026–2027). See [everyone who contributed](https://github.com/ixi3boda/Masroofy/graphs/contributors).
