package com.masroofy.backend.model;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

/**
 * A confirmed income or expense, ready to insert into TRANSACTION: entered by hand ({@link #SOURCE_MANUAL}),
 * read from a bank SMS ({@link #SOURCE_SMS}), or spoken / typed and confirmed through voice entry
 * ({@link #SOURCE_VOICE}, {@link #SOURCE_TEXT}). {@code amount} is positive and in the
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
        String source,
        Instant createdAt) {

    public static final String SOURCE_MANUAL = "manual";
    public static final String SOURCE_SMS = "sms";
    /** Confirmed through voice entry from speech: the phone's speech recognizer or a server recording. */
    public static final String SOURCE_VOICE = "voice";
    /** Confirmed from a typed sentence parsed by the voice service. */
    public static final String SOURCE_TEXT = "text";
    public static final String STATUS_CONFIRMED = "confirmed";
}
