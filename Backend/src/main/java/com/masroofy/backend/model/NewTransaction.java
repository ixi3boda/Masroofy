package com.masroofy.backend.model;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

/**
 * An income or expense entered by the user (typed, or spoken and confirmed), ready to insert into TRANSACTION. {@code amount} is positive and in the
 * account's {@code currency}; {@code fxRateToBase} is base-currency units per 1 unit of it.
 */
public record NewTransaction(
        UUID id,
        UUID userId,
        UUID accountId,
        UUID categoryId,
        String type,
        BigDecimal amount,
        String currency,
        BigDecimal fxRateToBase,
        Instant occurredAt,
        String merchant,
        String note,
        String fingerprint,
        UUID clientRequestId,
        Instant createdAt,
        String source) {

    public static final String SOURCE_MANUAL = "manual";
    /** Confirmed from a voice recording (speech-to-text ran). */
    public static final String SOURCE_VOICE = "voice";
    /** Confirmed from a typed sentence parsed by the voice service. */
    public static final String SOURCE_TEXT = "text";
    public static final String STATUS_CONFIRMED = "confirmed";

    /** A manually entered transaction. */
    public NewTransaction(UUID id, UUID userId, UUID accountId, UUID categoryId, String type, BigDecimal amount,
                          String currency, BigDecimal fxRateToBase, Instant occurredAt, String merchant, String note,
                          String fingerprint, UUID clientRequestId, Instant createdAt) {
        this(id, userId, accountId, categoryId, type, amount, currency, fxRateToBase, occurredAt, merchant, note,
                fingerprint, clientRequestId, createdAt, SOURCE_MANUAL);
    }
}
