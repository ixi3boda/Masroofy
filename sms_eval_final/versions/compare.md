# SMS v1 model: version comparison

All three are scored by `sms_eval_final/evaluate.py` on `sms_dataset_2200.jsonl` (scikit-learn 1.7.2).

- **v1**: the original `sms_eval_final/sms_model.py`.
- **v2**: v1 plus rule-layer fixes (dates, currency stuck to amounts, number candidates, Arabic/Latin token split), new keyword cues, and cues read from the first line only.
- **v3**: v2 plus a second-stage type model (the word before the other party and before the amount) blended 50/50 with the text model; a separate 0.2 confidence cutoff for `account_last4`; and a channel model that skips the first-line-only cues. This is the version in `sms_eval_final/`.

Splits: `random` = formats seen in training (optimistic); `unseen_wording` / `unseen_sender` = held-out templates / senders; `real_formats` = trained on made-up senders, tested on real bank formats.

Field scores (type ... account_last4) count only messages the model accepted as transactions. v3 accepts more real transactions than v1, so a field can drop slightly because harder messages are now included in its count.

## random

| metric | v1 | v2 | v3 | v3 − best of v1/v2 |
|---|---|---|---|---|
| tx_f1 | 0.999 | 0.999 | 0.999 | -0.000 |
| non_tx_rejected | 0.999 | 1.000 | 1.000 | +0.000 |
| full_record_exact | 0.749 | 0.942 | 0.943 | +0.001 |
| type | 0.989 | 0.989 | 0.989 | -0.000 |
| amount | 0.971 | 1.000 | 1.000 | +0.000 |
| currency | 0.948 | 1.000 | 1.000 | +0.000 |
| fee | 0.989 | 0.989 | 0.989 | -0.000 |
| balance_after | 0.983 | 0.998 | 0.998 | +0.000 |
| merchant | 0.912 | 0.969 | 0.969 | +0.000 |
| channel | 0.994 | 0.995 | 0.997 | +0.001 |
| datetime | 0.908 | 0.999 | 0.999 | +0.000 |
| account_last4 | 0.984 | 1.000 | 1.000 | +0.000 |

## unseen_wording

| metric | v1 | v2 | v3 | v3 − best of v1/v2 |
|---|---|---|---|---|
| tx_f1 | 0.864 | 0.943 | 0.943 | +0.000 |
| non_tx_rejected | 0.687 | 0.895 | 0.895 | +0.000 |
| full_record_exact | 0.440 | 0.530 | 0.539 | +0.009 |
| type | 0.824 | 0.809 | 0.826 | +0.002 |
| amount | 0.963 | 0.996 | 0.996 | +0.000 |
| currency | 0.937 | 0.999 | 0.999 | +0.000 |
| fee | 0.983 | 0.988 | 0.988 | +0.000 |
| balance_after | 0.894 | 0.922 | 0.922 | +0.000 |
| merchant | 0.763 | 0.815 | 0.815 | +0.000 |
| channel | 0.927 | 0.939 | 0.948 | +0.009 |
| datetime | 0.960 | 0.999 | 0.999 | +0.000 |
| account_last4 | 0.948 | 0.940 | 0.953 | +0.005 |

## unseen_sender

| metric | v1 | v2 | v3 | v3 − best of v1/v2 |
|---|---|---|---|---|
| tx_f1 | 0.928 | 0.938 | 0.938 | +0.000 |
| non_tx_rejected | 0.819 | 0.885 | 0.885 | +0.000 |
| full_record_exact | 0.375 | 0.447 | 0.465 | +0.019 |
| type | 0.852 | 0.865 | 0.884 | +0.019 |
| amount | 0.962 | 0.990 | 0.990 | +0.000 |
| currency | 0.938 | 0.993 | 0.993 | +0.000 |
| fee | 0.977 | 0.981 | 0.981 | +0.000 |
| balance_after | 0.875 | 0.889 | 0.889 | +0.000 |
| merchant | 0.629 | 0.785 | 0.785 | +0.000 |
| channel | 0.922 | 0.922 | 0.927 | +0.005 |
| datetime | 0.915 | 0.999 | 0.999 | +0.000 |
| account_last4 | 0.828 | 0.829 | 0.837 | +0.008 |

## real_formats

| metric | v1 | v2 | v3 | v3 − best of v1/v2 |
|---|---|---|---|---|
| tx_f1 | 0.866 | 0.912 | 0.912 | +0.000 |
| non_tx_rejected | 0.657 | 0.793 | 0.793 | +0.000 |
| full_record_exact | 0.151 | 0.209 | 0.255 | +0.046 |
| type | 0.817 | 0.775 | 0.823 | +0.006 |
| amount | 0.918 | 0.984 | 0.984 | +0.000 |
| currency | 0.877 | 0.984 | 0.984 | +0.000 |
| fee | 0.985 | 0.978 | 0.978 | -0.006 |
| balance_after | 0.765 | 0.752 | 0.752 | -0.013 |
| merchant | 0.451 | 0.505 | 0.505 | +0.000 |
| channel | 0.924 | 0.888 | 0.885 | -0.039 |
| datetime | 0.861 | 0.997 | 0.997 | +0.000 |
| account_last4 | 0.765 | 0.786 | 0.819 | +0.033 |

## Average full-record exact over the three held-out splits

| v1 | v2 | v3 |
|---|---|---|
| 0.322 | 0.395 | 0.420 |

## Where v3 is still below v1 on real formats

Compared on the 700 real transactions both v1 and v3 accept:

- **fee:** identical (0.984 vs 0.984). The headline gap comes only from the different message counts.
- **balance_after:** 0.769 vs 0.771. v3 is worse on 21 messages and better on 19.
- **channel:** 0.901 vs 0.923. v3 is worse on 15 messages. 10 are Vodafone Cash cash-outs, which v3 now correctly types as `atm_withdrawal` and so labels channel `atm`; the gold label says `wallet`. 3 are Banque Misr transfers written `التحويل اللحظي`. Catching that wording fixed them but lowered rejection of non-transactions on unseen wording, so it was left out. 13 more channel errors are on NBE incoming transfers that v1 rejected entirely.

Per-sender breakdowns are in each version's `eval_report.txt`.

## v3 retrained on the rebuilt dataset (current model)

The model in `sms_eval_final/` is v3 plus one rule (a number written with a leading zero is never an amount),
retrained on the rebuilt dataset: 3,707 messages from 122 senders (`sms_dataset.jsonl`, made by
`augment_dataset.py`). The test sets differ from the 2,200-message ones above, so the numbers are not a strict
comparison. Full table in `sms_eval_final/README.md` ("Results (v3)") and `sms_eval_final/eval_report.txt`.

| real_formats | v3 (2,200 messages) | v3 retrained (3,707 messages) |
|---|---|---|
| tx_f1 | 0.912 | 0.938 |
| non_tx_rejected | 0.793 | 0.930 |
| full_record_exact | 0.255 | 0.394 |
| merchant | 0.505 | 0.691 |

The new real-formats test includes the `approximate` senders, whose wording is guessed, so it is optimistic.
