package com.masroofy.backend.dto.response;

import com.fasterxml.jackson.annotation.JsonInclude;
import io.swagger.v3.oas.annotations.media.Schema;
import java.util.List;

/** One page of the user's transactions, newest first. */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record TransactionPageResponse(
        @Schema(description = "Newest first; the same fields as GET /api/v1/transactions/{id}")
        List<TransactionResponse> items,
        @Schema(description = "Send as `cursor` to get the next page; absent on the last page")
        String nextCursor) {
}
