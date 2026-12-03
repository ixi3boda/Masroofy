package com.masroofy.backend.controller;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.masroofy.backend.dto.response.ConfirmPendingTransactionResponse;
import com.masroofy.backend.dto.response.PendingTransactionResponse;
import com.masroofy.backend.dto.response.SmsParseResponse;
import com.masroofy.backend.dto.response.TransactionResponse;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.firebase.FirebaseIdentityClient;
import com.masroofy.backend.firebase.VerifiedToken;
import com.masroofy.backend.model.User;
import com.masroofy.backend.repository.UserRepository;
import com.masroofy.backend.service.PendingTransactionService;
import com.masroofy.backend.service.PendingTransactionService.ConfirmResult;
import com.masroofy.backend.service.SmsService;
import com.masroofy.backend.service.SmsService.ParseResult;
import java.util.List;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(SmsController.class)
@Import(WebLayerTestConfig.class)
class SmsControllerTest {

    private static final UUID USER_ID = UUID.fromString("22222222-2222-2222-2222-222222222222");
    private static final Instant NOW = Instant.parse("2026-12-03T10:00:00Z");
    private static final String SMS = "CIB: Purchase of EGP 850.00 at CARREFOUR using card **4821 on 28 Oct 2026 14:32";

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private SmsService smsService;
    @MockitoBean
    private PendingTransactionService pendingService;
    @MockitoBean
    private FirebaseIdentityClient firebase;
    @MockitoBean
    private UserRepository userRepository;

    private void loggedIn() {
        when(firebase.verifyIdToken("good", true)).thenReturn(new VerifiedToken("uid-1", "mariam@example.com"));
        when(userRepository.findByFirebaseUid("uid-1")).thenReturn(Optional.of(new User(USER_ID, "uid-1",
                "mariam@example.com", null, "Mariam Ali", "EGP", "en", "Africa/Cairo", null, NOW, NOW, NOW, NOW)));
    }

    private static String body(String sms) {
        return "{\"sender\":\"CIB\",\"body\":" + (sms == null ? "null" : "\"" + sms + "\"") + "}";
    }

    private static final UUID PENDING_ID = UUID.fromString("33333333-3333-3333-3333-333333333333");
    private static final UUID TX_ID = UUID.fromString("44444444-4444-4444-4444-444444444444");

    private static SmsParseResponse stored(String status) {
        return new SmsParseResponse(PENDING_ID, status, true, "debit", "OUT", new BigDecimal("850.00"), "EGP", null,
                null, "CARREFOUR", "card", LocalDate.of(2026, 10, 28), "14:32", "4821",
                new SmsParseResponse.AccountRef(UUID.randomUUID(), "CIB Account"), 0.98, null);
    }

    private static PendingTransactionResponse pendingResponse(String status, UUID transactionId) {
        return new PendingTransactionResponse(PENDING_ID, status, "CIB", SMS, NOW, "debit", "OUT",
                new BigDecimal("850.00"), "EGP", new BigDecimal("1.00"), null, "CARREFOUR", "card",
                LocalDate.of(2026, 10, 28), "14:32", "4821", null, 0.98, transactionId,
                transactionId == null ? null : NOW);
    }

    @Test
    void aNewTransactionIsStoredAndIsA201WithItsLocation() throws Exception {
        loggedIn();
        when(smsService.parse(eq(USER_ID), any())).thenReturn(new ParseResult(stored("pending"), true));

        mvc.perform(post("/api/v1/sms/parse").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content(body(SMS)))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "/api/v1/sms/pending/" + PENDING_ID))
                .andExpect(jsonPath("$.id").value(PENDING_ID.toString()))
                .andExpect(jsonPath("$.status").value("pending"))
                .andExpect(jsonPath("$.transaction").value(true))
                .andExpect(jsonPath("$.type").value("debit"))
                .andExpect(jsonPath("$.direction").value("OUT"))
                .andExpect(jsonPath("$.amount").value("850.00"))
                .andExpect(jsonPath("$.merchant").value("CARREFOUR"))
                .andExpect(jsonPath("$.date").value("2026-10-28"))
                .andExpect(jsonPath("$.time").value("14:32"))
                .andExpect(jsonPath("$.account.name").value("CIB Account"))
                .andExpect(jsonPath("$.confidence").value(0.98))
                .andExpect(jsonPath("$.fee").doesNotExist())
                .andExpect(jsonPath("$.reason").doesNotExist());
    }

    @Test
    void theSameSmsAgainOrANonTransactionIsA200() throws Exception {
        loggedIn();
        when(smsService.parse(eq(USER_ID), any())).thenReturn(new ParseResult(stored("confirmed"), false),
                new ParseResult(new SmsParseResponse(null, null, false, null, null, null, null, null, null, null, null,
                        null, null, null, null, 0.99, null), false));

        mvc.perform(post("/api/v1/sms/parse").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content(body(SMS)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("confirmed"));
        mvc.perform(post("/api/v1/sms/parse").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content(body("Your OTP is 1234")))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.transaction").value(false))
                .andExpect(jsonPath("$.id").doesNotExist())
                .andExpect(jsonPath("$.status").doesNotExist());
    }

    @Test
    void listPassesStatusAndLimit() throws Exception {
        loggedIn();
        when(pendingService.list(USER_ID, "all", 20)).thenReturn(List.of(pendingResponse("pending", null)));
        when(pendingService.list(USER_ID, null, 50)).thenReturn(List.of());

        mvc.perform(get("/api/v1/sms/pending?status=all&limit=20").header("Authorization", "Bearer good"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].id").value(PENDING_ID.toString()))
                .andExpect(jsonPath("$[0].fee").value("1.00"))
                .andExpect(jsonPath("$[0].body").value(SMS))
                .andExpect(jsonPath("$[0].transactionId").doesNotExist());
        mvc.perform(get("/api/v1/sms/pending").header("Authorization", "Bearer good"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$").isEmpty());
    }

    @Test
    void confirmIsA201AndConfirmingAgainA200() throws Exception {
        loggedIn();
        TransactionResponse tx = new TransactionResponse(TX_ID, "EXPENSE", "CARREFOUR", "CARREFOUR", null, null, null,
                new BigDecimal("851.00"), new BigDecimal("-851.00"), "EGP", new BigDecimal("851.00"),
                LocalDate.of(2026, 10, 28), "14:32", NOW, "sms", "confirmed", NOW);
        ConfirmPendingTransactionResponse body = new ConfirmPendingTransactionResponse(
                pendingResponse("confirmed", TX_ID), tx);
        when(pendingService.confirm(eq(USER_ID), eq(PENDING_ID), any()))
                .thenReturn(new ConfirmResult(body, true), new ConfirmResult(body, false));
        String request = "{\"categoryKey\":\"groceries\"}";

        mvc.perform(post("/api/v1/sms/pending/" + PENDING_ID + "/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content(request))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "/api/v1/transactions/" + TX_ID))
                .andExpect(jsonPath("$.pending.status").value("confirmed"))
                .andExpect(jsonPath("$.pending.transactionId").value(TX_ID.toString()))
                .andExpect(jsonPath("$.transaction.id").value(TX_ID.toString()))
                .andExpect(jsonPath("$.transaction.source").value("sms"))
                .andExpect(jsonPath("$.transaction.amount").value("851.00"));
        mvc.perform(post("/api/v1/sms/pending/" + PENDING_ID + "/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content(request))
                .andExpect(status().isOk());
    }

    @Test
    void confirmChecksTheFormatOfWhatTheUserChanged() throws Exception {
        loggedIn();
        mvc.perform(post("/api/v1/sms/pending/" + PENDING_ID + "/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"type\":\"TRANSFER\",\"amount\":\"-5\",\"time\":\"25:00\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.fieldErrors.length()").value(3));
        mvc.perform(post("/api/v1/sms/pending/not-a-uuid/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isBadRequest());
        mvc.perform(post("/api/v1/sms/pending/" + PENDING_ID + "/confirm").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("MALFORMED_REQUEST"));
        verifyNoInteractions(pendingService);
    }

    @Test
    void ignoreAndItsConflict() throws Exception {
        loggedIn();
        when(pendingService.ignore(USER_ID, PENDING_ID)).thenReturn(pendingResponse("ignored", null))
                .thenThrow(new ApiException(ErrorCode.PENDING_TRANSACTION_RESOLVED));

        mvc.perform(post("/api/v1/sms/pending/" + PENDING_ID + "/ignore").header("Authorization", "Bearer good"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("ignored"));
        mvc.perform(post("/api/v1/sms/pending/" + PENDING_ID + "/ignore").header("Authorization", "Bearer good"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("PENDING_TRANSACTION_RESOLVED"));
    }

    @Test
    void everyEndpointRequiresAToken() throws Exception {
        mvc.perform(get("/api/v1/sms/pending")).andExpect(status().isUnauthorized());
        mvc.perform(get("/api/v1/sms/pending/" + PENDING_ID)).andExpect(status().isUnauthorized());
        mvc.perform(post("/api/v1/sms/pending/" + PENDING_ID + "/confirm")
                .contentType(MediaType.APPLICATION_JSON).content("{}")).andExpect(status().isUnauthorized());
        mvc.perform(post("/api/v1/sms/pending/" + PENDING_ID + "/ignore")).andExpect(status().isUnauthorized());
        verifyNoInteractions(pendingService);
    }

    @Test
    void requiresAToken() throws Exception {
        mvc.perform(post("/api/v1/sms/parse").contentType(MediaType.APPLICATION_JSON).content(body(SMS)))
                .andExpect(status().isUnauthorized());
        verifyNoInteractions(smsService);
    }

    @Test
    void emptyOrTooLongSmsIsA400() throws Exception {
        loggedIn();
        for (String sms : new String[] {null, "", "   ", "x".repeat(2001)}) {
            mvc.perform(post("/api/v1/sms/parse").header("Authorization", "Bearer good")
                            .contentType(MediaType.APPLICATION_JSON).content(body(sms)))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                    .andExpect(jsonPath("$.fieldErrors[0].field").value("body"));
        }
        verifyNoInteractions(smsService);
    }

    @Test
    void modelDownIsA503() throws Exception {
        loggedIn();
        when(smsService.parse(eq(USER_ID), any())).thenThrow(new ApiException(ErrorCode.SMS_MODEL_UNAVAILABLE));

        mvc.perform(post("/api/v1/sms/parse").header("Authorization", "Bearer good")
                        .contentType(MediaType.APPLICATION_JSON).content(body(SMS)))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.code").value("SMS_MODEL_UNAVAILABLE"));
    }
}
