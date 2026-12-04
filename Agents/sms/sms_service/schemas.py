"""Request and response bodies of the SMS model service."""
from typing import Optional

from pydantic import BaseModel, Field, field_validator

MAX_SMS_LENGTH = 2000  # a long concatenated SMS is ~1,600 characters


class SmsParseRequest(BaseModel):
    sms: str = Field(..., description="The SMS text exactly as received", examples=[
        "SphinxCard: Purchase of EGP 38.32 at NADA JUICE BAR OBOUR using card **9507 on 25 Sep 2026 07:58."])

    @field_validator("sms")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("must not be empty")
        if len(value) > MAX_SMS_LENGTH:
            raise ValueError(f"must be at most {MAX_SMS_LENGTH} characters")
        return value


class SmsParseResult(BaseModel):
    """What the model read from the SMS. Every field except is_transaction/confidence is null for a non-transaction."""
    is_transaction: bool
    type: Optional[str] = Field(None, description="debit, credit, transfer_out, transfer_in, atm_withdrawal, "
                                                   "bill_payment or other")
    amount: Optional[float] = None
    currency: Optional[str] = Field(None, description="EGP, USD, EUR, GBP, SAR or AED; null when the SMS names none")
    fee: Optional[float] = None
    balance_after: Optional[float] = None
    merchant: Optional[str] = Field(None, description="Merchant or counterparty exactly as written in the SMS")
    channel: Optional[str] = Field(None, description="card, instapay, wallet, bank_transfer, atm, other or unknown")
    datetime: Optional[str] = Field(None, description="As written in the SMS, no time zone: YYYY-MM-DD or "
                                                       "YYYY-MM-DDTHH:MM:SS")
    account_last4: Optional[str] = None
    confidence: float = Field(..., description="Probability of the transaction/non-transaction decision, 0-1")
    reason: Optional[str] = Field(None, description="Why a message that looked like a transaction was rejected")

    @classmethod
    def from_prediction(cls, p: dict) -> "SmsParseResult":
        return cls(is_transaction=bool(p["is_transaction"]), type=p.get("type"), amount=p.get("amount"),
                   currency=p.get("currency"), fee=p.get("fee"), balance_after=p.get("balance_after"),
                   merchant=p.get("merchant"), channel=p.get("channel"), datetime=p.get("datetime"),
                   account_last4=p.get("account_last4"), confidence=float(p.get("_confidence", 0.0)),
                   reason=p.get("_reason"))
