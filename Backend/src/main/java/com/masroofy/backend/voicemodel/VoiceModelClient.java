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
     * Reads an expense (or several) from a sentence. For speech, the model reads the recognizer guess it understands
     * best (its {@code transcript} is that guess) and flags the amount when the recognizer was unsure.
     *
     * @param input         the sentence and, for speech, the recognizer's other guesses and confidence
     * @param referenceTime when the user spoke, in the user's time zone; resolves words like "yesterday"
     */
    VoicePrediction parse(VoiceText input, OffsetDateTime referenceTime);
}
