package com.masroofy.backend.dto.response;

import com.fasterxml.jackson.annotation.JsonFormat;
import com.fasterxml.jackson.annotation.JsonInclude;
import io.swagger.v3.oas.annotations.media.Schema;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.UUID;

/**
 * What the SMS model read from one message. A transaction is stored as a pending transaction ({@code id}) for the user
 * to confirm or ignore; anything else (OTP, ad, declined payment, ...) is not stored and has no {@code id}.
 * Money is a string with two decimals. Fields the SMS does not contain are left out.
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record SmsParseResponse(
        @Schema(description = "The pending transaction stored for this SMS; absent when it is not a transaction")
        UUID id,
        @Schema(example = "pending", allowableValues = {"pending", "confirmed", "ignored"},
                description = "Review status of the stored SMS: pending for a new one; confirmed or ignored when the "
                        + "same SMS was sent before and already reviewed") String status,
        @Schema(description = "false for OTPs, ads, failed or pending payments, reminders, ...") boolean transaction,
        @Schema(example = "debit", allowableValues = {"debit", "credit", "transfer_out", "transfer_in",
                "atm_withdrawal", "bill_payment", "other"}) String type,
        @Schema(example = "OUT", allowableValues = {"OUT", "IN"},
                description = "OUT = money left the account, IN = money arrived; absent for type other") String direction,
        @JsonFormat(shape = JsonFormat.Shape.STRING)
        @Schema(implementation = String.class, format = "decimal", example = "\"850.00\"") BigDecimal amount,
        @Schema(example = "EGP", description = "Absent when the SMS names no currency") String currency,
        @JsonFormat(shape = JsonFormat.Shape.STRING)
        @Schema(implementation = String.class, format = "decimal", example = "\"0.00\"") BigDecimal fee,
        @JsonFormat(shape = JsonFormat.Shape.STRING)
        @Schema(implementation = String.class, format = "decimal", example = "\"20550.00\"",
                description = "Account balance after the transaction, when the SMS states it") BigDecimal balanceAfter,
        @Schema(example = "CARREFOUR", description = "Merchant or person, exactly as written in the SMS") String merchant,
        @Schema(example = "card", allowableValues = {"card", "instapay", "wallet", "bank_transfer", "atm", "other",
                "unknown"}) String channel,
        @Schema(description = "Date written in the SMS") LocalDate date,
        @Schema(example = "14:32", description = "Time written in the SMS (HH:mm), when it has one") String time,
        @Schema(example = "4821") String accountLast4,
        @Schema(description = "The user's account whose card ends with accountLast4, when exactly one does")
        AccountRef account,
        @Schema(example = "0.98", description = "Model confidence in the transaction / not-a-transaction decision")
        double confidence,
        @Schema(description = "Why a message that looked like a transaction was rejected") String reason) {

    public record AccountRef(UUID id, @Schema(example = "CIB Account") String name) {
    }
}
