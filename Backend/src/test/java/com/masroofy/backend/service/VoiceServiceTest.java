package com.masroofy.backend.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import com.masroofy.backend.dto.request.CreateTransactionRequest;
import com.masroofy.backend.dto.request.VoiceParseRequest;
import com.masroofy.backend.dto.response.TransactionResponse;
import com.masroofy.backend.dto.response.VoiceParseResponse;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.model.NewTransaction;
import com.masroofy.backend.model.User;
import com.masroofy.backend.repository.UserRepository;
import com.masroofy.backend.service.TransactionService.CreateResult;
import com.masroofy.backend.voicemodel.VoiceModelClient;
import com.masroofy.backend.voicemodel.VoicePrediction;
import com.masroofy.backend.voicemodel.VoiceText;
import java.math.BigDecimal;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

@ExtendWith(MockitoExtension.class)
class VoiceServiceTest {

    private static final UUID USER = UUID.randomUUID();
    /** 23:30 UTC on 5 Dec = 01:30 on 6 Dec in Cairo: the user's "today" is the 6th. */
    private static final Instant NOW = Instant.parse("2026-12-05T23:30:00Z");

    @Mock
    private VoiceModelClient model;
    @Mock
    private TransactionService transactionService;
    @Mock
    private UserRepository users;

    private VoiceService service;

    @BeforeEach
    void setUp() {
        service = new VoiceService(model, transactionService, users, Clock.fixed(NOW, ZoneOffset.UTC));
    }

    private void userInCairo() {
        when(users.findById(USER)).thenReturn(Optional.of(new User(USER, "uid", "m@example.com", null, "Mariam",
                "EGP", "en", "Africa/Cairo", null, NOW, NOW, NOW, NOW, 0)));
    }

    private static VoicePrediction prediction(String type, String amount, String category, String date,
                                              List<String> needsReview) {
        return new VoicePrediction(type, amount == null ? null : new BigDecimal(amount), "egp", "  Uber  ", category,
                date, "9:05", null, Map.of("amount", 0.95), needsReview, "دفعت 150 جنيه في اوبر امبارح", 1, List.of());
    }

    @Test
    void parseSendsTheTextWithNowInTheUsersTimeZoneAndCleansTheDraft() {
        userInCairo();
        when(model.parse(eq(VoiceText.typed("دفعت 150 جنيه في اوبر امبارح")), any()))
                .thenReturn(prediction("expense", "150", "transport", "2026-12-05", List.of("merchant", "payment_method")));

        VoiceParseResponse r = service.parse(USER, VoiceParseRequest.typed("  دفعت 150 جنيه في اوبر امبارح "));

        ArgumentCaptor<OffsetDateTime> ref = ArgumentCaptor.forClass(OffsetDateTime.class);
        verify(model).parse(eq(VoiceText.typed("دفعت 150 جنيه في اوبر امبارح")), ref.capture());
        assertThat(ref.getValue()).isEqualTo(OffsetDateTime.parse("2026-12-06T01:30:00+02:00"));

        assertThat(r.type()).isEqualTo("EXPENSE");
        assertThat(r.amount()).isEqualTo(new BigDecimal("150.00"));
        assertThat(r.currency()).isEqualTo("EGP");
        assertThat(r.merchant()).isEqualTo("Uber");
        assertThat(r.categoryKey()).isEqualTo("transport");
        assertThat(r.date()).isEqualTo(LocalDate.of(2026, 12, 5));
        assertThat(r.time()).isEqualTo("09:05");
        assertThat(r.needsReview()).containsExactly("merchant"); // payment_method is not a transaction field
        assertThat(r.confidence()).isEqualTo(0.95);
        assertThat(r.transcript()).isEqualTo("دفعت 150 جنيه في اوبر امبارح");
        assertThat(r.expenseCount()).isEqualTo(1);
        assertThat(r.items()).isNull();
        verifyNoInteractions(transactionService); // parse stores nothing
    }

    @Test
    void speechIsSentWithTheRecognizersGuessesAndConfidence() {
        userInCairo();
        when(model.parse(any(), any())).thenReturn(prediction("expense", "150", "transport", "2026-12-05",
                List.of("amount")));

        VoiceParseResponse r = service.parse(USER, new VoiceParseRequest(" دفعت ١٥٠ جنيه في اوبر ", "speech",
                List.of(" دفعت ١٥ جنيه في اوبر "), 0.3));

        verify(model).parse(eq(new VoiceText("دفعت ١٥٠ جنيه في اوبر", true, List.of("دفعت ١٥ جنيه في اوبر"), 0.3)),
                any());
        assertThat(r.needsReview()).containsExactly("amount");
    }

    @Test
    void speechWithoutGuessesIsStillSpeech() {
        userInCairo();
        when(model.parse(any(), any())).thenReturn(prediction("expense", "50", "other", "2026-12-05", List.of()));

        service.parse(USER, new VoiceParseRequest("paid 50", "speech", null, null));

        verify(model).parse(eq(new VoiceText("paid 50", true, List.of(), null)), any());
    }

    @Test
    void theRecognizersGuessesAndConfidenceAreRefusedForTypedText() {
        for (String source : new String[] {null, "typed"}) {
            assertThatThrownBy(() -> service.parse(USER, new VoiceParseRequest("paid 50", source, List.of("paid 15"),
                    0.4))).isInstanceOfSatisfying(ApiException.class, e -> {
                        assertThat(e.getErrorCode()).isEqualTo(ErrorCode.VALIDATION_FAILED);
                        assertThat(e.getFieldErrors()).extracting("field")
                                .containsExactly("alternatives", "speechConfidence");
                    });
        }
        // An empty list of guesses is the same as none.
        assertThat(VoiceService.input(new VoiceParseRequest("paid 50", "typed", List.of(), null)))
                .isEqualTo(VoiceText.typed("paid 50"));
        verifyNoInteractions(model, users);
    }

    @ParameterizedTest
    @CsvSource({
            "food_dining, dining", "groceries, groceries", "transport, transport", "fuel, transport",
            "travel, transport", "shopping, shopping", "electronics, shopping", "personal_care, shopping",
            "bills_utilities, bills", "mobile_internet, bills", "subscriptions, bills", "housing, rent",
            "health, health", "education, other", "entertainment, other", "gifts_donations, other",
            "other, other", "something_new, other"})
    void voiceCategoriesMapToTheAppsKeys(String voiceCategory, String appKey) {
        assertThat(VoiceService.categoryKey(voiceCategory, false)).isEqualTo(appKey);
    }

    @Test
    void anIncomeIsAnIncomeWithTheOtherIncomeKey() {
        userInCairo();
        when(model.parse(any(), any())).thenReturn(prediction("income", "5000", "income", "2026-12-06", List.of()));

        VoiceParseResponse r = service.parse(USER, VoiceParseRequest.typed("قبضت 5000 مرتب"));

        assertThat(r.type()).isEqualTo("INCOME");
        assertThat(r.categoryKey()).isEqualTo("otherIncome");
    }

    @Test
    void noAmountIsNotAnErrorButNeedsReview() {
        userInCairo();
        when(model.parse(any(), any())).thenReturn(prediction("expense", null, "fuel", "2026-12-06", List.of()));

        VoiceParseResponse r = service.parse(USER, VoiceParseRequest.typed("دفعت تمن البنزين"));

        assertThat(r.amount()).isNull();
        assertThat(r.needsReview()).containsExactly("amount");
    }

    @Test
    void aFutureDateIsDroppedAndFlagged() {
        userInCairo();
        when(model.parse(any(), any())).thenReturn(prediction("expense", "20", "other", "2026-12-07", List.of()));

        VoiceParseResponse r = service.parse(USER, VoiceParseRequest.typed("بكرة هدفع 20"));

        assertThat(r.date()).isNull();
        assertThat(r.needsReview()).containsExactly("date");
    }

    @Test
    void moneyIsTwoDecimalsAndBadAmountsAreDropped() {
        assertThat(VoiceService.money(new BigDecimal("38.325"))).isEqualTo(new BigDecimal("38.33"));
        assertThat(VoiceService.money(BigDecimal.ZERO)).isNull();
        assertThat(VoiceService.money(new BigDecimal("-5"))).isNull();
        assertThat(VoiceService.money(new BigDecimal("1000000000000"))).isNull();
        assertThat(VoiceService.money(null)).isNull();
    }

    @Test
    void timesAreNormalisedOrDropped() {
        assertThat(VoiceService.time("9:05")).isEqualTo("09:05");
        assertThat(VoiceService.time("21:30:00")).isEqualTo("21:30");
        assertThat(VoiceService.time("25:00")).isNull();
        assertThat(VoiceService.time("soon")).isNull();
        assertThat(VoiceService.time(null)).isNull();
    }

    @Test
    void severalExpensesAreEachCleaned() {
        userInCairo();
        VoicePrediction carrefour = new VoicePrediction("expense", new BigDecimal("200"), "EGP", "Carrefour",
                "groceries", "2026-12-05", null, null, null, null, null, null, null);
        VoicePrediction uber = new VoicePrediction("expense", new BigDecimal("50"), "EGP", "Uber", "transport",
                "2026-12-05", null, null, null, null, null, null, null);
        when(model.parse(any(), any())).thenReturn(new VoicePrediction("expense", new BigDecimal("200"), "EGP",
                "Carrefour", "groceries", "2026-12-05", null, null, null, List.of(), "…", 2, List.of(carrefour, uber)));

        VoiceParseResponse r = service.parse(USER, VoiceParseRequest.typed("دفعت 200 في كارفور و 50 في أوبر امبارح"));

        assertThat(r.expenseCount()).isEqualTo(2);
        assertThat(r.items()).extracting(VoiceParseResponse::merchant).containsExactly("Carrefour", "Uber");
        assertThat(r.items()).extracting(VoiceParseResponse::amount)
                .containsExactly(new BigDecimal("200.00"), new BigDecimal("50.00"));
        assertThat(r.items()).extracting(VoiceParseResponse::categoryKey).containsExactly("groceries", "transport");
        assertThat(r.items().get(0).transcript()).isNull();
        assertThat(r.items().get(0).items()).isNull();
    }

    @Test
    void theModelBeingDownIsPassedOn() {
        userInCairo();
        when(model.parse(any(), any())).thenThrow(new ApiException(ErrorCode.VOICE_MODEL_UNAVAILABLE));

        assertThatThrownBy(() -> service.parse(USER, VoiceParseRequest.typed("x")))
                .isInstanceOfSatisfying(ApiException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.VOICE_MODEL_UNAVAILABLE));
    }

    @Test
    void confirmSavesWithSourceVoiceAndNeverCallsTheModel() {
        CreateTransactionRequest request = new CreateTransactionRequest(UUID.randomUUID(), "EXPENSE",
                new BigDecimal("150.00"), "Uber", "transport", null, LocalDate.of(2026, 12, 5), null,
                UUID.randomUUID(), null);
        TransactionResponse saved = new TransactionResponse(UUID.randomUUID(), "EXPENSE", "Uber", "Uber", null, null,
                null, new BigDecimal("150.00"), new BigDecimal("-150.00"), "EGP", new BigDecimal("150.00"),
                LocalDate.of(2026, 12, 5), null, NOW, "voice", "confirmed", NOW);
        when(transactionService.create(eq(USER), eq(request), eq(NewTransaction.SOURCE_VOICE), any()))
                .thenReturn(new CreateResult(saved, true));

        CreateResult result = service.confirm(USER, request);

        assertThat(result.created()).isTrue();
        assertThat(result.transaction().source()).isEqualTo("voice");
        verifyNoInteractions(model);
    }
}
