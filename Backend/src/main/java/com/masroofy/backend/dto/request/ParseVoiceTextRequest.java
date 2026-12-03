package com.masroofy.backend.dto.request;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/** A typed sentence for the voice service, e.g. "دفعت 150 جنيه في Uber امبارح". */
public record ParseVoiceTextRequest(
        @Schema(example = "دفعت 150 جنيه في Uber امبارح")
        @NotBlank(message = "Enter a sentence")
        @Size(max = 2000, message = "Must be at most 2000 characters")
        String text,

        @Schema(example = "2026-11-20T14:00:00+02:00",
                description = "When the user spoke, with offset; resolves words like \"yesterday\". Default: now")
        String referenceTime,

        @Schema(example = "rules", allowableValues = {"rules", "llm", "hybrid"},
                description = "How to extract the fields. Default: the voice service's setting")
        @Pattern(regexp = "rules|llm|hybrid", message = "Must be rules, llm or hybrid")
        String extractor) {
}
