#!/usr/bin/env python3
"""Clean the SMS dataset and add messages for what the model got wrong (2026-12-10 evaluation).

    python3 augment_dataset.py            # rewrites sms_dataset.jsonl and manifest.csv in place (run once)

The whole dataset is AI-written: the "fictional" rows use made-up senders, the "verified"/"approximate" rows
imitate real Egyptian bank and wallet formats. The real_formats test trains on the fictional rows and tests on the
imitations, so the new rows are FICTIONAL senders in NEW wording: they teach the missing concepts without copying
the formats the test checks.

What it does:
1. Drops exact duplicate messages (67, all promotions), keeping the first copy: a copy in both the training and the
   test folds made the random split look better than it is.
2. Adds rows (batch 21, provenance fictional, template_id "...|aug_*|...") for:
   not transactions, which the model took as money moving (85 of 411 in real_formats):
     money requests, withdrawals/transfers waiting for a PIN, money that WILL be credited or deducted,
     card and account notices that contain card or account numbers;
   transactions it missed or read wrongly:
     wallet transfers to and from a phone number (the recipient is the number, or the name when given),
     mobile recharges, cashback, credit card payments, one-line statement messages ("05OCT26 ... EGP 75.00-"),
     ATM withdrawals with a card, instant payments at a shop.
3. Adds the Egyptian banks, wallets, buy-now-pay-later / microfinance lenders, and shop and delivery apps
   (their order messages are not transactions: the bank or wallet reports the payment) the dataset lacked (batch 22, provenance approximate):
   their real wording is not public, so each gets one consistent guessed format, covering transactions and
   non-transactions (OTP, declined, due, requests, failed transfers).
Labels follow the existing conventions (see sms_dataset.jsonl): a wallet recipient is the phone number or the
name; a date without a year gives no datetime; a date without a time gives the date only; "no fee" gives fee 0.

Deterministic (seeded): running it again on the original files gives the same rows. It refuses to run twice.
"""
from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA, MANIFEST = HERE / "sms_dataset.jsonl", HERE / "manifest.csv"   # renamed from *_2200: the count changes
SEED = 20261210
PER_TEMPLATE = 6

SENDERS_BANK = ["NileBank", "Luxor Bank", "Giza Finance", "SphinxCard"]
SENDERS_WALLET = ["Pharos Pay", "Cairo Wallet", "DeltaPay", "Sinai Pay"]
NAMES_AR = ["أحمد سمير", "منى عادل", "يوسف الشناوي", "سارة فتحي", "كريم عبد الله", "هبة مصطفى", "عمر الدسوقي",
            "نهى جمال", "مصطفى رزق", "دينا حسن", "طارق البنا", "إسراء منصور"]
NAMES_EN = ["Ahmed Samir", "Mona Adel", "Youssef El Shennawy", "Sara Fathy", "Karim Abdallah", "Heba Mostafa",
            "Omar El Desouky", "Noha Gamal", "Mostafa Rizk", "Dina Hassan", "Tarek El Banna", "Esraa Mansour"]
SHOPS = ["KAZYON NASR CITY", "SEOUDI ZAMALEK", "ELEZABY PHARMACY", "CILANTRO DOKKI", "RADIOSHACK MAADI",
         "GOURMET NEW CAIRO", "ZARA CITY STARS", "B.LABAN TAGAMOA", "MAHMOUD ABAZA", "TOTAL ENERGIES 90ST"]
SERVICES = ["Netflix", "Spotify", "Shahid VIP", "Anghami Plus", "Google One"]
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
AR_DIGITS = str.maketrans("0123456789.,", "٠١٢٣٤٥٦٧٨٩٫٬")

EMPTY = {"is_transaction": False, "type": None, "amount": None, "currency": None, "fee": None, "balance_after": None,
         "merchant": None, "channel": None, "datetime": None, "account_last4": None}


def tx(type_, amount, channel, currency="EGP", fee=None, balance=None, merchant=None, when=None, last4=None):
    return {"is_transaction": True, "type": type_, "amount": round(amount, 2), "currency": currency, "fee": fee,
            "balance_after": balance, "merchant": merchant, "channel": channel, "datetime": when,
            "account_last4": last4}


class Gen:
    """Random values that end up both in the message and in its label."""

    def __init__(self, rng: random.Random):
        self.r = rng

    def amount(self, lo=20, hi=9000, cents=True):
        return round(self.r.uniform(lo, hi), 2) if cents and self.r.random() < 0.6 else float(self.r.randint(lo, hi))

    def money(self, v, comma=None):
        """150 -> '150.00' or '150'; 1500 -> '1,500.00' sometimes."""
        comma = self.r.random() < 0.4 if comma is None else comma
        whole = v == int(v) and self.r.random() < 0.5
        s = f"{v:,.0f}" if whole and comma else f"{v:.0f}" if whole else f"{v:,.2f}" if comma else f"{v:.2f}"
        return s

    def phone(self):
        return "01" + self.r.choice("0125") + "".join(self.r.choice("0123456789") for _ in range(8))

    def last4(self):
        return "".join(self.r.choice("0123456789") for _ in range(4))

    def ref(self):
        return "".join(self.r.choice("0123456789") for _ in range(self.r.randint(8, 12)))

    def date(self):
        """(day, month, year, hour, minute)"""
        return self.r.randint(1, 28), self.r.randint(1, 12), 2026, self.r.randint(0, 23), self.r.randint(0, 59)

    def pick(self, xs):
        return self.r.choice(xs)


def iso(d, mo, y, h=None, mi=None):
    return f"{y:04d}-{mo:02d}-{d:02d}" + (f"T{h:02d}:{mi:02d}:00" if h is not None else "")


# Each template: (category, language, sender pool, function(Gen, sender) -> (sms, expected)).
TEMPLATES = []


def template(category, lang, senders):
    def wrap(fn):
        TEMPLATES.append((category, lang, senders, fn))
        return fn
    return wrap


# ---------------------------------------------------------------- not transactions
@template("aug_request", "en", SENDERS_WALLET)
def _(g, s):
    return f"{s}: {g.pick(NAMES_EN)} asked you for EGP {g.money(g.amount())}. Approve or reject the request in the app.", EMPTY


@template("aug_request", "ar", SENDERS_WALLET)
def _(g, s):
    return f"{s}: {g.pick(NAMES_AR)} بعتلك طلب فلوس بـ {g.money(g.amount())} جنيه. افتح التطبيق عشان توافق أو ترفض.", EMPTY


@template("aug_request", "mix", SENDERS_WALLET)
def _(g, s):
    return f"{s} | Payment request من {g.pick(NAMES_EN)} بقيمة {g.money(g.amount())} ج.م - الطلب مستني موافقتك.", EMPTY


@template("aug_request", "ar", SENDERS_BANK)
def _(g, s):
    return (f"{s}: وصلك طلب دفع بمبلغ {g.money(g.amount())} جنيه من {g.pick(NAMES_AR)} على رقم {g.phone()}. "
            f"لن يتم خصم أي مبلغ إلا بعد موافقتك."), EMPTY


@template("aug_pending", "ar", SENDERS_WALLET)
def _(g, s):
    return (f"{s}: لتأكيد سحب {g.money(g.amount(100, 15000))} جنيه من محفظتك ادخل الرقم السري خلال 5 دقائق. "
            f"رقم الطلب {g.ref()}"), EMPTY


@template("aug_pending", "en", SENDERS_WALLET)
def _(g, s):
    return f"{s}: You started a transfer of EGP {g.money(g.amount())} to {g.phone()}. Enter your PIN to confirm. Ref {g.ref()}", EMPTY


@template("aug_pending", "ar", SENDERS_BANK)
def _(g, s):
    return (f"{s}: طلب تحويل {g.money(g.amount())} ج.م من حسابكم رقم {g.last4()} في انتظار التأكيد بالكود المرسل. "
            f"المبلغ لسه ماتخصمش."), EMPTY


@template("aug_pending", "en", SENDERS_BANK)
def _(g, s):
    return (f"{s}: Cash withdrawal code for EGP {g.money(g.amount(200, 8000), comma=False)} is {g.r.randint(100000, 999999)}. "
            f"Use it at any ATM within 30 minutes."), EMPTY


@template("aug_future", "en", SENDERS_BANK)
def _(g, s):
    return (f"{s}: A refund of EGP {g.money(g.amount())} from {g.pick(SHOPS)} will be credited to card **{g.last4()} "
            f"within 14 working days."), EMPTY


@template("aug_future", "ar", SENDERS_BANK)
def _(g, s):
    return f"{s}: سيتم إضافة مبلغ {g.money(g.amount())} جنيه لحسابكم رقم {g.last4()} خلال 3 أيام عمل.", EMPTY


@template("aug_future", "ar", SENDERS_BANK + SENDERS_WALLET)
def _(g, s):
    d, mo, y, _, _ = g.date()
    return (f"{s}: سيتم خصم {g.money(g.amount(50, 600))} ج.م يوم {d:02d}/{mo:02d}/{y} لتجديد اشتراك {g.pick(SERVICES)} "
            f"من بطاقتك المنتهية بـ {g.last4()}."), EMPTY


@template("aug_future", "en", SENDERS_WALLET)
def _(g, s):
    return f"{s}: EGP {g.money(g.amount())} from {g.pick(NAMES_EN)} is on its way and will reach your wallet within 24 hours.", EMPTY


@template("aug_notice", "ar", SENDERS_BANK)
def _(g, s):
    return f"{s}: تمت إضافة بطاقتك المنتهية بـ {g.last4()} إلى Google Wallet بنجاح. يمكنك الآن الدفع بالموبايل.", EMPTY


@template("aug_notice", "en", SENDERS_BANK)
def _(g, s):
    d, mo, y, _, _ = g.date()
    return f"{s}: Card ending {g.last4()} was added to Apple Pay on {d:02d}/{mo:02d}/{y}. Not you? Call us now.", EMPTY


@template("aug_notice", "ar", SENDERS_BANK)
def _(g, s):
    d, mo, y, _, _ = g.date()
    return (f"{s}: نحيطكم علماً بأن حسابكم رقم {g.last4()} سيتم إيقافه بتاريخ {d:02d}/{mo:02d}/{y} لعدم الاستخدام. "
            f"برجاء التوجه لأقرب فرع لتفعيله."), EMPTY


@template("aug_notice", "en", SENDERS_BANK)
def _(g, s):
    return f"{s}: Your card **{g.last4()} has been blocked at your request. Call 19{g.r.randint(100, 999)} to order a new one.", EMPTY


@template("aug_notice", "ar", SENDERS_BANK)
def _(g, s):
    return f"{s}: بطاقتكم الجديدة المنتهية بـ {g.last4()} جاهزة للاستلام من الفرع خلال 7 أيام عمل.", EMPTY


@template("aug_notice", "en", SENDERS_BANK)
def _(g, s):
    return f"{s}: Good news! The limit on your card ending {g.last4()} is now EGP {g.money(g.amount(5000, 90000), comma=True)}.", EMPTY


# ---------------------------------------------------------------- transactions
@template("aug_fyi_done", "ar", SENDERS_BANK)
def _(g, s):
    a, l4, who = g.amount(), g.last4(), g.pick(NAMES_AR)
    out = g.r.random() < 0.5
    return (f"{s}: للعلم، تم تنفيذ تحويل بقيمة {g.money(a)} جنيه {'لصالح' if out else 'من'} {who} "
            f"{'خصماً من' if out else 'إلى'} حسابكم المنتهي بـ {l4}."), \
        tx("transfer_out" if out else "transfer_in", a, "instapay", merchant=who, last4=l4)


@template("aug_transfer_no_name", "ar", SENDERS_BANK)
def _(g, s):
    a, l4 = g.amount(), g.last4()
    d, mo, y, h, mi = g.date()
    return (f"{s}: تم تحويل {g.money(a)} جنيه من حسابك المنتهي بـ {l4} بنجاح يوم {d:02d}/{mo:02d}/{y} {h:02d}:{mi:02d}. "
            f"مرجع {g.ref()}"), tx("transfer_out", a, "instapay", when=iso(d, mo, y, h, mi), last4=l4)


@template("aug_transfer_no_name", "en", SENDERS_BANK)
def _(g, s):
    a, l4 = g.amount(), g.last4()
    return f"{s}: Transfer of EGP {g.money(a)} from your account ending {l4} was completed. Ref {g.ref()}", \
        tx("transfer_out", a, "instapay", last4=l4)


@template("aug_fyi_done", "ar", SENDERS_BANK)
def _(g, s):
    a, l4, shop = g.amount(), g.last4(), g.pick(SHOPS)
    return f"{s}: نحيطكم علماً بأنه تم خصم {g.money(a)} جنيه من بطاقتكم رقم {l4} لدى {shop}.", \
        tx("debit", a, "card", merchant=shop, last4=l4)


@template("aug_wallet_out_phone", "ar", SENDERS_WALLET)
def _(g, s):
    a, fee, bal, ph = g.amount(), float(g.pick([1, 2, 5])), g.amount(10, 20000), g.phone()
    return (f"{s}: حولت {g.money(a)} جنيه للرقم {ph}. رسوم الخدمة {fee:.0f} جنيه. رصيدك الحالي {g.money(bal)} جنيه."
            ), tx("transfer_out", a, "wallet", fee=fee, balance=bal, merchant=ph)


@template("aug_wallet_out_phone", "en", SENDERS_WALLET)
def _(g, s):
    a, bal, ph = g.amount(), g.amount(10, 20000), g.phone()
    d, mo, y, h, mi = g.date()
    return (f"{s}: EGP {g.money(a)} sent to {ph} on {d:02d}-{mo:02d}-{y} {h:02d}:{mi:02d}. No fees. Balance EGP {g.money(bal)}"
            ), tx("transfer_out", a, "wallet", fee=0.0, balance=bal, merchant=ph, when=iso(d, mo, y, h, mi))


@template("aug_wallet_out_phone", "ar", SENDERS_WALLET)
def _(g, s):
    a, bal, ph = g.amount(), g.amount(10, 20000), g.phone()
    na, nb = g.money(a, comma=False), g.money(bal, comma=False)
    if g.r.random() < 0.4:                       # Arabic digits in the amounts; the phone stays as the label has it
        na, nb = na.translate(AR_DIGITS), nb.translate(AR_DIGITS)
    return (f"{s}: تم إرسال {na} ج.م إلى محفظة رقم {ph} بنجاح، رصيد محفظتك {nb} ج.م",
            tx("transfer_out", a, "wallet", balance=bal, merchant=ph))


@template("aug_wallet_in_phone", "ar", SENDERS_WALLET)
def _(g, s):
    a, bal, ph, name = g.amount(), g.amount(10, 20000), g.phone(), g.pick(NAMES_AR)
    return (f"{s}: وصلك {g.money(a)} جنيه من الرقم {ph} باسم {name}. رصيدك دلوقتي {g.money(bal)} جنيه."
            ), tx("transfer_in", a, "wallet", balance=bal, merchant=name)


@template("aug_wallet_in_phone", "en", SENDERS_WALLET)
def _(g, s):
    a, bal, ph = g.amount(), g.amount(10, 20000), g.phone()
    return f"{s}: You received EGP {g.money(a)} from {ph}. New balance EGP {g.money(bal)}. Ref {g.ref()}", \
        tx("transfer_in", a, "wallet", balance=bal, merchant=ph)


@template("aug_recharge", "ar", SENDERS_WALLET)
def _(g, s):
    a, bal, ph = float(g.pick([10, 15, 20, 25, 50, 100, 200])), g.amount(10, 5000), g.phone()
    return f"{s}: تم شحن رصيد {a:.0f} جنيه للرقم {ph}. رصيد المحفظة {g.money(bal)} جنيه.", \
        tx("bill_payment", a, "wallet", balance=bal, merchant=ph)


@template("aug_recharge", "en", SENDERS_WALLET)
def _(g, s):
    a, bal, ph = float(g.pick([10, 15, 20, 25, 50, 100, 200])), g.amount(10, 5000), g.phone()
    return f"{s}: Mobile recharge of EGP {a:.2f} for {ph} is done. Wallet balance EGP {g.money(bal)}", \
        tx("bill_payment", a, "wallet", balance=bal, merchant=ph)


@template("aug_cashback", "en", SENDERS_BANK)
def _(g, s):
    a, l4 = g.amount(5, 400), g.last4()
    return f"{s}: Cashback of EGP {g.money(a)} has been added to your card ending {l4}. Keep spending to earn more!", \
        tx("credit", a, "card", last4=l4)


@template("aug_cashback", "ar", SENDERS_BANK)
def _(g, s):
    a, l4 = g.amount(5, 400), g.last4()
    return f"{s}: مبروك! تم إضافة كاش باك بقيمة {g.money(a)} جنيه على بطاقتك المنتهية بـ {l4}.", tx("credit", a, "card", last4=l4)


@template("aug_cc_payment", "ar", SENDERS_BANK)
def _(g, s):
    a, l4 = g.amount(500, 40000), g.last4()
    d, mo, y, _, _ = g.date()
    return (f"{s}: تم استلام سداد بمبلغ {g.money(a)} جنيه لبطاقتكم الائتمانية رقم ****{l4} بتاريخ {d:02d}/{mo:02d}/{y}. شكراً لكم."
            ), tx("other", a, "card", when=iso(d, mo, y), last4=l4)


@template("aug_cc_payment", "en", SENDERS_BANK)
def _(g, s):
    a, l4 = g.amount(500, 40000), g.last4()
    return f"{s}: We received your payment of EGP {g.money(a)} towards credit card **{l4}. Thank you.", \
        tx("other", a, "card", last4=l4)


def _line(g, s, what, sign, type_, channel, merchant=None):
    a, bal, l4 = g.amount(), g.amount(10, 90000), g.last4()
    d, mo, y, _, _ = g.date()
    stamp = f"{d:02d}{MONTHS[mo - 1]}{str(y)[2:]}"
    head = f"{merchant} {what}" if merchant else what
    return (f"{s} alert: {stamp} {head} card *{l4} EGP {g.money(a)}{sign} Avl bal EGP {g.money(bal)}",
            tx(type_, a, channel, balance=bal, merchant=merchant, when=iso(d, mo, y), last4=l4))


@template("aug_line", "en", SENDERS_BANK)
def _(g, s):
    return _line(g, s, "Purchase", "-", "debit", "card", merchant=g.pick(SHOPS))


@template("aug_line", "en", SENDERS_BANK)
def _(g, s):
    return _line(g, s, "Service charges", "-", "debit", "other")


@template("aug_line", "en", SENDERS_BANK)
def _(g, s):
    return _line(g, s, "ATM cash", "-", "atm_withdrawal", "atm")


@template("aug_line", "en", SENDERS_BANK)
def _(g, s):
    return _line(g, s, "Refund", "+", "credit", "card", merchant=g.pick(SHOPS))


@template("aug_atm_card", "ar", SENDERS_BANK)
def _(g, s):
    a, l4, bal = float(g.r.randint(2, 100) * 100), g.last4(), g.amount(10, 60000)
    return (f"{s}: تم صرف {a:.0f} جنيه نقداً ببطاقة الخصم رقم {l4} من ماكينة الصراف ATM{g.r.randint(1, 99):03d}. "
            f"المتاح {g.money(bal, comma=False)}"), tx("atm_withdrawal", a, "atm", balance=bal, last4=l4)


@template("aug_atm_card", "en", SENDERS_BANK)
def _(g, s):
    a, l4 = float(g.r.randint(2, 100) * 100), g.last4()
    d, mo, y, h, mi = g.date()
    return (f"{s}: Cash withdrawal EGP {a:,.2f} with debit card {l4} at ATM CAIRO {g.r.randint(1, 60)} "
            f"on {d:02d}/{mo:02d}/{y} {h:02d}:{mi:02d}"), tx("atm_withdrawal", a, "atm", when=iso(d, mo, y, h, mi), last4=l4)


@template("aug_instant_pay", "ar", SENDERS_BANK)
def _(g, s):
    a, l4, shop = g.amount(), g.last4(), g.pick(SHOPS)
    return (f"{s}: دفعت {g.money(a)} جنيه لحظياً لـ {shop} من حسابكم رقم {l4} عبر الدفع اللحظي. مرجع {g.ref()}"
            ), tx("debit", a, "instapay", merchant=shop, last4=l4)


@template("aug_instant_pay", "en", SENDERS_BANK)
def _(g, s):
    a, l4, shop = g.amount(), g.last4(), g.pick(SHOPS)
    return (f"{s}: Instant payment of EGP {g.money(a)} to {shop} from account {l4} completed. Ref {g.ref()}"
            ), tx("debit", a, "instapay", merchant=shop, last4=l4)


# ---------------------------------------------------------------- Egyptian banks and wallets not yet in the dataset
# Their real SMS wording is not public, so each sender gets ONE consistent guessed format (drawn from its own seed):
# the rows are provenance "approximate", like the Orange Cash / valU / WE Pay / Fawry rows already here.
# Every licensed bank in Egypt (Central Bank of Egypt register), with the SMS name each is likely to use.
EG_BANKS = [("QNB", "en"), ("AAIB", "en"), ("Banque du Caire", "ar"), ("ALEXBANK", "en"), ("EmiratesNBD", "en"),
            ("ADIB Egypt", "ar"), ("Faisal Bank", "ar"), ("Arab Bank", "en"), ("Credit Agricole", "en"),
            ("Mashreq", "en"), ("HDB", "ar"), ("Suez Canal Bank", "ar"), ("AlBaraka", "ar"), ("ADCB", "en"),
            ("FAB Misr", "en"), ("EG Bank", "en"), ("ABE", "ar"), ("NBK Egypt", "en"), ("Attijariwafa", "en"),
            ("SAIB", "en"), ("KFH Egypt", "ar"), ("aiBANK", "ar"), ("MIDBANK", "ar"), ("Egypt Post", "ar"),
            ("ABK Egypt", "en"), ("IDB", "ar"), ("EBE", "en"), ("AIB", "en"), ("EALB", "ar"), ("Citibank", "en"),
            ("Bank ABC", "en"), ("Nasser Bank", "ar"), ("United Bank", "en"), ("Al Ahli Bank Kuwait", "en"),
            ("Nexta", "en"), ("Standard Chartered", "en")]
# Wallets: the banks' mobile wallets and the licensed e-money and payment apps.
EG_WALLETS = [("Telda", "en"), ("MNT-Halan", "ar"), ("Khazna", "ar"), ("CIB Smart Wallet", "ar"), ("Meeza", "ar"),
              ("Phone Cash", "ar"), ("Lucky", "en"), ("Aman", "ar"), ("BM Wallet", "ar"), ("QNB Wallet", "en"),
              ("BDC Wallet", "ar"), ("AlexBank Wallet", "en"), ("ADIB Wallet", "ar"), ("Masary", "ar"),
              ("Bee", "ar"), ("Damen", "ar"), ("Momkn", "ar"), ("Paymob", "en"), ("Kashier", "en"),
              ("Klivvr", "en"), ("Raya Pay", "ar"), ("Yalla Pay", "ar"), ("Benefit Pay", "en"), ("Fawry Wallet", "ar"),
              ("myFawry", "en"), ("Etisalat Cash", "ar"), ("Orange Money", "ar")]
# Buy now pay later, consumer finance and microfinance.
EG_BNPL = [("Sympl", "en"), ("Contact", "ar"), ("Souhoola", "ar"), ("Halan BNPL", "ar"), ("Forsa", "en"),
           ("TRU", "en"), ("Premium Card", "ar"), ("Shahry", "en"), ("Blnk", "en"), ("MoneyFellows", "en"),
           ("Tanmeyah", "ar"), ("Reefy", "ar"), ("Bedaya", "ar"), ("Aman Finance", "ar"), ("Drive Finance", "en"),
           ("Raya Finance", "ar"), ("Kenzz", "en"), ("Lucky Plus", "en")]
# Shops, delivery and travel apps: order and delivery messages carry totals, but the money movement is reported
# by the bank or wallet, so these are NOT transactions (recording them would count each payment twice).
EG_MERCHANTS = [("Talabat", "en"), ("Noon", "en"), ("Amazon.eg", "en"), ("Jumia", "en"), ("Breadfast", "ar"),
                ("Rabbit", "en"), ("Instashop", "en"), ("Uber", "en"), ("Careem", "en"), ("Swvl", "en"),
                ("inDrive", "en"), ("Elmenus", "en"), ("B.TECH", "ar"), ("2B", "ar"), ("Carrefour", "en"),
                ("Seoudi", "ar"), ("Spinneys", "en"), ("EgyptAir", "en"), ("Vodafone", "ar"), ("Orange", "ar"),
                ("Etisalat", "ar"), ("WE", "ar")]
COMPANIES = ["ELARABY GROUP", "ORASCOM CONSTRUCTION", "VODAFONE EGYPT", "JUHAYNA FOOD", "TALAAT MOUSTAFA",
             "SWVL EGYPT", "EDITA FOOD", "CAIRO UNIVERSITY"]
BILLERS = ["كهرباء جنوب القاهرة", "WE Internet", "Orange Home", "غاز طبيعي القاهرة", "مياه الجيزة", "Vodafone ADSL"]
PER_SENDER_CATEGORY = 2


def _style(name, lang):
    rs = random.Random(f"{SEED}-{name}")
    cur = rs.choice(["EGP", "LE"]) if lang == "en" else rs.choice(["جنيه", "ج.م", "جم"])
    bal = rs.choice(["Available balance {C} {b}", "Avl Bal: {C} {b}", "Bal {b} {C}"] if lang == "en" else
                    ["الرصيد المتاح {b} {C}", "رصيدكم الحالي {b} {C}", "المتاح {b} {C}"])
    mask = rs.choice(["**", "xx", "****", "*"])
    return {"v": rs.randrange(3), "d": rs.randrange(3), "cur": cur, "bal": bal, "has_bal": rs.random() < 0.7,
            "mask": mask, "prefix": rs.choice([f"{name}: ", f"{name} | ", ""])}


def _date(g, st, lang):
    d, mo, y, h, mi = g.date()
    if st["d"] == 0:
        return f"{d:02d}/{mo:02d}/{y} {h:02d}:{mi:02d}", iso(d, mo, y, h, mi)
    if st["d"] == 1:
        return (f"{d:02d}-{MONTHS[mo - 1].title()}-{y}" if lang == "en" else f"{d}/{mo}/{y}"), iso(d, mo, y)
    return f"{d:02d}/{mo:02d} {h:02d}:{mi:02d}", None          # no year: no datetime label


def _bal(g, st):
    if not st["has_bal"]:
        return "", None
    b = g.amount(10, 90000)
    return " " + st["bal"].format(b=g.money(b), C=st["cur"]) + ".", b


def eg_bank(g, name, lang, st, cat):
    C, v, m, P = st["cur"], st["v"], st["mask"], st["prefix"]
    when_txt, when = _date(g, st, lang)
    btxt, bal = _bal(g, st)
    l4, a = g.last4(), g.amount()
    if cat == "purchase":
        shop = g.pick(SHOPS)
        t = ([f"{P}Purchase of {C} {g.money(a)} at {shop} with card {m}{l4} on {when_txt}.{btxt}",
              f"{P}Dear Customer, your card {m}{l4} was charged {C} {g.money(a)} at {shop} on {when_txt}.{btxt}",
              f"{P}Card {m}{l4}: {g.money(a)} {C} spent at {shop} {when_txt}.{btxt}"] if lang == "en" else
             [f"{P}تم خصم {g.money(a)} {C} من بطاقتكم المنتهية بـ {l4} لدى {shop} بتاريخ {when_txt}.{btxt}",
              f"{P}عميلنا العزيز، تمت عملية شراء بمبلغ {g.money(a)} {C} من {shop} ببطاقة رقم {m}{l4} يوم {when_txt}.{btxt}",
              f"{P}شراء بقيمة {g.money(a)} {C} عند {shop} باستخدام البطاقة {m}{l4} {when_txt}.{btxt}"])[v]
        return t, tx("debit", a, "card", balance=bal, merchant=shop, when=when, last4=l4)
    if cat == "atm":
        a = float(g.r.randint(2, 100) * 100)
        t = ([f"{P}ATM withdrawal of {C} {a:,.2f} from card {m}{l4} on {when_txt}.{btxt}",
              f"{P}Cash {C} {a:.0f} withdrawn using card {m}{l4} at ATM {g.r.randint(1, 900)} on {when_txt}.{btxt}",
              f"{P}Card {m}{l4}: ATM cash {a:,.0f} {C} {when_txt}.{btxt}"] if lang == "en" else
             [f"{P}تم سحب {a:.0f} {C} نقداً من ماكينة الصراف الآلي ببطاقتكم {m}{l4} يوم {when_txt}.{btxt}",
              f"{P}سحب نقدي بمبلغ {a:,.2f} {C} ببطاقة رقم {m}{l4} من ATM فرع {g.r.randint(1, 90)} بتاريخ {when_txt}.{btxt}",
              f"{P}تم صرف {a:.0f} {C} من الصراف الآلي بالبطاقة {m}{l4} {when_txt}.{btxt}"])[v]
        return t, tx("atm_withdrawal", a, "atm", balance=bal, when=when, last4=l4)
    if cat in ("ipn_out", "ipn_in"):
        who = g.pick(NAMES_EN if lang == "en" else NAMES_AR)
        out = cat == "ipn_out"
        if lang == "en":
            t = [f"{P}InstaPay transfer of {C} {g.money(a)} {'to' if out else 'from'} {who} {'from' if out else 'to'} account {m}{l4} on {when_txt}.{btxt}",
                 f"{P}Your account {m}{l4} was {'debited' if out else 'credited'} {C} {g.money(a)} via InstaPay {'to' if out else 'from'} {who} on {when_txt}.{btxt}",
                 f"{P}A/C {m}{l4} {'Dr' if out else 'Cr'} {C} {g.money(a)} IPN {'to' if out else 'from'} {who} {when_txt}.{btxt}"][v]
        else:
            t = [f"{P}تم تحويل {g.money(a)} {C} عبر انستاباي {'من' if out else 'إلى'} حسابكم {m}{l4} {'إلى' if out else 'من'} {who} يوم {when_txt}.{btxt}",
                 f"{P}{'تم خصم' if out else 'تم إضافة'} مبلغ {g.money(a)} {C} {'من' if out else 'إلى'} حسابكم رقم {m}{l4} تحويل لحظي {'إلى' if out else 'من'} {who} بتاريخ {when_txt}.{btxt}",
                 f"{P}تحويل لحظي {'صادر' if out else 'وارد'} بمبلغ {g.money(a)} {C} {'إلى' if out else 'من'} {who} على حساب {m}{l4} {when_txt}.{btxt}"][v]
        return t, tx("transfer_out" if out else "transfer_in", a, "instapay", balance=bal, merchant=who, when=when, last4=l4)
    if cat == "salary":
        co, a = g.pick(COMPANIES), g.amount(3000, 60000)
        t = ([f"{P}Your account {m}{l4} was credited with {C} {g.money(a)} - SALARY {co} on {when_txt}.{btxt}",
              f"{P}Salary transfer {C} {g.money(a)} from {co} received in A/C {m}{l4} {when_txt}.{btxt}",
              f"{P}A/C {m}{l4} Cr {C} {g.money(a)} PAYROLL {co} {when_txt}.{btxt}"] if lang == "en" else
             [f"{P}تم إيداع مرتب بمبلغ {g.money(a)} {C} من {co} في حسابكم رقم {m}{l4} بتاريخ {when_txt}.{btxt}",
              f"{P}تم إضافة {g.money(a)} {C} لحسابكم {m}{l4} تحويل راتب من {co} يوم {when_txt}.{btxt}",
              f"{P}إيداع راتب {g.money(a)} {C} من {co} حساب {m}{l4} {when_txt}.{btxt}"])[v]
        return t, tx("credit", a, "bank_transfer", balance=bal, merchant=co, when=when, last4=l4)
    if cat == "otp":
        code = g.r.randint(100000, 999999)
        return ([f"{P}{code} is your one-time password for the online purchase of {C} {g.money(a)} at {g.pick(SHOPS)}. Do not share it.",
                 f"{P}OTP {code} for card {m}{l4}. Never share it with anyone, including bank staff."][v % 2] if lang == "en" else
                [f"{P}كود التحقق {code} لعملية شراء بمبلغ {g.money(a)} {C} من {g.pick(SHOPS)}. لا تشاركه مع أحد.",
                 f"{P}الرقم السري لمرة واحدة {code} للبطاقة {m}{l4}. لا تفصح عنه لأي شخص."][v % 2]), EMPTY
    if cat == "declined":
        shop = g.pick(SHOPS)
        return ([f"{P}Transaction of {C} {g.money(a)} at {shop} on card {m}{l4} was declined: insufficient funds.",
                 f"{P}Your card {m}{l4} payment of {C} {g.money(a)} at {shop} could not be completed."][v % 2] if lang == "en" else
                [f"{P}تم رفض عملية بمبلغ {g.money(a)} {C} لدى {shop} على بطاقتكم {m}{l4} لعدم كفاية الرصيد.",
                 f"{P}لم تتم عملية الشراء بمبلغ {g.money(a)} {C} من {shop} بالبطاقة {m}{l4}."][v % 2]), EMPTY
    if cat == "due":
        return ([f"{P}Your credit card {m}{l4} minimum payment of {C} {g.money(g.amount(100, 3000))} is due on {when_txt}.",
                 f"{P}Reminder: statement balance {C} {g.money(a)} on card {m}{l4}, please pay by {when_txt}."][v % 2] if lang == "en" else
                [f"{P}نذكركم بسداد الحد الأدنى {g.money(g.amount(100, 3000))} {C} لبطاقتكم {m}{l4} قبل {when_txt}.",
                 f"{P}مستحق على بطاقتكم {m}{l4} مبلغ {g.money(a)} {C} بتاريخ {when_txt}، برجاء السداد."][v % 2]), EMPTY
    raise ValueError(cat)


def eg_wallet(g, name, lang, st, cat):
    C, v, P = st["cur"], st["v"], st["prefix"]
    btxt, bal = _bal(g, st)
    a, ph = g.amount(5, 8000), g.phone()
    if cat == "send":
        t = ([f"{P}You sent {C} {g.money(a)} to {ph}.{btxt}", f"{P}Transfer of {C} {g.money(a)} to {ph} completed.{btxt}",
              f"{P}{g.money(a)} {C} sent to wallet {ph}.{btxt}"] if lang == "en" else
             [f"{P}تم تحويل {g.money(a)} {C} إلى رقم {ph} بنجاح.{btxt}", f"{P}حولت {g.money(a)} {C} للمحفظة {ph}.{btxt}",
              f"{P}تم إرسال مبلغ {g.money(a)} {C} لرقم {ph}.{btxt}"])[v]
        return t, tx("transfer_out", a, "wallet", balance=bal, merchant=ph)
    if cat == "recv":
        who = g.pick(NAMES_EN if lang == "en" else NAMES_AR)
        t = ([f"{P}You received {C} {g.money(a)} from {who}.{btxt}", f"{P}{who} sent you {C} {g.money(a)}.{btxt}",
              f"{P}Money in: {g.money(a)} {C} from {who}.{btxt}"] if lang == "en" else
             [f"{P}تم استلام {g.money(a)} {C} من {who}.{btxt}", f"{P}وصلك {g.money(a)} {C} من {who}.{btxt}",
              f"{P}تم إضافة مبلغ {g.money(a)} {C} لمحفظتك من {who}.{btxt}"])[v]
        return t, tx("transfer_in", a, "wallet", balance=bal, merchant=who)
    if cat == "pay":
        shop = g.pick(SHOPS)
        t = ([f"{P}You paid {C} {g.money(a)} at {shop}.{btxt}", f"{P}Payment of {C} {g.money(a)} to {shop} successful.{btxt}",
              f"{P}Card payment {g.money(a)} {C} at {shop}.{btxt}"] if lang == "en" else
             [f"{P}تم دفع {g.money(a)} {C} لدى {shop}.{btxt}", f"{P}دفعت {g.money(a)} {C} في {shop}.{btxt}",
              f"{P}عملية شراء بمبلغ {g.money(a)} {C} من {shop}.{btxt}"])[v]
        return t, tx("debit", a, "wallet", balance=bal, merchant=shop)
    if cat == "bill":
        biller, a = g.pick(BILLERS), g.amount(50, 2500)
        t = (f"{P}Your {biller} bill of {C} {g.money(a)} has been paid.{btxt}" if lang == "en" else
             f"{P}تم سداد فاتورة {biller} بمبلغ {g.money(a)} {C}.{btxt}")
        return t, tx("bill_payment", a, "wallet", balance=bal, merchant=biller)
    if cat == "recharge":
        a = float(g.pick([10, 20, 25, 50, 100]))
        t = (f"{P}Recharge of {C} {a:.0f} for {ph} done.{btxt}" if lang == "en" else
             f"{P}تم شحن رصيد {a:.0f} {C} لرقم {ph}.{btxt}")
        return t, tx("bill_payment", a, "wallet", balance=bal, merchant=ph)
    if cat == "otp":
        code = g.r.randint(1000, 999999)
        return (f"{P}Your {name} verification code is {code}. Don't share it." if lang == "en" else
                f"{P}كود التفعيل الخاص بك هو {code}. لا تشاركه مع أي حد."), EMPTY
    if cat == "insufficient":
        return (f"{P}Transfer of {C} {g.money(a)} to {ph} failed: not enough balance." if lang == "en" else
                f"{P}فشل تحويل {g.money(a)} {C} لرقم {ph} لعدم كفاية الرصيد."), EMPTY
    if cat == "request":
        who = g.pick(NAMES_EN if lang == "en" else NAMES_AR)
        return (f"{P}{who} is requesting {C} {g.money(a)} from you. Tap to pay or decline." if lang == "en" else
                f"{P}{who} طلب منك {g.money(a)} {C}. ادخل على التطبيق للدفع أو الرفض."), EMPTY
    raise ValueError(cat)


def eg_merchant(g, name, lang, st, cat):
    C, P = st["cur"], st["prefix"]
    a, ref = g.amount(30, 6000), g.ref()
    if cat == "order":
        return (f"{P}Your order #{ref} is confirmed. Total {C} {g.money(a)}. Track it in the app." if lang == "en" else
                f"{P}تم تأكيد طلبك رقم {ref} بإجمالي {g.money(a)} {C}. تابع طلبك من التطبيق."), EMPTY
    if cat == "cod":
        return (f"{P}Your order is on the way. Please have {C} {g.money(a)} ready for the courier." if lang == "en" else
                f"{P}طلبك في الطريق، جهز {g.money(a)} {C} للمندوب."), EMPTY
    if cat == "otp":
        return (f"{P}{g.r.randint(1000, 9999)} is your {name} code." if lang == "en" else
                f"{P}كود التحقق الخاص بك في {name} هو {g.r.randint(1000, 9999)}"), EMPTY
    if cat == "promo":
        return (f"{P}Get {g.pick([10, 15, 20, 30, 50])}% off orders above {C} {g.r.randint(2, 20) * 50} today only!" if lang == "en" else
                f"{P}خصم {g.pick([10, 15, 20, 30, 50])}% على الطلبات فوق {g.r.randint(2, 20) * 50} {C} النهاردة بس!"), EMPTY
    raise ValueError(cat)


def eg_bnpl(g, name, lang, st, cat):
    C, P = st["cur"], st["prefix"]
    a, shop, months = g.amount(300, 40000), g.pick(SHOPS), g.pick([3, 6, 9, 12, 24])
    when_txt, when = _date(g, st, lang)
    if cat == "purchase":
        t = (f"{P}You bought {C} {g.money(a)} from {shop} over {months} months, monthly installment {C} {g.money(round(a / months, 2))}."
             if lang == "en" else
             f"{P}تم شراء بمبلغ {g.money(a)} {C} من {shop} على {months} شهر، القسط الشهري {g.money(round(a / months, 2))} {C}.")
        return t, tx("debit", a, "other", merchant=shop)
    if cat == "paid":
        a = g.amount(100, 4000)
        t = (f"{P}We received your installment payment of {C} {g.money(a)} on {when_txt}. Thank you." if lang == "en" else
             f"{P}تم استلام سداد القسط بمبلغ {g.money(a)} {C} بتاريخ {when_txt}. شكراً لك.")
        return t, tx("other", a, "other", when=when)
    if cat == "due":
        return (f"{P}Reminder: installment of {C} {g.money(g.amount(100, 4000))} is due on {when_txt}." if lang == "en" else
                f"{P}تذكير: قسط بقيمة {g.money(g.amount(100, 4000))} {C} مستحق يوم {when_txt}."), EMPTY
    if cat == "limit":
        return (f"{P}Congrats! Your {name} limit is now {C} {g.money(g.amount(5000, 150000))}. Shop now." if lang == "en" else
                f"{P}مبروك! حد الشراء بتاعك بقى {g.money(g.amount(5000, 150000))} {C}. اشتري دلوقتي."), EMPTY
    raise ValueError(cat)


EG_FAMILIES = [(EG_BANKS, eg_bank, ["purchase", "atm", "ipn_out", "ipn_in", "salary", "otp", "declined", "due"]),
               (EG_WALLETS, eg_wallet, ["send", "recv", "pay", "bill", "recharge", "otp", "insufficient", "request"]),
               (EG_BNPL, eg_bnpl, ["purchase", "paid", "due", "limit"]),
               (EG_MERCHANTS, eg_merchant, ["order", "cod", "otp", "promo"])]


def main() -> None:
    rows = [json.loads(line) for line in DATA.read_text(encoding="utf-8").splitlines() if line.strip()]
    with MANIFEST.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields, manifest = reader.fieldnames, list(reader)
    if any("|aug_" in m["template_id"] for m in manifest):
        sys.exit("already augmented: start again from the original files (git checkout) to rerun")

    seen, keep = set(), set()
    for r in rows:
        if r["sms"] not in seen:
            seen.add(r["sms"])
            keep.add(str(r["id"]))
    dropped = len(rows) - len(keep)
    rows = [r for r in rows if str(r["id"]) in keep]
    manifest = [m for m in manifest if m["id"] in keep]

    rng = random.Random(SEED)
    g = Gen(rng)
    next_id = max(int(m["id"]) for m in manifest) + 1
    added = 0
    for k, (category, lang, senders, fn) in enumerate(TEMPLATES):
        for _ in range(PER_TEMPLATE):
            sender = rng.choice(senders)
            sms, expected = fn(g, sender)
            if sms in seen:
                continue
            seen.add(sms)
            rows.append({"id": next_id, "sender": sender, "sms": sms, "expected": dict(expected)})
            manifest.append({**{c: "" for c in fields}, "id": str(next_id), "batch": "21",
                             "theme": "Added: near-misses and missed formats (augment_dataset.py)",
                             "category": category, "sender": sender, "template_id": f"{sender}|{category}|{lang}|{k}",
                             "language": lang, "arabic_digits": "1" if any("٠" <= c <= "٩" for c in sms) else "0",
                             "currency_omitted": "0", "typo": "0", "cut_off": "0", "provenance": "fictional"})
            next_id += 1
            added += 1

    new_senders = 0
    for senders, fn, cats in EG_FAMILIES:
        for name, lang in senders:
            st, new_senders = _style(name, lang), new_senders + 1
            for cat in cats:
                for _ in range(PER_SENDER_CATEGORY):
                    sms, expected = fn(g, name, lang, st, cat)
                    if sms in seen:
                        continue
                    seen.add(sms)
                    rows.append({"id": next_id, "sender": name, "sms": sms, "expected": dict(expected)})
                    manifest.append({**{c: "" for c in fields}, "id": str(next_id), "batch": "22",
                                     "theme": "Added: Egyptian banks and wallets (augment_dataset.py)",
                                     "category": f"eg_{cat}", "sender": name,
                                     "template_id": f"{name}|eg_{cat}|{lang}|{st['v']}", "language": lang,
                                     "arabic_digits": "0", "currency_omitted": "0", "typo": "0", "cut_off": "0",
                                     "provenance": "approximate"})
                    next_id += 1
                    added += 1

    DATA.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    with MANIFEST.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(manifest)
    print(f"dropped {dropped} duplicates, added {added} rows ({len(TEMPLATES)} templates, {new_senders} new senders) -> {len(rows)} messages")


if __name__ == "__main__":
    main()
