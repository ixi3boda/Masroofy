package com.masroofy.backend.voicemodel;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.math.BigDecimal;
import java.util.List;
import java.util.Map;

/**
 * The voice model's draft, as returned by POST /v1/expenses/parse-text of the model service (its ExpenseDraft).
 * Unknown fields are ignored, so a new model field never breaks the backend. {@code amount} is null when no amount
 * was heard; {@code category} is one of the model's own category ids; {@code items} lists every expense found when
 * the sentence holds several ({@code expenseCount} > 1).
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record VoicePrediction(
        @JsonProperty("transaction_type") String transactionType,
        @JsonProperty("amount") BigDecimal amount,
        @JsonProperty("currency") String currency,
        @JsonProperty("merchant") String merchant,
        @JsonProperty("category") String category,
        @JsonProperty("date") String date,
        @JsonProperty("time") String time,
        @JsonProperty("note") String note,
        @JsonProperty("confidence") Map<String, Double> confidence,
        @JsonProperty("needs_review") List<String> needsReview,
        @JsonProperty("transcript") String transcript,
        @JsonProperty("expense_count") Integer expenseCount,
        @JsonProperty("items") List<VoicePrediction> items) {
}
