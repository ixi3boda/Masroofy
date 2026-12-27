package com.masroofy.backend.smsmodel;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

/** The SMS model's answer, as returned by POST /v1/sms/parse of the model service. */
@JsonIgnoreProperties(ignoreUnknown = true)
public record SmsPrediction(
        @JsonProperty("is_transaction") Boolean transaction,
        @JsonProperty("type") String type,
        @JsonProperty("amount") Double amount,
        @JsonProperty("currency") String currency,
        @JsonProperty("fee") Double fee,
        @JsonProperty("balance_after") Double balanceAfter,
        @JsonProperty("merchant") String merchant,
        @JsonProperty("channel") String channel,
        @JsonProperty("datetime") String datetime,
        @JsonProperty("account_last4") String accountLast4,
        @JsonProperty("confidence") Double confidence,
        @JsonProperty("reason") String reason) {
}
