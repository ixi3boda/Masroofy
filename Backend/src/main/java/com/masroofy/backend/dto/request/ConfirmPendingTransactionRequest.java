package com.masroofy.backend.dto.request;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.Digits;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.UUID;

/**
 * Confirms an SMS transaction. Only the category is required; every other field defaults to what the SMS model read
 * and is sent only when the user changed it on the review screen.
 */
public record ConfirmPendingTransactionRequest(
        @Schema(example = "groceries", description = "The app's category key. Send this or categoryId, not both")
        @Size(max = 40, message = "Must be at most 40 characters")
        String categoryKey,

        @Schema(description = "A category id. Send this or categoryKey, not both")
        UUID categoryId,

        @Schema(example = "EXPENSE", allowableValues = {"EXPENSE", "INCOME"},
                description = "Default: EXPENSE when money left the account (OUT), INCOME when it arrived (IN)")
        @Pattern(regexp = "EXPENSE|INCOME", message = "Must be EXPENSE or INCOME")
        String type,

        @Schema(type = "string", format = "decimal", example = "850.00",
                description = "In the account's currency. Default: the SMS amount, plus its fee for an expense")
        @Positive(message = "Enter an amount greater than 0")
        @Digits(integer = 12, fraction = 2, message = "Use at most 12 digits and 2 decimals")
        BigDecimal amount,

        @Schema(example = "Carrefour", description = "Default: the merchant in the SMS, else its sender")
        @Size(max = 120, message = "Must be at most 120 characters")
        String title,

        @Schema(description = "Default: the account whose card matched the SMS")
        UUID accountId,

        @Schema(example = "2026-11-26", description = "Default: the date in the SMS, else the day it was received")
        LocalDate date,

        @Schema(example = "14:32", description = "Default: the time in the SMS (only when the date is not changed)")
        @Pattern(regexp = "([01]\\d|2[0-3]):[0-5]\\d", message = "Use the format HH:mm, e.g. 14:30")
        String time,

        @Schema(example = "Weekly groceries")
        @Size(max = 1000, message = "Must be at most 1000 characters")
        String note) {
}
