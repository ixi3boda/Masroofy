package com.masroofy.backend.dto.response;

/** The confirmed SMS and the transaction it became. */
public record ConfirmPendingTransactionResponse(PendingTransactionResponse pending, TransactionResponse transaction) {
}
