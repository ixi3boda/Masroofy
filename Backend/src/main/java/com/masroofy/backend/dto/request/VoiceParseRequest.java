package com.masroofy.backend.dto.request;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** A sentence about an expense or an income: typed, or written by the phone's speech recognizer. */
public record VoiceParseRequest(
        @Schema(example = "صرفت 250 على groceries امبارح",
                description = "Egyptian Arabic, English or a mix of both. At most 1000 characters (the voice model's limit)")
        @NotBlank(message = "Enter a sentence")
        @Size(max = 1000, message = "Must be at most 1000 characters")
        String text) {

    @Override
    public String toString() {
        return "VoiceParseRequest[text=(" + (text == null ? 0 : text.length()) + " chars)]";
    }
}
