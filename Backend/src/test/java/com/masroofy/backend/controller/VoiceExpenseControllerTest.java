package com.masroofy.backend.controller;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.masroofy.backend.dto.response.DashboardResponse.AccountRef;
import com.masroofy.backend.dto.request.ParseVoiceTextRequest;
import com.masroofy.backend.dto.response.DashboardResponse.CategoryRef;
import com.masroofy.backend.dto.response.TransactionResponse;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.firebase.FirebaseIdentityClient;
import com.masroofy.backend.firebase.VerifiedToken;
import com.masroofy.backend.model.User;
import com.masroofy.backend.repository.UserRepository;
import com.masroofy.backend.service.TransactionService.CreateResult;
import com.masroofy.backend.service.VoiceExpenseService;
import com.masroofy.backend.service.VoiceServiceClient;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(VoiceExpenseController.class)
@Import(WebLayerTestConfig.class)
class VoiceExpenseControllerTest {

    private static final ObjectMapper JSON = new ObjectMapper();
    private static final UUID USER_ID = UUID.fromString("22222222-2222-2222-2222-222222222222");
    private static final UUID TX_ID = UUID.fromString("44444444-4444-4444-4444-444444444444");
    private static final Instant NOW = Instant.parse("2026-11-20T10:00:00Z");

    private static final String CONFIRM_BODY = """
            {"clientRequestId":"6f1c0b9e-3d1a-4a57-9d55-0d3c2c8f4a10",
             "accountId":"33333333-3333-3333-3333-333333333333",
             "draft":{"amount":150.0,"merchant":"Uber","category":"transport","date":"2026-11-19"},
             "corrections":{"amount":"160"}}""";

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private VoiceServiceClient voice;
    @MockitoBean
    private VoiceExpenseService voiceExpenseService;
    @MockitoBean
    private FirebaseIdentityClient firebase;
    @MockitoBean
    private UserRepository userRepository;

    private void loggedIn() {
        when(firebase.verifyIdToken("good", true)).thenReturn(new VerifiedToken("uid-1", "mariam@example.com"));
        when(userRepository.findByFirebaseUid("uid-1")).thenReturn(Optional.of(new User(USER_ID, "uid-1",
                "mariam@example.com", null, "Mariam Ali", "EGP", "en", "Africa/Cairo", null, NOW, NOW, NOW, NOW)));
    }

    private static TransactionResponse saved() {
        return new TransactionResponse(TX_ID, "EXPENSE", "Uber", "Uber", null,
                new CategoryRef(UUID.randomUUID(), "transport", "Transport"),
                new AccountRef(UUID.fromString("33333333-3333-3333-3333-333333333333"), "Cash"),
                new BigDecimal("160.00"), new BigDecimal("-160.00"), "EGP", new BigDecimal("160.00"),
                LocalDate.of(2026, 11, 19), "12:00", NOW, "voice", "confirmed", NOW);
    }

    @Test
    void everyVoiceEndpointNeedsALogin() throws Exception {
        mvc.perform(post("/api/v1/voice-expenses/parse-text").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"text\":\"150 uber\"}"))
                .andExpect(status().isUnauthorized());
        verifyNoInteractions(voice);
    }

    @Test
    void parseTextReturnsTheDraft() throws Exception {
        loggedIn();
        when(voice.parseText(new ParseVoiceTextRequest("دفعت 150 في Uber", null, "rules", null, null, null)))
                .thenReturn(JSON.readTree("{\"amount\":150.0,\"merchant\":\"Uber\",\"needs_review\":[]}"));

        mvc.perform(post("/api/v1/voice-expenses/parse-text").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"text\":\"دفعت 150 في Uber\",\"extractor\":\"rules\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.amount").value(150.0))
                .andExpect(jsonPath("$.merchant").value("Uber"));
    }

    @Test
    void parseTextPassesTheSpeechRecognizerFieldsOn() throws Exception {
        loggedIn();
        ParseVoiceTextRequest expected = new ParseVoiceTextRequest("دفعت ١٥٠ جنيه في اوبر", null, null, "speech",
                List.of("دفعت ١٥ جنيه في اوبر"), 0.87);
        when(voice.parseText(expected))
                .thenReturn(JSON.readTree("{\"amount\":150.0,\"input_source\":\"speech\"}"));

        mvc.perform(post("/api/v1/voice-expenses/parse-text").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"text\":\"دفعت ١٥٠ جنيه في اوبر\",\"source\":\"speech\","
                                + "\"alternatives\":[\"دفعت ١٥ جنيه في اوبر\"],\"speechConfidence\":0.87}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.input_source").value("speech"));
    }

    @Test
    void parseTextChecksTheSpeechRecognizerFields() throws Exception {
        loggedIn();

        mvc.perform(post("/api/v1/voice-expenses/parse-text").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"text\":\"150 uber\",\"source\":\"radio\",\"speechConfidence\":1.5,"
                                + "\"alternatives\":[\"a\",\"b\",\"c\",\"d\",\"e\",\"f\"]}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.fieldErrors[?(@.field == 'source')].code").value("Pattern"))
                .andExpect(jsonPath("$.fieldErrors[?(@.field == 'speechConfidence')].code").value("DecimalMax"))
                .andExpect(jsonPath("$.fieldErrors[?(@.field == 'alternatives')].code").value("Size"));
        verifyNoInteractions(voice);
    }

    @Test
    void parseTextNeedsText() throws Exception {
        loggedIn();

        mvc.perform(post("/api/v1/voice-expenses/parse-text").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"text\":\" \",\"extractor\":\"magic\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.fieldErrors[?(@.field == 'text')].code").value("NotBlank"))
                .andExpect(jsonPath("$.fieldErrors[?(@.field == 'extractor')].code").value("Pattern"));
        verifyNoInteractions(voice);
    }

    @Test
    void parseAudioPassesTheRecordingOn() throws Exception {
        loggedIn();
        when(voice.parseAudio(any(), eq("2026-11-20T14:00:00+02:00"), eq("ar"), isNull()))
                .thenReturn(JSON.readTree("{\"amount\":150.0,\"transcript\":\"دفعت 150\"}"));

        mvc.perform(multipart("/api/v1/voice-expenses/parse-audio")
                        .file(new MockMultipartFile("file", "note.m4a", "audio/mp4", new byte[] {1, 2, 3}))
                        .param("referenceTime", "2026-11-20T14:00:00+02:00")
                        .param("language", "ar")
                        .header("Authorization", "Bearer good"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.transcript").value("دفعت 150"));
    }

    @Test
    void parseAudioWithoutAFileIsAFieldError() throws Exception {
        loggedIn();

        mvc.perform(multipart("/api/v1/voice-expenses/parse-audio").header("Authorization", "Bearer good"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.fieldErrors[0].field").value("file"));
        verifyNoInteractions(voice);
    }

    @Test
    void confirmReturns201WithLocation() throws Exception {
        loggedIn();
        when(voiceExpenseService.confirm(eq(USER_ID), any())).thenReturn(new CreateResult(saved(), true));

        mvc.perform(post("/api/v1/voice-expenses/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content(CONFIRM_BODY))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "/api/v1/transactions/" + TX_ID))
                .andExpect(jsonPath("$.source").value("voice"))
                .andExpect(jsonPath("$.amount").value("160.00"));
    }

    @Test
    void aRetriedConfirmIs200() throws Exception {
        loggedIn();
        when(voiceExpenseService.confirm(eq(USER_ID), any())).thenReturn(new CreateResult(saved(), false));

        mvc.perform(post("/api/v1/voice-expenses/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content(CONFIRM_BODY))
                .andExpect(status().isOk())
                .andExpect(header().doesNotExist("Location"));
    }

    @Test
    void confirmNeedsTheIdsAndTheDraft() throws Exception {
        loggedIn();

        mvc.perform(post("/api/v1/voice-expenses/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.fieldErrors[?(@.field == 'clientRequestId')].code").value("NotNull"))
                .andExpect(jsonPath("$.fieldErrors[?(@.field == 'accountId')].code").value("NotNull"))
                .andExpect(jsonPath("$.fieldErrors[?(@.field == 'draft')].code").value("NotNull"));
        verifyNoInteractions(voiceExpenseService);
    }

    @Test
    void voiceServiceErrorsUseTheUsualErrorBody() throws Exception {
        loggedIn();
        when(voice.parseText(any())).thenThrow(new ApiException(ErrorCode.VOICE_INPUT_REJECTED,
                "No amount was found.", Map.of("voiceErrorCode", "amount_required"), List.of(), null));

        mvc.perform(post("/api/v1/voice-expenses/parse-text").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"text\":\"hello\"}"))
                .andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.code").value("VOICE_INPUT_REJECTED"))
                .andExpect(jsonPath("$.message").value("No amount was found."))
                .andExpect(jsonPath("$.details.voiceErrorCode").value("amount_required"));
    }

    @Test
    void aDownVoiceServiceIs503() throws Exception {
        loggedIn();
        when(voice.health()).thenThrow(new ApiException(ErrorCode.VOICE_SERVICE_UNAVAILABLE));

        mvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders
                        .get("/api/v1/voice-expenses/health").header("Authorization", "Bearer good"))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.code").value("VOICE_SERVICE_UNAVAILABLE"));
    }
}
