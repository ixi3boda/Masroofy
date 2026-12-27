package com.masroofy.backend.controller;

import com.masroofy.backend.config.OpenApiConfig;
import com.masroofy.backend.dto.request.CreateTransactionRequest;
import com.masroofy.backend.dto.request.VoiceParseRequest;
import com.masroofy.backend.dto.response.TransactionResponse;
import com.masroofy.backend.dto.response.VoiceParseResponse;
import com.masroofy.backend.exception.ErrorResponse;
import com.masroofy.backend.security.AuthenticatedUser;
import com.masroofy.backend.service.TransactionService.CreateResult;
import com.masroofy.backend.service.VoiceService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.media.Content;
import io.swagger.v3.oas.annotations.media.Schema;
import io.swagger.v3.oas.annotations.responses.ApiResponse;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import java.net.URI;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/voice")
@Tag(name = "Voice", description = "Read a spoken or typed expense with the voice model, then save it (Figma 06 / Voice)")
@SecurityRequirement(name = OpenApiConfig.BEARER_AUTH)
@ApiResponse(responseCode = "400", description = "VALIDATION_FAILED or MALFORMED_REQUEST",
        content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
@ApiResponse(responseCode = "401", description = "Missing, invalid or revoked token",
        content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
public class VoiceController {

    private final VoiceService voiceService;

    public VoiceController(VoiceService voiceService) {
        this.voiceService = voiceService;
    }

    @Operation(summary = "Read a sentence and return a draft",
            description = "Sends the sentence (typed, or the phone speech recognizer's text) to the voice model and "
                    + "returns what it read: type, amount, merchant, the app's category key, date and time. Nothing "
                    + "is stored: the user reviews the draft and saves it with confirm. A sentence without an amount "
                    + "is not an error: `amount` is absent and `needsReview` contains it. Several expenses in one "
                    + "sentence come back in `items`. With `source: speech` the app may also send the recognizer's "
                    + "other guesses (`alternatives`) and its confidence (`speechConfidence`): the model reads the "
                    + "guess that gives the most complete expense (`transcript` is that guess) and flags the amount "
                    + "when the confidence is below 0.5. Those two fields with typed text are a 400.")
    @ApiResponse(responseCode = "200", description = "The draft")
    @ApiResponse(responseCode = "503", description = "VOICE_MODEL_UNAVAILABLE: the voice model is not running",
            content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
    @PostMapping("/parse")
    public VoiceParseResponse parse(@AuthenticationPrincipal AuthenticatedUser user,
                                    @Valid @RequestBody VoiceParseRequest request) {
        return voiceService.parse(user.userId(), request);
    }

    @Operation(summary = "Save a reviewed voice entry",
            description = "The same body and rules as POST /api/v1/transactions (Add Expense / Add Income); the "
                    + "transaction is saved with source `voice`. The voice model is not called. Sending the same "
                    + "`clientRequestId` again returns the first transaction (200).")
    @ApiResponse(responseCode = "201", description = "Saved")
    @ApiResponse(responseCode = "200", description = "Already saved by an earlier request with this clientRequestId")
    @ApiResponse(responseCode = "409", description = "IDEMPOTENCY_KEY_REUSED: this clientRequestId saved a different "
            + "transaction", content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
    @ApiResponse(responseCode = "422", description = "FX_RATE_UNAVAILABLE: no exchange rate for the account's currency",
            content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
    @PostMapping("/confirm")
    public ResponseEntity<TransactionResponse> confirm(@AuthenticationPrincipal AuthenticatedUser user,
                                                       @Valid @RequestBody CreateTransactionRequest request) {
        CreateResult result = voiceService.confirm(user.userId(), request);
        if (!result.created()) {
            return ResponseEntity.ok(result.transaction());
        }
        return ResponseEntity.created(URI.create("/api/v1/transactions/" + result.transaction().id()))
                .body(result.transaction());
    }
}
