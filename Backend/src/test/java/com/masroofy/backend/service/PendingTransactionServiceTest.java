package com.masroofy.backend.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.lenient;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.masroofy.backend.dto.request.ConfirmPendingTransactionRequest;
import com.masroofy.backend.dto.request.CreateTransactionRequest;
import com.masroofy.backend.dto.response.PendingTransactionResponse;
import com.masroofy.backend.dto.response.TransactionResponse;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.exception.FieldErrorDetail;
import com.masroofy.backend.model.Account;
import com.masroofy.backend.model.PendingTransaction;
import com.masroofy.backend.model.User;
import com.masroofy.backend.repository.AccountRepository;
import com.masroofy.backend.repository.PendingTransactionRepository;
import com.masroofy.backend.repository.UserRepository;
import com.masroofy.backend.service.PendingTransactionService.ConfirmResult;
import com.masroofy.backend.service.TransactionService.CreateResult;
import java.math.BigDecimal;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.function.Consumer;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

@ExtendWith(MockitoExtension.class)
class PendingTransactionServiceTest {

    private static final UUID USER = UUID.randomUUID();
    private static final UUID CIB = UUID.randomUUID();
    private static final UUID TX = UUID.randomUUID();
    /** 2026-12-03 21:30 in Cairo (UTC+2). */
    private static final Instant NOW = Instant.parse("2026-12-03T19:30:00Z");

    @Mock
    private PendingTransactionRepository pending;
    @Mock
    private AccountRepository accounts;
    @Mock
    private UserRepository users;
    @Mock
    private TransactionService transactions;

    private PendingTransactionService service;

    @BeforeEach
    void setUp() {
        service = new PendingTransactionService(pending, accounts, users, transactions,
                Clock.fixed(NOW, ZoneOffset.UTC));
        lenient().when(users.findById(USER)).thenReturn(Optional.of(new User(USER, "uid", "m@example.com", null,
                "Mariam", "EGP", "en", "Africa/Cairo", null, NOW, NOW, NOW, NOW)));
        lenient().when(accounts.findOpen(USER, CIB)).thenReturn(Optional.of(
                new Account(CIB, USER, "CIB Account", "bank", "EGP", "4821", false, NOW)));
    }

    private static PendingTransaction row(String status, String type, String direction, String amount, String currency,
                                          String fee, String merchant, LocalDate date, LocalTime time, UUID account) {
        return new PendingTransaction(UUID.randomUUID(), USER, "CIB", "sms body", "h", type, direction,
                amount == null ? null : new BigDecimal(amount), currency, fee == null ? null : new BigDecimal(fee),
                null, merchant, "card", date, time, "4821", 0.98, account, account == null ? null : "CIB Account",
                status, "confirmed".equals(status) ? TX : null, "pending".equals(status) ? null : NOW, NOW);
    }

    private static PendingTransaction confirmedCopy(PendingTransaction p) {
        return new PendingTransaction(p.id(), p.userId(), p.sender(), p.body(), p.bodySha256(), p.modelType(),
                p.direction(), p.amount(), p.currency(), p.fee(), p.balanceAfter(), p.merchant(), p.channel(),
                p.smsDate(), p.smsTime(), p.accountLast4(), p.confidence(), p.accountId(), p.accountName(),
                "confirmed", TX, NOW, p.createdAt());
    }

    private static ConfirmPendingTransactionRequest category(String key) {
        return new ConfirmPendingTransactionRequest(key, null, null, null, null, null, null, null, null);
    }

    private static TransactionResponse txResponse() {
        return new TransactionResponse(TX, "EXPENSE", "CARREFOUR", "CARREFOUR", null, null, null,
                new BigDecimal("851.00"), new BigDecimal("-851.00"), "EGP", new BigDecimal("851.00"),
                LocalDate.of(2026, 10, 28), "14:32", NOW, "sms", "confirmed", NOW);
    }

    /** Makes TransactionService "save" the request: runs the callback like the real one does inside its DB tx. */
    @SuppressWarnings("unchecked")
    private ArgumentCaptor<CreateTransactionRequest> transactionServiceSaves(boolean markSucceeds, UUID pendingId) {
        ArgumentCaptor<CreateTransactionRequest> captor = ArgumentCaptor.forClass(CreateTransactionRequest.class);
        when(transactions.create(eq(USER), captor.capture(), eq("sms"), any())).thenAnswer(inv -> {
            ((Consumer<UUID>) inv.getArgument(3)).accept(TX);
            return new CreateResult(txResponse(), true);
        });
        when(pending.markConfirmed(USER, pendingId, TX, NOW)).thenReturn(markSucceeds);
        return captor;
    }

    private static List<String> fields(ApiException e) {
        return e.getFieldErrors().stream().map(FieldErrorDetail::field).toList();
    }

    // ---- Confirm ---------------------------------------------------------------------------------------------------

    @Test
    void confirmWithOnlyACategoryUsesWhatTheSmsSays() {
        PendingTransaction p = row("pending", "transfer_out", "OUT", "850.00", "EGP", "1.00", "CARREFOUR",
                LocalDate.of(2026, 10, 28), LocalTime.of(14, 32), CIB);
        when(pending.find(USER, p.id())).thenReturn(Optional.of(p), Optional.of(confirmedCopy(p)));
        ArgumentCaptor<CreateTransactionRequest> saved = transactionServiceSaves(true, p.id());

        ConfirmResult result = service.confirm(USER, p.id(), category("groceries"));

        CreateTransactionRequest r = saved.getValue();
        assertThat(r.clientRequestId()).isEqualTo(p.id()); // confirming twice never saves twice
        assertThat(r.type()).isEqualTo("EXPENSE");
        assertThat(r.amount()).isEqualByComparingTo("851.00"); // the fee left the account too
        assertThat(r.title()).isEqualTo("CARREFOUR");
        assertThat(r.categoryKey()).isEqualTo("groceries");
        assertThat(r.accountId()).isEqualTo(CIB);
        assertThat(r.date()).isEqualTo(LocalDate.of(2026, 10, 28));
        assertThat(r.time()).isEqualTo("14:32");
        assertThat(r.note()).isNull();
        verify(pending).markConfirmed(USER, p.id(), TX, NOW);
        assertThat(result.created()).isTrue();
        assertThat(result.response().pending().status()).isEqualTo("confirmed");
        assertThat(result.response().pending().transactionId()).isEqualTo(TX);
        assertThat(result.response().transaction().id()).isEqualTo(TX);
    }

    @Test
    void moneyInBecomesIncomeAndItsFeeIsNotAdded() {
        PendingTransaction p = row("pending", "credit", "IN", "25000.00", "EGP", "5.00", null,
                LocalDate.of(2026, 11, 1), null, CIB);
        when(pending.find(USER, p.id())).thenReturn(Optional.of(p), Optional.of(confirmedCopy(p)));
        ArgumentCaptor<CreateTransactionRequest> saved = transactionServiceSaves(true, p.id());

        service.confirm(USER, p.id(), category("salary"));

        assertThat(saved.getValue().type()).isEqualTo("INCOME");
        assertThat(saved.getValue().amount()).isEqualByComparingTo("25000.00");
        assertThat(saved.getValue().title()).isEqualTo("CIB"); // no merchant: the sender
        assertThat(saved.getValue().time()).isNull();
    }

    @Test
    void theUsersChangesWin() {
        UUID cash = UUID.randomUUID();
        PendingTransaction p = row("pending", "debit", "OUT", "850.00", "EGP", "1.00", "CARREFOUR",
                LocalDate.of(2026, 10, 28), LocalTime.of(14, 32), CIB);
        when(pending.find(USER, p.id())).thenReturn(Optional.of(p), Optional.of(confirmedCopy(p)));
        ArgumentCaptor<CreateTransactionRequest> saved = transactionServiceSaves(true, p.id());

        service.confirm(USER, p.id(), new ConfirmPendingTransactionRequest(null, UUID.randomUUID(), "INCOME",
                new BigDecimal("10.50"), " Refund ", cash, LocalDate.of(2026, 10, 29), null, "note"));

        CreateTransactionRequest r = saved.getValue();
        assertThat(r.type()).isEqualTo("INCOME");
        assertThat(r.amount()).isEqualByComparingTo("10.50");
        assertThat(r.title()).isEqualTo("Refund");
        assertThat(r.accountId()).isEqualTo(cash);
        assertThat(r.categoryId()).isNotNull();
        assertThat(r.date()).isEqualTo(LocalDate.of(2026, 10, 29));
        assertThat(r.time()).isNull(); // the SMS time belongs to the SMS date, not to the user's date
        assertThat(r.note()).isEqualTo("note");
    }

    @Test
    void anSmsWithoutADateIsDatedWhenItWasReceivedInTheUsersZone() {
        PendingTransaction p = row("pending", "debit", "OUT", "150.00", "EGP", null, null, null, null, CIB);
        when(pending.find(USER, p.id())).thenReturn(Optional.of(p), Optional.of(confirmedCopy(p)));
        ArgumentCaptor<CreateTransactionRequest> saved = transactionServiceSaves(true, p.id());

        service.confirm(USER, p.id(), category("other"));

        assertThat(saved.getValue().date()).isEqualTo(LocalDate.of(2026, 12, 3));
        assertThat(saved.getValue().time()).isEqualTo("21:30"); // 19:30 UTC in Cairo
        assertThat(saved.getValue().title()).isEqualTo("CIB");
    }

    @Test
    void whatTheSmsDoesNotSayMustBeSent() {
        PendingTransaction p = row("pending", "other", null, null, "EGP", null, null, null, null, null);
        when(pending.find(USER, p.id())).thenReturn(Optional.of(p));

        assertThatThrownBy(() -> service.confirm(USER, p.id(), category("other")))
                .isInstanceOfSatisfying(ApiException.class, e -> {
                    assertThat(e.getErrorCode()).isEqualTo(ErrorCode.VALIDATION_FAILED);
                    assertThat(fields(e)).containsExactly("type", "accountId", "amount");
                });
        // Without a category too: every missing choice in one answer.
        assertThatThrownBy(() -> service.confirm(USER, p.id(), category(null)))
                .isInstanceOfSatisfying(ApiException.class,
                        e -> assertThat(fields(e)).containsExactly("categoryKey", "type", "accountId", "amount"));
        assertThatThrownBy(() -> service.confirm(USER, p.id(), new ConfirmPendingTransactionRequest("other",
                UUID.randomUUID(), "EXPENSE", BigDecimal.TEN, null, CIB, null, null, null)))
                .isInstanceOfSatisfying(ApiException.class, e -> {
                    assertThat(fields(e)).containsExactly("categoryKey");
                    assertThat(e.getFieldErrors().get(0).code()).isEqualTo("Invalid");
                });
        verify(transactions, never()).create(any(), any(), any(), any());
    }

    @Test
    void aForeignCurrencyAmountNeedsTheAmountInTheAccountsCurrency() {
        PendingTransaction p = row("pending", "debit", "OUT", "49.99", "USD", null, "NETFLIX.COM",
                LocalDate.of(2026, 11, 16), null, CIB);
        when(pending.find(USER, p.id())).thenReturn(Optional.of(p), Optional.of(p), Optional.of(confirmedCopy(p)));

        assertThatThrownBy(() -> service.confirm(USER, p.id(), category("shopping")))
                .isInstanceOfSatisfying(ApiException.class, e -> {
                    assertThat(fields(e)).containsExactly("amount");
                    assertThat(e.getFieldErrors().get(0).code()).isEqualTo("CurrencyMismatch");
                    assertThat(e.getFieldErrors().get(0).message()).contains("USD", "EGP", "CIB Account");
                });

        ArgumentCaptor<CreateTransactionRequest> saved = transactionServiceSaves(true, p.id());
        service.confirm(USER, p.id(), new ConfirmPendingTransactionRequest("shopping", null, null,
                new BigDecimal("2475.00"), null, null, null, null, null));
        assertThat(saved.getValue().amount()).isEqualByComparingTo("2475.00");
    }

    @Test
    void confirmingAgainReturnsTheSameTransactionWithoutSaving() {
        PendingTransaction p = row("confirmed", "debit", "OUT", "850.00", "EGP", null, "CARREFOUR", null, null, CIB);
        when(pending.find(USER, p.id())).thenReturn(Optional.of(p));
        when(transactions.get(USER, TX)).thenReturn(txResponse());

        ConfirmResult result = service.confirm(USER, p.id(), category("groceries"));

        assertThat(result.created()).isFalse();
        assertThat(result.response().transaction().id()).isEqualTo(TX);
        verify(transactions, never()).create(any(), any(), any(), any());
    }

    @Test
    void anIgnoredSmsCannotBeConfirmed() {
        PendingTransaction p = row("ignored", "debit", "OUT", "850.00", "EGP", null, null, null, null, CIB);
        when(pending.find(USER, p.id())).thenReturn(Optional.of(p));

        assertThatThrownBy(() -> service.confirm(USER, p.id(), category("groceries")))
                .isInstanceOfSatisfying(ApiException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.PENDING_TRANSACTION_RESOLVED));
    }

    @Test
    void ignoredWhileConfirmingSavesNothingAndIsA409() {
        PendingTransaction p = row("pending", "debit", "OUT", "850.00", "EGP", null, null, null, null, CIB);
        PendingTransaction ignored = row("ignored", "debit", "OUT", "850.00", "EGP", null, null, null, null, CIB);
        when(pending.find(USER, p.id())).thenReturn(Optional.of(p), Optional.of(ignored));
        // The callback's ApiException is what makes the real TransactionService roll the insert back.
        transactionServiceSaves(false, p.id());

        assertThatThrownBy(() -> service.confirm(USER, p.id(), category("groceries")))
                .isInstanceOfSatisfying(ApiException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.PENDING_TRANSACTION_RESOLVED));
    }

    @Test
    void anotherUsersOrUnknownSmsIsNotFound() {
        UUID id = UUID.randomUUID();
        when(pending.find(USER, id)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.confirm(USER, id, category("groceries")))
                .isInstanceOfSatisfying(ApiException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.NOT_FOUND));
        assertThatThrownBy(() -> service.ignore(USER, id))
                .isInstanceOfSatisfying(ApiException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.NOT_FOUND));
        assertThatThrownBy(() -> service.get(USER, id))
                .isInstanceOfSatisfying(ApiException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.NOT_FOUND));
    }

    // ---- Ignore ----------------------------------------------------------------------------------------------------

    @Test
    void ignoreMarksItIgnoredAndIgnoringAgainIsFine() {
        PendingTransaction p = row("pending", "debit", "OUT", "850.00", "EGP", null, null, null, null, CIB);
        PendingTransaction ignored = row("ignored", "debit", "OUT", "850.00", "EGP", null, null, null, null, CIB);
        when(pending.find(USER, p.id())).thenReturn(Optional.of(p), Optional.of(ignored), Optional.of(ignored));
        when(pending.markIgnored(USER, p.id(), NOW)).thenReturn(true);

        assertThat(service.ignore(USER, p.id()).status()).isEqualTo("ignored");
        assertThat(service.ignore(USER, p.id()).status()).isEqualTo("ignored");
        verify(pending).markIgnored(USER, p.id(), NOW);
    }

    @Test
    void aConfirmedSmsCannotBeIgnored() {
        PendingTransaction p = row("confirmed", "debit", "OUT", "850.00", "EGP", null, null, null, null, CIB);
        when(pending.find(USER, p.id())).thenReturn(Optional.of(p));

        assertThatThrownBy(() -> service.ignore(USER, p.id()))
                .isInstanceOfSatisfying(ApiException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.PENDING_TRANSACTION_RESOLVED));
        verify(pending, never()).markIgnored(any(), any(), any());
    }

    // ---- List ------------------------------------------------------------------------------------------------------

    @Test
    void listDefaultsToPendingAndAllMeansEveryStatus() {
        PendingTransaction p = row("pending", "debit", "OUT", "850.00", "EGP", null, "CARREFOUR",
                LocalDate.of(2026, 10, 28), LocalTime.of(14, 32), CIB);
        when(pending.findByUser(USER, "pending", 50)).thenReturn(List.of(p));
        when(pending.findByUser(USER, null, 10)).thenReturn(List.of(p));

        List<PendingTransactionResponse> list = service.list(USER, null, null);
        assertThat(service.list(USER, " ALL ", 10)).hasSize(1);

        PendingTransactionResponse r = list.get(0);
        assertThat(r.id()).isEqualTo(p.id());
        assertThat(r.body()).isEqualTo("sms body");
        assertThat(r.amount()).hasToString("850.00");
        assertThat(r.time()).isEqualTo("14:32");
        assertThat(r.account().name()).isEqualTo("CIB Account");
        assertThat(r.receivedAt()).isEqualTo(NOW);
    }

    @Test
    void listRefusesAnUnknownStatusOrLimit() {
        assertThatThrownBy(() -> service.list(USER, "done", 0))
                .isInstanceOfSatisfying(ApiException.class,
                        e -> assertThat(fields(e)).containsExactly("status", "limit"));
        assertThatThrownBy(() -> service.list(USER, "pending", 201))
                .isInstanceOfSatisfying(ApiException.class, e -> assertThat(fields(e)).containsExactly("limit"));
    }
}
