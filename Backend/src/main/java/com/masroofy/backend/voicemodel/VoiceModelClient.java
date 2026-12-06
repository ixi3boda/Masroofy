package com.masroofy.backend.voicemodel;

import java.time.OffsetDateTime;

/**
 * The voice model service (Agents/voice-model). Implementations turn every failure into an
 * {@link com.masroofy.backend.exception.ApiException}, so callers never see HTTP details.
 *
 * <p>Only the model's text endpoint is used. Its confirm, list and stats endpoints write to or read the model's own
 * SQLite and are never called: transactions are saved in PostgreSQL only.
 */
public interface VoiceModelClient {

    /**
     * Reads an expense (or several) from a sentence.
     *
     * @param referenceTime when the user spoke, in the user's time zone; resolves words like "yesterday"
     */
    VoicePrediction parse(String text, OffsetDateTime referenceTime);
}
