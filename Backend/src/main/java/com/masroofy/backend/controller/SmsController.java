package com.masroofy.backend.controller;

import com.masroofy.backend.config.OpenApiConfig;
import com.masroofy.backend.dto.request.ConfirmPendingTransactionRequest;
import com.masroofy.backend.dto.request.SmsParseRequest;
import com.masroofy.backend.dto.response.ConfirmPendingTransactionResponse;
import com.masroofy.backend.dto.response.PendingTransactionResponse;
import com.masroofy.backend.dto.response.SmsParseResponse;
import com.masroofy.backend.exception.ErrorResponse;
import com.masroofy.backend.security.AuthenticatedUser;
import com.masroofy.backend.service.PendingTransactionService;
import com.masroofy.backend.service.PendingTransactionService.ConfirmResult;
import com.masroofy.backend.service.SmsService;
import com.masroofy.backend.service.SmsService.ParseResult;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.media.Content;
import io.swagger.v3.oas.annotations.media.Schema;
import io.swagger.v3.oas.annotations.responses.ApiResponse;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import java.net.URI;
import java.util.List;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/sms")
@Tag(name = "SMS", description = "Read bank and wallet SMS with the SMS model (Figma 04 / SMS Capture)")
@SecurityRequirement(name = OpenApiConfig.BEARER_AUTH)
@ApiResponse(responseCode = "400", description = "VALIDATION_FAILED or MALFORMED_REQUEST",
        content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
@ApiResponse(responseCode = "401", description = "Missing, invalid or revoked token",
        content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
public class SmsController {

    private final SmsService smsService;
    private final PendingTransactionService pendingService;

    public SmsController(SmsService smsService, PendingTransactionService pendingService) {
        this.smsService = smsService;
        this.pendingService = pendingService;
    }

    @Operation(summary = "Read one SMS and keep it for review",
            description = "Sends the SMS to the SMS model. When it is a transaction, it is stored as a pending "
                    + "transaction (`id`, status `pending`) for the user to confirm or ignore, and 201 is returned. "
                    + "OTPs, ads, declined or pending payments and other non-transactions are returned with "
                    + "`transaction: false` and are not stored (200). The same SMS text sent again returns the row "
                    + "already stored, with its current status (200), and is not stored twice. When a card number "
                    + "matches one of the user's accounts, that account is returned.")
    @ApiResponse(responseCode = "201", description = "A transaction, stored as pending")
    @ApiResponse(responseCode = "200", description = "Not a transaction (not stored), or this SMS was already stored")
    @ApiResponse(responseCode = "503", description = "SMS_MODEL_UNAVAILABLE: the SMS model is not running",
            content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
    @PostMapping("/parse")
    public ResponseEntity<SmsParseResponse> parse(@AuthenticationPrincipal AuthenticatedUser user,
                                                  @Valid @RequestBody SmsParseRequest request) {
        ParseResult result = smsService.parse(user.userId(), request);
        if (!result.created()) {
            return ResponseEntity.ok(result.response());
        }
        return ResponseEntity.created(URI.create("/api/v1/sms/pending/" + result.response().id()))
                .body(result.response());
    }

    @Operation(summary = "List SMS transactions",
            description = "The user's SMS transactions with this status, newest first. Default: pending (waiting "
                    + "for review). Use `all` for every status.")
    @ApiResponse(responseCode = "200", description = "The SMS transactions")
    @GetMapping("/pending")
    public List<PendingTransactionResponse> list(
            @AuthenticationPrincipal AuthenticatedUser user,
            @Parameter(schema = @Schema(allowableValues = {"pending", "confirmed", "ignored", "all"},
                    defaultValue = "pending"))
            @RequestParam(required = false) String status,
            @Parameter(description = "1 to " + PendingTransactionService.MAX_LIST_LIMIT)
            @RequestParam(defaultValue = "" + PendingTransactionService.DEFAULT_LIST_LIMIT) int limit) {
        return pendingService.list(user.userId(), status, limit);
    }

    @Operation(summary = "Get one SMS transaction")
    @ApiResponse(responseCode = "200", description = "The SMS transaction")
    @ApiResponse(responseCode = "404", description = "NOT_FOUND: no such SMS transaction for this user",
            content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
    @GetMapping("/pending/{id}")
    public PendingTransactionResponse get(@AuthenticationPrincipal AuthenticatedUser user, @PathVariable UUID id) {
        return pendingService.get(user.userId(), id);
    }

    @Operation(summary = "Confirm an SMS transaction",
            description = "Creates the transaction (source `sms`) and marks the SMS confirmed, together. Only the "
                    + "category is required; every other field defaults to what the SMS model read (type from the "
                    + "direction, the matched account, the amount plus its fee for an expense, the merchant as "
                    + "title, the SMS date and time). When the SMS currency is not the account's, send `amount` in "
                    + "the account's currency. Confirming again returns the same transaction (200).")
    @ApiResponse(responseCode = "201", description = "Confirmed: the transaction was created")
    @ApiResponse(responseCode = "200", description = "Already confirmed: the transaction created then")
    @ApiResponse(responseCode = "404", description = "NOT_FOUND: no such SMS transaction for this user",
            content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
    @ApiResponse(responseCode = "409", description = "PENDING_TRANSACTION_RESOLVED: the SMS was ignored",
            content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
    @ApiResponse(responseCode = "422", description = "FX_RATE_UNAVAILABLE: no exchange rate for the account's currency",
            content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
    @PostMapping("/pending/{id}/confirm")
    public ResponseEntity<ConfirmPendingTransactionResponse> confirm(
            @AuthenticationPrincipal AuthenticatedUser user, @PathVariable UUID id,
            @Valid @RequestBody ConfirmPendingTransactionRequest request) {
        ConfirmResult result = pendingService.confirm(user.userId(), id, request);
        if (!result.created()) {
            return ResponseEntity.ok(result.response());
        }
        return ResponseEntity.created(URI.create("/api/v1/transactions/" + result.response().transaction().id()))
                .body(result.response());
    }

    @Operation(summary = "Ignore an SMS transaction",
            description = "Marks the SMS ignored; no transaction is created. Ignoring again is fine.")
    @ApiResponse(responseCode = "200", description = "Ignored")
    @ApiResponse(responseCode = "404", description = "NOT_FOUND: no such SMS transaction for this user",
            content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
    @ApiResponse(responseCode = "409", description = "PENDING_TRANSACTION_RESOLVED: the SMS was already confirmed",
            content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
    @PostMapping("/pending/{id}/ignore")
    public PendingTransactionResponse ignore(@AuthenticationPrincipal AuthenticatedUser user, @PathVariable UUID id) {
        return pendingService.ignore(user.userId(), id);
    }
}
