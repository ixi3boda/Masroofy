package com.masroofy.backend.controller;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.masroofy.backend.dto.response.TransactionResponse;
import com.masroofy.backend.dto.response.VoiceParseResponse;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.firebase.FirebaseIdentityClient;
import com.masroofy.backend.firebase.VerifiedToken;
import com.masroofy.backend.model.User;
import com.masroofy.backend.repository.UserRepository;
import com.masroofy.backend.service.TransactionService.CreateResult;
import com.masroofy.backend.service.VoiceService;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(VoiceController.class)
@Import(WebLayerTestConfig.class)
class VoiceControllerTest {

    private static final UUID USER_ID = UUID.fromString("22222222-2222-2222-2222-222222222222");
    private static final UUID TX_ID = UUID.fromString("44444444-4444-4444-4444-444444444444");
    private static final UUID ACCOUNT_ID = UUID.fromString("55555555-5555-5555-5555-555555555555");
    private static final Instant NOW = Instant.parse("2026-12-06T10:00:00Z");

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private VoiceService voiceService;
    @MockitoBean
    private FirebaseIdentityClient firebase;
    @MockitoBean
    private UserRepository userRepository;

    private void loggedIn() {
        when(firebase.verifyIdToken("good", true)).thenReturn(new VerifiedToken("uid-1", "mariam@example.com"));
        when(userRepository.findByFirebaseUid("uid-1")).thenReturn(Optional.of(new User(USER_ID, "uid-1",
                "mariam@example.com", null, "Mariam Ali", "EGP", "en", "Africa/Cairo", null, NOW, NOW, NOW, NOW, 0)));
    }

    private static String confirmBody(String clientRequestId, String amount, String date) {
        return """
                {"clientRequestId": %s, "type": "EXPENSE", "amount": %s, "title": "Groceries",
                 "categoryKey": "groceries", "date": %s, "accountId": "%s"}"""
                .formatted(clientRequestId == null ? "null" : "\"" + clientRequestId + "\"",
                        amount == null ? "null" : "\"" + amount + "\"", date == null ? "null" : "\"" + date + "\"",
                        ACCOUNT_ID);
    }

    private static TransactionResponse saved() {
        return new TransactionResponse(TX_ID, "EXPENSE", "Groceries", "Groceries", null, null, null,
                new BigDecimal("250.00"), new BigDecimal("-250.00"), "EGP", new BigDecimal("250.00"),
                LocalDate.of(2026, 12, 5), null, NOW, "voice", "confirmed", NOW);
    }

    @Test
    void everyVoiceEndpointNeedsALogin() throws Exception {
        mvc.perform(post("/api/v1/voice/parse").contentType(MediaType.APPLICATION_JSON).content("{\"text\":\"x\"}"))
                .andExpect(status().isUnauthorized());
        mvc.perform(post("/api/v1/voice/confirm").contentType(MediaType.APPLICATION_JSON)
                        .content(confirmBody(UUID.randomUUID().toString(), "1.00", "2026-12-05")))
                .andExpect(status().isUnauthorized());
        verifyNoInteractions(voiceService);
    }

    @Test
    void parseReturnsTheDraftInCamelCaseWithMoneyAsAString() throws Exception {
        loggedIn();
        when(voiceService.parse(eq(USER_ID), any())).thenReturn(new VoiceParseResponse("EXPENSE",
                new BigDecimal("250.00"), "EGP", null, "groceries", LocalDate.of(2026, 12, 5), null, null,
                "صرفت 250 على groceries امبارح", List.of(), 0.9, 1, null));

        mvc.perform(post("/api/v1/voice/parse").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"text\":\"صرفت 250 على groceries امبارح\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.type").value("EXPENSE"))
                .andExpect(jsonPath("$.amount").value("250.00"))
                .andExpect(jsonPath("$.currency").value("EGP"))
                .andExpect(jsonPath("$.categoryKey").value("groceries"))
                .andExpect(jsonPath("$.date").value("2026-12-05"))
                .andExpect(jsonPath("$.needsReview").isEmpty())
                .andExpect(jsonPath("$.expenseCount").value(1))
                .andExpect(jsonPath("$.merchant").doesNotExist())
                .andExpect(jsonPath("$.items").doesNotExist())
                .andExpect(jsonPath("$.transaction_type").doesNotExist());
    }

    @Test
    void parseChecksTheText() throws Exception {
        loggedIn();
        for (String body : List.of("{\"text\":\"   \"}", "{}", "{\"text\":\"" + "a".repeat(1001) + "\"}")) {
            mvc.perform(post("/api/v1/voice/parse").header("Authorization", "Bearer good")
                            .contentType(MediaType.APPLICATION_JSON).content(body))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                    .andExpect(jsonPath("$.fieldErrors[0].field").value("text"));
        }
        verifyNoInteractions(voiceService);
    }

    @Test
    void modelDownIsA503() throws Exception {
        loggedIn();
        when(voiceService.parse(eq(USER_ID), any())).thenThrow(new ApiException(ErrorCode.VOICE_MODEL_UNAVAILABLE));

        mvc.perform(post("/api/v1/voice/parse").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"text\":\"paid 50\"}"))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.code").value("VOICE_MODEL_UNAVAILABLE"));
    }

    @Test
    void confirmIsA201WithTheTransactionsLocation() throws Exception {
        loggedIn();
        when(voiceService.confirm(eq(USER_ID), any())).thenReturn(new CreateResult(saved(), true));

        mvc.perform(post("/api/v1/voice/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(confirmBody(UUID.randomUUID().toString(), "250.00", "2026-12-05")))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "/api/v1/transactions/" + TX_ID))
                .andExpect(jsonPath("$.id").value(TX_ID.toString()))
                .andExpect(jsonPath("$.source").value("voice"))
                .andExpect(jsonPath("$.amount").value("250.00"));
    }

    @Test
    void theSameClientRequestIdAgainIsA200() throws Exception {
        loggedIn();
        when(voiceService.confirm(eq(USER_ID), any())).thenReturn(new CreateResult(saved(), false));

        mvc.perform(post("/api/v1/voice/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(confirmBody(UUID.randomUUID().toString(), "250.00", "2026-12-05")))
                .andExpect(status().isOk())
                .andExpect(header().doesNotExist("Location"))
                .andExpect(jsonPath("$.id").value(TX_ID.toString()));
    }

    @Test
    void confirmUsesTheAddTransactionRules() throws Exception {
        loggedIn();

        mvc.perform(post("/api/v1/voice/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content(confirmBody(null, "0", null)))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.fieldErrors[?(@.field == 'clientRequestId')]").exists())
                .andExpect(jsonPath("$.fieldErrors[?(@.field == 'amount')]").exists())
                .andExpect(jsonPath("$.fieldErrors[?(@.field == 'date')]").exists());
        verifyNoInteractions(voiceService);
    }

    @Test
    void aReusedClientRequestIdIsA409() throws Exception {
        loggedIn();
        when(voiceService.confirm(eq(USER_ID), any())).thenThrow(new ApiException(ErrorCode.IDEMPOTENCY_KEY_REUSED));

        mvc.perform(post("/api/v1/voice/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(confirmBody(UUID.randomUUID().toString(), "260.00", "2026-12-05")))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("IDEMPOTENCY_KEY_REUSED"));
    }
}
