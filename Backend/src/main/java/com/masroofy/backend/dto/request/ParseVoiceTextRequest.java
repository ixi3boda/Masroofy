package com.masroofy.backend.dto.request;

import io.swagger.v3.oas.annotations.media.ArraySchema;
import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.List;

/**
 * A sentence for the voice service: typed by the user, or written by the phone's speech recognizer
 * (Android SpeechRecognizer), e.g. "دفعت ١٥٠ جنيه في اوبر امبارح".
 */
public record ParseVoiceTextRequest(
        @Schema(example = "دفعت ١٥٠ جنيه في اوبر امبارح")
        @NotBlank(message = "Enter a sentence")
        @Size(max = 2000, message = "Must be at most 2000 characters")
        String text,

        @Schema(example = "2026-11-20T14:00:00+02:00",
                description = "When the user spoke, with offset; resolves words like \"yesterday\". Default: now")
        String referenceTime,

        @Schema(example = "rules", allowableValues = {"rules", "llm", "hybrid"},
                description = "How to extract the fields. Default: the voice service's setting")
        @Pattern(regexp = "rules|llm|hybrid", message = "Must be rules, llm or hybrid")
        String extractor,

        @Schema(example = "speech", allowableValues = {"typed", "speech"},
                description = "speech when the phone's speech recognizer wrote `text`; the transaction is then saved "
                        + "with source `voice`. Default: typed")
        @Pattern(regexp = "typed|speech", message = "Must be typed or speech")
        String source,

        @ArraySchema(arraySchema = @Schema(description = "The recognizer's other guesses, best first (speech only). "
                + "The voice service uses the one it understands best."),
                schema = @Schema(example = "دفعت ١٥ جنيه في اوبر امبارح"))
        @Size(max = 5, message = "Must have at most 5 guesses")
        List<@NotBlank(message = "Must not be blank") @Size(max = 2000, message = "Must be at most 2000 characters")
                String> alternatives,

        @Schema(example = "0.87", description = "The recognizer's confidence in `text`, 0 to 1 (speech only). "
                + "Leave it out when the recognizer gives none. A low value flags the amount for review.")
        @DecimalMin(value = "0.0", message = "Must be between 0 and 1")
        @DecimalMax(value = "1.0", message = "Must be between 0 and 1")
        Double speechConfidence) {
}
