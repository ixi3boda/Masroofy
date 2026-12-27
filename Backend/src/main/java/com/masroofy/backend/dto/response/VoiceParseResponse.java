package com.masroofy.backend.dto.response;

import com.fasterxml.jackson.annotation.JsonFormat;
import com.fasterxml.jackson.annotation.JsonInclude;
import io.swagger.v3.oas.annotations.media.Schema;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.List;

/**
 * What the voice model read from one sentence: a draft for the user to review, then send to
 * POST /api/v1/voice/confirm. Nothing is stored. Money is a string with two decimals. Fields the sentence does not
 * contain are left out. When the sentence holds several expenses, {@code items} lists each of them (same shape) and
 * the top-level fields are the first one.
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record VoiceParseResponse(
        @Schema(example = "EXPENSE", allowableValues = {"EXPENSE", "INCOME"}) String type,
        @JsonFormat(shape = JsonFormat.Shape.STRING)
        @Schema(implementation = String.class, format = "decimal", example = "\"250.00\"",
                description = "Absent when no amount was heard (then needsReview contains amount)") BigDecimal amount,
        @Schema(example = "EGP") String currency,
        @Schema(example = "Carrefour") String merchant,
        @Schema(example = "groceries", description = "The app's category key, mapped from the voice model's category")
        String categoryKey,
        @Schema(description = "Local date in the user's time zone; words like \"yesterday\" are resolved") LocalDate date,
        @Schema(example = "14:30", description = "HH:mm, when the sentence says a time") String time,
        String note,
        @Schema(description = "The sentence as the model read it (top level only). For speech with alternatives: the "
                + "recognizer guess it used, which may differ from `text`") String transcript,
        @Schema(example = "[\"amount\"]", description = "Fields the user should check before saving. For speech, "
                + "contains amount when the recognizer's confidence was below 0.5")
        List<String> needsReview,
        @Schema(example = "0.95", description = "The model's confidence in the amount, 0 to 1") Double confidence,
        @Schema(example = "1", description = "How many expenses the sentence holds (top level only)") Integer expenseCount,
        @Schema(description = "Every expense found, when expenseCount > 1") List<VoiceParseResponse> items) {
}
