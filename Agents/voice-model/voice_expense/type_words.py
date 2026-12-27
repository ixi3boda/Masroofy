"""Words that say whether a phrase is money IN (income) or money OUT (expense), and what kind.

"ابويا اداني 500" (my dad gave ME 500) is income; "اديت البواب 50" (I gave the doorman 50) is an expense.
In Egyptian Arabic the direction is in the verb's ending:
    -ني / -لي / -ولي  ("to me")       -> money came to me      اداني, بعتلي, حولولي, رجعلي
    -ت / -ته / -تله   ("I did it")    -> money left me         اديت, بعتله, حولت, سلفته
English does the same with "me": "gave me" / "sent me" / "paid me" vs "gave" / "sent" / "paid".

Each cue gives a TYPE (what the app saves: income or expense) and a KIND (finer: why the money moved).
The app only knows income and expense; the kind is extra information for the draft, and kinds the app cannot
store well (loans, saving) add a warning.

Kinds ("received" in the table below is resolved to one of these by the rules):
    income:  salary, gift_in, transfer_in, refund, sale, loan_in, debt_back, other_income
    expense: purchase, gift_out, transfer_out, loan_out, debt_repay, saving

This module is data only (no imports from other rule modules), so numbers.py can add these verbs to
PAY_VERBS / INCOME_VERBS without an import cycle.
"""
from __future__ import annotations

from .normalize import fold_phrase

INCOME_KINDS = ("salary", "gift_in", "transfer_in", "refund", "sale", "loan_in", "debt_back", "other_income")
EXPENSE_KINDS = ("purchase", "gift_out", "transfer_out", "loan_out", "debt_repay", "saving")

# (words, type, kind, confidence). Verbs only: they decide the phrase and may start a new phrase in multi.py.
# Several spellings are listed because the phone's recognizer writes Egyptian Arabic in many ways.
_VERB_CUES: list[tuple[str, str, str, float]] = []


def _add(words: str, tx_type: str, kind: str, conf: float = 0.9) -> None:
    for w in words.split():
        _VERB_CUES.append((w.replace("_", " "), tx_type, kind, conf))


# --- income: someone gave / sent / paid / lent ME ------------------------------------------------------------
_add("اداني ادتني اداتني ادوني اديوني ادالي ادتلي ادولي اديولي ادهولي ادهالي ادهوني "
     "عطاني اعطاني عطتني اعطتني عطوني اعطوني اعطاني عطالي هاداني هادتني عيدني عيدتني عيدوني "
     "gave_me gives_me given_me", "income", "gift_in")
_add("بعتلي بعتتلي بعتولي بعتهولي بعتالي بعتهالي حولي حولتلي حولولي حوللي اتحولي اتحولتلي اتحوللي "
     "حولهالي حولهولي اتبعتلي sent_me transferred_me transferred_to_me wired_me", "income", "transfer_in")
_add("دفعلي دفعتلي دفعولي paid_me pays_me", "income", "other_income", 0.8)
_add("اتسلفت استلفت سلفني سلفتني سلفوني اقترضت استدنت borrowed lent_me loaned_me",
     "income", "loan_in")
_add("رجعلي رجعتلي رجعولي ردلي ردتلي ردولي سددلي سددولي paid_me_back paid_back_me", "income", "debt_back")
_add("استرجعت استردت استرديت refunded refund cashback", "income", "refund")
_add("بيعت بعنا sold", "income", "sale")
_add("كسبت كسبنا ربحت ربحنا طلعلي earned won", "income", "other_income")
# Generic "I received": the kind comes from the rest of the phrase (salary word, transfer word, bill, ...).
_add("قبضت قبضنا استلمت استلمنا جالي جاتلي جالنا وصلني وصلتني وصلتلي وصلنا نزلي نزللي received "
     "2abadt estalamt et7awelly", "income", "received")
_add("got_paid get_paid نزل_المرتب نزلي_المرتب", "income", "salary")
_add("جالي_تحويل وصلني_تحويل جالي_حواله", "income", "transfer_in")

# --- expense: I gave / sent / lent / repaid / saved ----------------------------------------------------------
_add("اديت اديته اديتها اديتهم اديتله اديتلها اديتلهم عطيت اعطيت اعطيته اعطيتها اتبرعت تبرعت "
     "gave donated", "expense", "gift_out")
_add("بعتله بعتلها بعتلهم بعتتله حولت حولتله حولتلها حولتلهم sent transferred wired", "expense", "transfer_out")
_add("سلفت سلفته سلفتها سلفتهم سلفتله سلفتلها اقرضت lent loaned", "expense", "loan_out")
_add("سددت سددته سددتها سددتله سددتلها رجعتله رجعتلها رجعتلهم رديتله رديتلها رجعتهوله "
     "paid_back repaid", "expense", "debt_repay")
_add("حوشت حوشنا ادخرت saved", "expense", "saving", 0.7)

# "بعت" is "I sold" or "I sent"; "خدت" is "I took (money)" or "I took (a taxi)". See transaction type rules.
AMBIGUOUS_SOLD_SENT = "بعت"
TOOK = {"خدت", "اخدت", "took"}

# Nouns: used only when the phrase has no verb cue. (words, kind)
_NOUN_CUES: list[tuple[str, str]] = []
for _w in ("مرتب المرتب مرتبي راتب الراتب راتبي salary paycheck mortab rateb".split()):
    _NOUN_CUES.append((_w, "salary"))
for _w in ("بونص مكافاه المكافاه حافز الحافز bonus commission عموله ارباح الارباح فوايد الفوايد عائد income "
           "freelance freelancing".split()):
    _NOUN_CUES.append((_w, "other_income"))
for _w in ("عيديه العيديه", "eidiya"):
    for _x in _w.split():
        _NOUN_CUES.append((_x, "gift_in"))
for _w in ("كاش_باك كاشباك استرداد مرتجع".split()):
    _NOUN_CUES.append((_w.replace("_", " "), "refund"))

SAVING_PLACES = {"حصاله", "الحصاله", "التوفير", "توفير", "الادخار", "ادخار", "savings", "piggy"}
TRANSFER_WORDS = {"تحويل", "التحويل", "حواله", "الحواله", "transfer", "instapay", "انستاباي", "انستا"}
# A receive verb with one of these is a bill that arrived: "جالي فاتورة الكهربا 500".
BILL_WORDS = {"فاتوره", "الفاتوره", "فاتوره", "قسط", "القسط", "غرامه", "الغرامه", "مخالفه", "bill", "invoice", "fine"}
RELATIVE_WORDS = {"اللي", "الي", "illi", "elly", "that", "which", "who"}

KIND_WARNINGS = {
    "loan_in": "This sounds like borrowed money (a loan). It is saved as income; check it.",
    "loan_out": "This sounds like money you lent. It is saved as an expense; check it.",
    "saving": "This sounds like saving money, not spending it. It is saved as an expense; check the type.",
}


def _index() -> tuple[dict[tuple[str, ...], tuple[str, str, float]], dict[tuple[str, ...], str]]:
    verbs: dict[tuple[str, ...], tuple[str, str, float]] = {}
    for words, tx_type, kind, conf in _VERB_CUES:
        verbs.setdefault(fold_phrase(words), (tx_type, kind, conf))
    nouns: dict[tuple[str, ...], str] = {}
    for words, kind in _NOUN_CUES:
        nouns.setdefault(fold_phrase(words), kind)
    return verbs, nouns


VERB_INDEX, NOUN_INDEX = _index()
MAX_CUE_LEN = max(len(k) for k in list(VERB_INDEX) + list(NOUN_INDEX))

# One-word verbs, for numbers.py (amount scoring) and multi.py (a verb starts a new phrase).
INCOME_VERB_FOLDS = {k[0] for k, v in VERB_INDEX.items() if len(k) == 1 and v[0] == "income"} | TOOK
EXPENSE_VERB_FOLDS = {k[0] for k, v in VERB_INDEX.items() if len(k) == 1 and v[0] == "expense"}
EXPENSE_VERB_FOLDS.add(AMBIGUOUS_SOLD_SENT)
