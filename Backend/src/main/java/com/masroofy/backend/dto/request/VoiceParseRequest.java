package com.masroofy.backend.dto.request;

import com.fasterxml.jackson.annotation.JsonIgnore;
import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.List;

/**
 * A sentence about an expense or an income: typed, or written by the phone's speech recognizer. For speech, the app
 * may also send the recognizer's other guesses and its confidence; the voice model then reads the guess it
 * understands best and flags the amount when the recognizer was unsure. {@code alternatives} and
 * {@code speechConfidence} are only accepted with {@code source = speech} (checked by VoiceService).
 */
public record VoiceParseRequest(
        @Schema(example = "صرفت 250 على groceries امبارح",
                description = "Egyptian Arabic, English or a mix of both. At most 1000 characters (the voice model's limit). "
                        + "For speech: the recognizer's best guess")
        @NotBlank(message = "Enter a sentence")
        @Size(max = 1000, message = "Must be at most 1000 characters")
        String text,

        @Schema(example = "speech", allowableValues = {"typed", "speech"}, defaultValue = "typed",
                description = "speech when the phone's speech recognizer wrote `text`")
        @Pattern(regexp = "typed|speech", message = "Must be typed or speech")
        String source,

        @Schema(example = "[\"دفعت ١٥ جنيه في اوبر امبارح\"]",
                description = "Speech only: the recognizer's other guesses, best first; at most 5, each 1-1000 "
                        + "characters. The voice model reads the one that gives the most complete expense; "
                        + "`transcript` in the answer is the guess it used")
        @Size(max = 5, message = "At most 5 alternatives")
        List<@NotBlank(message = "Must not be blank") @Size(max = 1000, message = "Must be at most 1000 characters")
                String> alternatives,

        @Schema(example = "0.87", minimum = "0", maximum = "1",
                description = "Speech only: the recognizer's confidence in `text`, 0 to 1. Below 0.5 the amount is "
                        + "flagged in needsReview. Leave it out when the recognizer gives none (Android: 0 or -1)")
        @DecimalMin(value = "0.0", message = "Must be between 0 and 1")
        @DecimalMax(value = "1.0", message = "Must be between 0 and 1")
        Double speechConfidence) {

    public static final String SOURCE_TYPED = "typed";
    public static final String SOURCE_SPEECH = "speech";

    /** Typed text, no speech fields. */
    public static VoiceParseRequest typed(String text) {
        return new VoiceParseRequest(text, null, null, null);
    }

    /** True when the phone's speech recognizer wrote the text; absent means typed. */
    @JsonIgnore
    public boolean isSpeech() {
        return SOURCE_SPEECH.equals(source);
    }

    @Override
    public String toString() {
        // Never log what the user said.
        return "VoiceParseRequest[text=(" + (text == null ? 0 : text.length()) + " chars), source=" + source
                + ", alternatives=" + (alternatives == null ? 0 : alternatives.size())
                + ", speechConfidence=" + speechConfidence + "]";
    }
}
