package com.masroofy.backend.dto.request;

import io.swagger.v3.oas.annotations.media.Schema;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** One bank or wallet SMS, exactly as received on the phone. */
public record SmsParseRequest(
        @Schema(example = "CIB", description = "Sender name shown on the phone, if known")
        @Size(max = 60, message = "Sender must be at most 60 characters")
        String sender,

        @Schema(example = "CIB: Purchase of EGP 850.00 at CARREFOUR using card **4821 on 28 Oct 2026 14:32")
        @NotBlank(message = "Paste the SMS text")
        @Size(max = 2000, message = "The SMS must be at most 2000 characters")
        String body) {

    @Override
    public String toString() {
        return "SmsParseRequest[sender=" + sender + ", body=(" + (body == null ? 0 : body.length()) + " chars)]";
    }
}
