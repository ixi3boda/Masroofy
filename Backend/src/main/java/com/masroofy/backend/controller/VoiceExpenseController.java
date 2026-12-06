package com.masroofy.backend.controller;

import com.fasterxml.jackson.databind.JsonNode;
import com.masroofy.backend.config.OpenApiConfig;
import com.masroofy.backend.dto.request.ConfirmVoiceExpenseRequest;
import com.masroofy.backend.dto.request.ParseVoiceTextRequest;
import com.masroofy.backend.dto.response.TransactionResponse;
import com.masroofy.backend.exception.ErrorResponse;
import com.masroofy.backend.security.AuthenticatedUser;
import com.masroofy.backend.service.TransactionService.CreateResult;
import com.masroofy.backend.service.VoiceExpenseService;
import com.masroofy.backend.service.VoiceServiceClient;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.media.Content;
import io.swagger.v3.oas.annotations.media.Schema;
import io.swagger.v3.oas.annotations.responses.ApiResponse;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import java.net.URI;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RequestPart;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

/**
 * Voice entry: the Python voice service (Agents/voice-model) turns a recording or a typed sentence into a draft,
 * the user reviews it, and confirm saves it as a transaction. parse-* save nothing.
 */
@RestController
@RequestMapping("/api/v1/voice-expenses")
@Tag(name = "Voice entry", description = "Speak or type an expense, review the draft, then save it")
@SecurityRequirement(name = OpenApiConfig.BEARER_AUTH)
@ApiResponse(responseCode = "400", description = "VALIDATION_FAILED or MALFORMED_REQUEST",
        content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
@ApiResponse(responseCode = "401", description = "Missing, invalid or revoked token",
        content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
@ApiResponse(responseCode = "422", description = "VOICE_INPUT_REJECTED: the voice service could not use the input; "
        + "its own error code is in details.voiceErrorCode",
        content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
@ApiResponse(responseCode = "503", description = "VOICE_SERVICE_UNAVAILABLE: the voice service is down or timed out",
        content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
public class VoiceExpenseController {

    private final VoiceServiceClient voice;
    private final VoiceExpenseService voiceExpenseService;

    public VoiceExpenseController(VoiceServiceClient voice, VoiceExpenseService voiceExpenseService) {
        this.voice = voice;
        this.voiceExpenseService = voiceExpenseService;
    }

    @Operation(summary = "Status of the voice service")
    @GetMapping("/health")
    public JsonNode health() {
        return voice.health();
    }

    @Operation(summary = "Turn a typed sentence, or the phone's speech recognizer text, into a draft",
            description = "The main voice path: the app runs Android's speech recognizer and sends its text here with "
                    + "`source: speech`, its other guesses in `alternatives` and its confidence in "
                    + "`speechConfidence`. Returns the voice service's draft (snake_case fields); `input_source` says "
                    + "where the text came from. Nothing is saved. Several expenses in one sentence come back in "
                    + "`items` (see parse-audio).")
    @PostMapping(value = "/parse-text", consumes = MediaType.APPLICATION_JSON_VALUE)
    public JsonNode parseText(@Valid @RequestBody ParseVoiceTextRequest request) {
        return voice.parseText(request);
    }

    @Operation(summary = "Turn a recording into a draft",
            description = "Fallback when the phone cannot recognize the speech itself (no Google speech service, or "
                    + "offline without an Arabic offline pack): the server transcribes it. A recording kept offline "
                    + "and sent later must carry the time it was spoken in `referenceTime`. Multipart upload, at most 10 MB (.m4a, .wav, .mp3, .ogg...). Returns the voice service's "
                    + "draft with the transcript. Nothing is saved. One recording can hold several expenses: when "
                    + "`expense_count` > 1, show every entry of `items` and confirm each one separately (its own "
                    + "`clientRequestId`); the top-level fields are only the first expense.")
    @PostMapping(value = "/parse-audio", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public JsonNode parseAudio(@RequestPart("file") MultipartFile file,
                               @RequestParam(value = "referenceTime", required = false) String referenceTime,
                               @RequestParam(value = "language", required = false) String language,
                               @RequestParam(value = "extractor", required = false) String extractor) {
        return voice.parseAudio(file, referenceTime, language, extractor);
    }

    @Operation(summary = "Save a reviewed draft",
            description = "Applies the user's corrections and saves the transaction with the same rules as Add "
                    + "Expense / Add Income. The source is `voice` for speech (recognizer text or a recording) and `text` for "
                    + "a typed sentence. "
                    + "Sending the same `clientRequestId` again returns the first transaction (200).")
    @ApiResponse(responseCode = "201", description = "Saved")
    @ApiResponse(responseCode = "200", description = "Already saved by an earlier request with this clientRequestId")
    @ApiResponse(responseCode = "409", description = "IDEMPOTENCY_KEY_REUSED",
            content = @Content(schema = @Schema(implementation = ErrorResponse.class)))
    @PostMapping(value = "/confirm", consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<TransactionResponse> confirm(@AuthenticationPrincipal AuthenticatedUser user,
                                                       @Valid @RequestBody ConfirmVoiceExpenseRequest request) {
        CreateResult result = voiceExpenseService.confirm(user.userId(), request);
        if (!result.created()) {
            return ResponseEntity.ok(result.transaction());
        }
        return ResponseEntity.created(URI.create("/api/v1/transactions/" + result.transaction().id()))
                .body(result.transaction());
    }
}
