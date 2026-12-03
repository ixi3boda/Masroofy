package com.example.sms;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;

/**
 * What the SMS model reads from one message. Field names follow the Python model's output
 * (sms_eval_final/sms_model.py), so both produce the same JSON.
 *
 * @param isTransaction false for OTPs, promos, declines, statements, balance notices...
 * @param type          debit, credit, transfer_out, transfer_in, atm_withdrawal, bill_payment, other
 * @param amount        the transaction amount
 * @param currency      EGP, USD, EUR, GBP, SAR, AED, or null when no currency is written next to it
 * @param fee           the fee, 0.0 when the SMS says there is none, null when not mentioned
 * @param balanceAfter  balance after the transaction (credit-card "available" limits are not balances)
 * @param merchant      shop, person, phone number or biller, exactly as written in the SMS
 * @param channel       card, instapay, wallet, bank_transfer, atm, other, unknown
 * @param datetime      "2026-08-10T15:49:00", or "2026-08-10" without a time; null when no full date
 * @param accountLast4  the card/account digits shown (usually 4, HSBC shows 3)
 * @param confidence    probability of the transaction/non-transaction decision (0..1)
 * @param reason        why a message was rejected, when it is not the classifier's decision
 */
public record SmsResult(
        @JsonProperty("is_transaction") boolean isTransaction,
        String type,
        Double amount,
        String currency,
        Double fee,
        @JsonProperty("balance_after") Double balanceAfter,
        String merchant,
        String channel,
        String datetime,
        @JsonProperty("account_last4") String accountLast4,
        double confidence,
        @JsonInclude(JsonInclude.Include.NON_NULL) String reason) {

    static SmsResult notTransaction(double confidence, String reason) {
        return new SmsResult(false, null, null, null, null, null, null, null, null, null, confidence, reason);
    }
}
