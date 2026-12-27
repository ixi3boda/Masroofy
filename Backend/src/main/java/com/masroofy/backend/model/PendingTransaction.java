package com.masroofy.backend.model;

import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.UUID;

/**
 * PENDING_TRANSACTION: a bank SMS the SMS model read as a transaction, waiting for the user to confirm or ignore it.
 * The fields are what the model read; {@code accountId} is the user's account whose card matched {@code accountLast4}.
 */
public record PendingTransaction(
        UUID id,
        UUID userId,
        String sender,
        String body,
        String bodySha256,
        String modelType,
        String direction,
        BigDecimal amount,
        String currency,
        BigDecimal fee,
        BigDecimal balanceAfter,
        String merchant,
        String channel,
        LocalDate smsDate,
        LocalTime smsTime,
        String accountLast4,
        double confidence,
        UUID accountId,
        String accountName,
        String status,
        UUID transactionId,
        Instant resolvedAt,
        Instant createdAt) {

    public static final String STATUS_PENDING = "pending";
    public static final String STATUS_CONFIRMED = "confirmed";
    public static final String STATUS_IGNORED = "ignored";

    public static final String DIRECTION_OUT = "OUT";
    public static final String DIRECTION_IN = "IN";
}
