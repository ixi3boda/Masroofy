package com.masroofy.backend.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.masroofy.backend.dto.request.ConfirmVoiceExpenseRequest;
import com.masroofy.backend.dto.request.CreateTransactionRequest;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.model.Account;
import com.masroofy.backend.repository.AccountRepository;
import com.masroofy.backend.service.TransactionService.CreateResult;
import jakarta.validation.Validation;
import jakarta.validation.Validator;
import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

class VoiceExpenseServiceTest {

    private static final ObjectMapper JSON = new ObjectMapper();
    private static final UUID USER_ID = UUID.fromString("22222222-2222-2222-2222-222222222222");
    private static final UUID ACCOUNT_ID = UUID.fromString("33333333-3333-3333-3333-333333333333");
    private static final UUID REQUEST_ID = UUID.fromString("6f1c0b9e-3d1a-4a57-9d55-0d3c2c8f4a10");

    private final VoiceServiceClient voice = mock(VoiceServiceClient.class);
    private final TransactionService transactions = mock(TransactionService.class);
    private final AccountRepository accounts = mock(AccountRepository.class);
    private final Validator validator = Validation.buildDefaultValidatorFactory().getValidator();
    private VoiceExpenseService service;

    @BeforeEach
    void setUp() {
        service = new VoiceExpenseService(voice, transactions, accounts, validator);
        when(accounts.findOpen(USER_ID, ACCOUNT_ID)).thenReturn(Optional.of(new Account(ACCOUNT_ID, USER_ID,
                "Cash", "cash", "EGP", null, false, Instant.parse("2026-11-01T00:00:00Z"))));
    }

    private static JsonNode json(String s) throws Exception {
        return JSON.readTree(s);
    }

    private static ConfirmVoiceExpenseRequest request(String categoryKey) throws Exception {
        return new ConfirmVoiceExpenseRequest(REQUEST_ID, ACCOUNT_ID, json("{\"amount\": 150}"),
                json("{\"amount\": \"160\"}"), categoryKey);
    }

    @Test
    void aSpokenExpenseIsSavedAsAVoiceTransactionWithTheAppsCategoryKey() throws Exception {
        when(voice.confirm(any(), any())).thenReturn(json("""
                {"transaction_type": "expense", "amount": 160.00, "currency": "EGP", "merchant": "Uber",
                 "category": "transport", "date": "2026-11-19", "time": "9:05", "payment_method": "card",
                 "note": null, "timings_ms": {"asr": 812.4}}"""));
        when(transactions.create(eq(USER_ID), any(), any())).thenReturn(new CreateResult(null, true));

        service.confirm(USER_ID, request(null));

        ArgumentCaptor<CreateTransactionRequest> saved = ArgumentCaptor.forClass(CreateTransactionRequest.class);
        verify(transactions).create(eq(USER_ID), saved.capture(), eq("voice"));
        CreateTransactionRequest tx = saved.getValue();
        assertThat(tx.clientRequestId()).isEqualTo(REQUEST_ID);
        assertThat(tx.accountId()).isEqualTo(ACCOUNT_ID);
        assertThat(tx.type()).isEqualTo("EXPENSE");
        assertThat(tx.amount()).isEqualByComparingTo("160.00");
        assertThat(tx.title()).isEqualTo("Uber");
        assertThat(tx.categoryKey()).isEqualTo("transport");
        assertThat(tx.date()).isEqualTo(LocalDate.of(2026, 11, 19));
        assertThat(tx.time()).isEqualTo("09:05");
        assertThat(tx.note()).isNull();
    }

    @Test
    void aTypedSentenceIsSavedAsText() throws Exception {
        when(voice.confirm(any(), any())).thenReturn(json("""
                {"transaction_type": "expense", "amount": 85, "currency": "EGP", "merchant": null,
                 "category": "food_dining", "date": "2026-11-19", "note": "lunch", "timings_ms": {"asr": 0}}"""));

        service.confirm(USER_ID, request(null));

        ArgumentCaptor<CreateTransactionRequest> saved = ArgumentCaptor.forClass(CreateTransactionRequest.class);
        verify(transactions).create(eq(USER_ID), saved.capture(), eq("text"));
        assertThat(saved.getValue().title()).isEqualTo("lunch");
        assertThat(saved.getValue().categoryKey()).isEqualTo("dining");
    }

    @Test
    void textFromThePhonesSpeechRecognizerIsSavedAsVoice() throws Exception {
        when(voice.confirm(any(), any())).thenReturn(json("""
                {"transaction_type": "expense", "amount": 150, "currency": "EGP", "merchant": "Uber",
                 "category": "transport", "date": "2026-11-19", "input_source": "speech", "timings_ms": {"asr": 0}}"""));

        service.confirm(USER_ID, request(null));

        verify(transactions).create(eq(USER_ID), any(), eq("voice"));
    }

    @Test
    void theInputSourceDecidesTheSavedSource() throws Exception {
        assertThat(VoiceExpenseService.source(json("{\"input_source\": \"audio\"}"))).isEqualTo("voice");
        assertThat(VoiceExpenseService.source(json("{\"input_source\": \"speech\"}"))).isEqualTo("voice");
        assertThat(VoiceExpenseService.source(json(
                "{\"input_source\": \"typed\", \"timings_ms\": {\"asr\": 900}}"))).isEqualTo("text");
        assertThat(VoiceExpenseService.source(json("{\"timings_ms\": {\"asr\": 900}}"))).isEqualTo("voice");
        assertThat(VoiceExpenseService.source(json("{}"))).isEqualTo("text");
    }

    @Test
    void theUsersOwnCategoryChoiceWins() throws Exception {
        when(voice.confirm(any(), any())).thenReturn(json("""
                {"transaction_type": "expense", "amount": 85, "currency": "EGP", "category": "food_dining",
                 "date": "2026-11-19"}"""));

        service.confirm(USER_ID, request(" groceries "));

        ArgumentCaptor<CreateTransactionRequest> saved = ArgumentCaptor.forClass(CreateTransactionRequest.class);
        verify(transactions).create(eq(USER_ID), saved.capture(), any());
        assertThat(saved.getValue().categoryKey()).isEqualTo("groceries");
        assertThat(saved.getValue().title()).isEqualTo("Voice expense");
    }

    @Test
    void categoriesMapToTheAppsKeys() {
        assertThat(VoiceExpenseService.categoryKey("fuel", false)).isEqualTo("transport");
        assertThat(VoiceExpenseService.categoryKey("mobile_internet", false)).isEqualTo("bills");
        assertThat(VoiceExpenseService.categoryKey("housing", false)).isEqualTo("rent");
        assertThat(VoiceExpenseService.categoryKey("entertainment", false)).isEqualTo("other");
        assertThat(VoiceExpenseService.categoryKey(null, false)).isEqualTo("other");
        assertThat(VoiceExpenseService.categoryKey("income", true)).isEqualTo("otherIncome");
        assertThat(VoiceExpenseService.categoryKey("transport", true)).isEqualTo("otherIncome");
    }

    @Test
    void timesAreNormalisedOrDropped() {
        assertThat(VoiceExpenseService.time("9:05")).isEqualTo("09:05");
        assertThat(VoiceExpenseService.time("21:30:00")).isEqualTo("21:30");
        assertThat(VoiceExpenseService.time("25:00")).isNull();
        assertThat(VoiceExpenseService.time("noon")).isNull();
        assertThat(VoiceExpenseService.time(null)).isNull();
    }

    @Test
    void anIncomeIsSavedAsIncome() throws Exception {
        when(voice.confirm(any(), any())).thenReturn(json("""
                {"transaction_type": "income", "amount": 5000, "currency": "EGP", "category": "income",
                 "date": "2026-11-19"}"""));

        service.confirm(USER_ID, request(null));

        ArgumentCaptor<CreateTransactionRequest> saved = ArgumentCaptor.forClass(CreateTransactionRequest.class);
        verify(transactions).create(eq(USER_ID), saved.capture(), any());
        assertThat(saved.getValue().type()).isEqualTo("INCOME");
        assertThat(saved.getValue().categoryKey()).isEqualTo("otherIncome");
        assertThat(saved.getValue().title()).isEqualTo("Voice income");
    }

    @Test
    void anAmountInAnotherCurrencyThanTheAccountIsRefused() throws Exception {
        when(voice.confirm(any(), any())).thenReturn(json("""
                {"transaction_type": "expense", "amount": 20, "currency": "USD", "date": "2026-11-19"}"""));

        assertThatThrownBy(() -> service.confirm(USER_ID, request(null)))
                .isInstanceOfSatisfying(ApiException.class, e -> {
                    assertThat(e.getErrorCode()).isEqualTo(ErrorCode.VALIDATION_FAILED);
                    assertThat(e.getFieldErrors()).extracting("field").containsExactly("currency");
                });
        verifyNoInteractions(transactions);
    }

    @Test
    void aDraftWithoutAmountOrDateFailsTheUsualRules() throws Exception {
        when(voice.confirm(any(), any())).thenReturn(json("""
                {"transaction_type": "expense", "amount": null, "currency": "EGP", "date": null}"""));

        assertThatThrownBy(() -> service.confirm(USER_ID, request(null)))
                .isInstanceOfSatisfying(ApiException.class, e -> {
                    assertThat(e.getErrorCode()).isEqualTo(ErrorCode.VALIDATION_FAILED);
                    assertThat(e.getFieldErrors()).extracting("field").containsExactly("amount", "date");
                });
        verifyNoInteractions(transactions);
    }

    @Test
    void aLongMerchantIsCutToTheTitleLimit() throws Exception {
        String merchant = "x".repeat(300);
        when(voice.confirm(any(), any())).thenReturn(json("""
                {"transaction_type": "expense", "amount": "12.50", "currency": "EGP", "merchant": "%s",
                 "date": "2026-11-19"}""".formatted(merchant)));

        service.confirm(USER_ID, request(null));

        ArgumentCaptor<CreateTransactionRequest> saved = ArgumentCaptor.forClass(CreateTransactionRequest.class);
        verify(transactions).create(eq(USER_ID), saved.capture(), any());
        assertThat(saved.getValue().title()).hasSize(120);
        assertThat(saved.getValue().amount()).isEqualTo(new BigDecimal("12.50"));
    }
}
