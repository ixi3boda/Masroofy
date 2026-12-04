package com.masroofy.backend.dto.response;

import com.fasterxml.jackson.annotation.JsonFormat;
import com.fasterxml.jackson.annotation.JsonInclude;
import com.masroofy.backend.dto.response.SmsParseResponse.AccountRef;
import io.swagger.v3.oas.annotations.media.Schema;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.UUID;

/** One stored SMS transaction and its review status. Money is a string with two decimals; absent fields are unknown. */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record PendingTransactionResponse(
        UUID id,
        @Schema(example = "pending", allowableValues = {"pending", "confirmed", "ignored"}) String status,
        @Schema(example = "CIB") String sender,
        @Schema(description = "The SMS text exactly as received") String body,
        @Schema(description = "When the app sent the SMS to the backend") Instant receivedAt,
        @Schema(example = "debit", allowableValues = {"debit", "credit", "transfer_out", "transfer_in",
                "atm_withdrawal", "bill_payment", "other"}) String type,
        @Schema(example = "OUT", allowableValues = {"OUT", "IN"}) String direction,
        @JsonFormat(shape = JsonFormat.Shape.STRING)
        @Schema(implementation = String.class, format = "decimal", example = "\"850.00\"") BigDecimal amount,
        @Schema(example = "EGP") String currency,
        @JsonFormat(shape = JsonFormat.Shape.STRING)
        @Schema(implementation = String.class, format = "decimal", example = "\"1.00\"") BigDecimal fee,
        @JsonFormat(shape = JsonFormat.Shape.STRING)
        @Schema(implementation = String.class, format = "decimal", example = "\"20550.00\"") BigDecimal balanceAfter,
        @Schema(example = "CARREFOUR") String merchant,
        @Schema(example = "card") String channel,
        @Schema(description = "Date written in the SMS") LocalDate date,
        @Schema(example = "14:32", description = "Time written in the SMS (HH:mm)") String time,
        @Schema(example = "4821") String accountLast4,
        @Schema(description = "The user's account whose card matched accountLast4") AccountRef account,
        @Schema(example = "0.98") double confidence,
        @Schema(description = "The transaction created when this SMS was confirmed") UUID transactionId,
        @Schema(description = "When it was confirmed or ignored") Instant resolvedAt) {
}
