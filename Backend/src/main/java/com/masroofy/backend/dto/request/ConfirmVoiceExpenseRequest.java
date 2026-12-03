package com.masroofy.backend.dto.request;

import com.fasterxml.jackson.databind.JsonNode;
import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.util.UUID;

/**
 * Saves a draft from parse-text / parse-audio after the user reviewed it.
 *
 * <p>{@code draft} is sent back exactly as it was received. {@code corrections} holds only the fields the user
 * changed, in the draft's own names, e.g. {@code {"amount": "160", "merchant": "Careem"}}.
 */
public record ConfirmVoiceExpenseRequest(
        @Schema(description = "Made by the app once per draft and sent again on Retry, so a retry never saves twice",
                example = "6f1c0b9e-3d1a-4a57-9d55-0d3c2c8f4a10")
        @NotNull(message = "Is required")
        UUID clientRequestId,

        @NotNull(message = "Choose an account")
        UUID accountId,

        @Schema(description = "The draft returned by parse-text or parse-audio, unchanged")
        @NotNull(message = "Is required")
        JsonNode draft,

        @Schema(description = "Only the fields the user changed, e.g. {\"amount\": \"160\"}")
        JsonNode corrections,

        @Schema(example = "dining", description = "The app's category key, when the user picked one. "
                + "Default: the voice service's category, mapped to the app's keys")
        @Size(max = 40, message = "Must be at most 40 characters")
        String categoryKey) {
}
