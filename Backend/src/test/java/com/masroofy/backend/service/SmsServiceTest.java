package com.masroofy.backend.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.lenient;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import com.masroofy.backend.dto.request.SmsParseRequest;
import com.masroofy.backend.dto.response.SmsParseResponse;
import com.masroofy.backend.model.Account;
import com.masroofy.backend.model.PendingTransaction;
import com.masroofy.backend.repository.AccountRepository;
import com.masroofy.backend.repository.PendingTransactionRepository;
import com.masroofy.backend.service.SmsService.ParseResult;
import com.masroofy.backend.smsmodel.SmsModelClient;
import com.masroofy.backend.smsmodel.SmsPrediction;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.dao.DuplicateKeyException;

@ExtendWith(MockitoExtension.class)
class SmsServiceTest {

    private static final UUID USER = UUID.randomUUID();
    private static final Instant NOW = Instant.parse("2026-12-03T10:00:00Z");

    @Mock
    private SmsModelClient model;
    @Mock
    private AccountRepository accounts;
    @Mock
    private PendingTransactionRepository pending;

    /** What insert() stored, as the database would return it (with the account's name). */
    private final List<PendingTransaction> stored = new ArrayList<>();
    private final List<Account> userAccounts = new ArrayList<>();

    @BeforeEach
    void fakeDatabase() {
        lenient().when(accounts.findOpenByUser(USER)).thenReturn(userAccounts);
        lenient().doAnswer(inv -> {
            PendingTransaction p = inv.getArgument(0);
            String accountName = userAccounts.stream().filter(a -> a.id().equals(p.accountId()))
                    .map(Account::name).findFirst().orElse(null);
            stored.add(new PendingTransaction(p.id(), p.userId(), p.sender(), p.body(), p.bodySha256(), p.modelType(),
                    p.direction(), p.amount(), p.currency(), p.fee(), p.balanceAfter(), p.merchant(), p.channel(),
                    p.smsDate(), p.smsTime(), p.accountLast4(), p.confidence(), p.accountId(), accountName,
                    "pending", null, null, p.createdAt()));
            return null;
        }).when(pending).insert(any());
        lenient().when(pending.find(eq(USER), any())).thenAnswer(inv -> stored.stream()
                .filter(p -> p.id().equals(inv.getArgument(1))).findFirst());
    }

    private SmsService service() {
        return new SmsService(model, accounts, pending, Clock.fixed(NOW, ZoneOffset.UTC));
    }

    private static SmsPrediction tx(String type, Double amount, String datetime, String last4) {
        return new SmsPrediction(true, type, amount, "EGP", null, 21397.59, "رامي البدري", "instapay", datetime,
                last4, 0.987, null);
    }

    private Account account(String name, String last4) {
        Account a = new Account(UUID.randomUUID(), USER, name, "bank", "EGP", last4, false, NOW);
        userAccounts.add(a);
        return a;
    }

    @Test
    void aTransactionIsStoredAsPendingAndReturnedWithItsId() {
        when(model.parse("sms text")).thenReturn(tx("transfer_out", 1028.31, "2026-08-10T15:49:00", "3682"));
        account("Cash", null);
        Account cib = account("CIB Account", "3682");

        ParseResult result = service().parse(USER, new SmsParseRequest(" NileBank ", "sms text"));
        SmsParseResponse r = result.response();

        assertThat(result.created()).isTrue();
        assertThat(stored).hasSize(1);
        PendingTransaction row = stored.get(0);
        assertThat(r.id()).isEqualTo(row.id());
        assertThat(r.status()).isEqualTo("pending");
        assertThat(r.transaction()).isTrue();
        assertThat(r.type()).isEqualTo("transfer_out");
        assertThat(r.direction()).isEqualTo("OUT");
        assertThat(r.amount()).hasToString("1028.31");
        assertThat(r.balanceAfter()).hasToString("21397.59");
        assertThat(r.fee()).isNull();
        assertThat(r.currency()).isEqualTo("EGP");
        assertThat(r.merchant()).isEqualTo("رامي البدري");
        assertThat(r.channel()).isEqualTo("instapay");
        assertThat(r.date()).isEqualTo(LocalDate.of(2026, 8, 10));
        assertThat(r.time()).isEqualTo("15:49");
        assertThat(r.accountLast4()).isEqualTo("3682");
        assertThat(r.account().id()).isEqualTo(cib.id());
        assertThat(r.account().name()).isEqualTo("CIB Account");
        assertThat(r.confidence()).isEqualTo(0.987);

        // The row: the SMS as received, its hash, what the model read, the matched account.
        assertThat(row.userId()).isEqualTo(USER);
        assertThat(row.sender()).isEqualTo("NileBank");
        assertThat(row.body()).isEqualTo("sms text");
        assertThat(row.bodySha256()).isEqualTo(SmsService.sha256("sms text")).hasSize(64);
        assertThat(row.smsTime()).isEqualTo(LocalTime.of(15, 49));
        assertThat(row.accountId()).isEqualTo(cib.id());
        assertThat(row.createdAt()).isEqualTo(NOW);
    }

    @Test
    void theSameSmsAgainReturnsTheStoredRowWithoutAskingTheModel() {
        PendingTransaction earlier = new PendingTransaction(UUID.randomUUID(), USER, "CIB", "sms", "h", "debit",
                "OUT", new java.math.BigDecimal("50.00"), "EGP", null, null, "KFC", "card", null, null, null, 0.9,
                null, null, "confirmed", UUID.randomUUID(), NOW, NOW);
        // Surrounding spaces do not make it a different SMS.
        when(pending.findByBodyHash(USER, SmsService.sha256("sms"))).thenReturn(Optional.of(earlier));

        ParseResult result = service().parse(USER, new SmsParseRequest("CIB", "  sms \n"));

        assertThat(result.created()).isFalse();
        assertThat(result.response().id()).isEqualTo(earlier.id());
        assertThat(result.response().status()).isEqualTo("confirmed");
        assertThat(result.response().amount()).hasToString("50.00");
        verifyNoInteractions(model);
        verify(pending, never()).insert(any());
    }

    @Test
    void twoRequestsWithTheSameSmsAtOnceStoreItOnce() {
        when(model.parse("sms")).thenReturn(tx("debit", 50.0, null, null));
        PendingTransaction winner = new PendingTransaction(UUID.randomUUID(), USER, null, "sms", "h", "debit", "OUT",
                new java.math.BigDecimal("50.00"), "EGP", null, null, null, null, null, null, null, 0.9, null, null,
                "pending", null, null, NOW);
        when(pending.findByBodyHash(eq(USER), anyString())).thenReturn(Optional.empty(), Optional.of(winner));
        doThrow(new DuplicateKeyException("uk_pending_transactions_user_body")).when(pending).insert(any());

        ParseResult result = service().parse(USER, new SmsParseRequest(null, "sms"));

        assertThat(result.created()).isFalse();
        assertThat(result.response().id()).isEqualTo(winner.id());
    }

    @Test
    void notATransactionIsNotStoredAndCarriesOnlyConfidenceAndReason() {
        when(model.parse("otp")).thenReturn(new SmsPrediction(false, null, null, null, null, null, null, null, null,
                null, 0.99, null));
        when(model.parse("no amount")).thenReturn(new SmsPrediction(false, null, null, null, null, null, null, null,
                null, null, 0.7, "no amount found"));

        ParseResult otp = service().parse(USER, new SmsParseRequest("CIB", "otp"));
        ParseResult noAmount = service().parse(USER, new SmsParseRequest("CIB", "no amount"));

        assertThat(otp.created()).isFalse();
        assertThat(otp.response().id()).isNull();
        assertThat(otp.response().status()).isNull();
        assertThat(otp.response().transaction()).isFalse();
        assertThat(otp.response().amount()).isNull();
        assertThat(otp.response().type()).isNull();
        assertThat(otp.response().account()).isNull();
        assertThat(otp.response().confidence()).isEqualTo(0.99);
        assertThat(noAmount.response().reason()).isEqualTo("no amount found");
        verify(pending, never()).insert(any());
        verifyNoInteractions(accounts);
    }

    @Test
    void wholeAmountsAndFloatNoiseBecomeExactCents() {
        assertThat(SmsService.money(100.0)).hasToString("100.00");
        assertThat(SmsService.money(0.1 + 0.2)).hasToString("0.30");
        assertThat(SmsService.money(12450.5)).hasToString("12450.50");
        assertThat(SmsService.money(null)).isNull();
        assertThat(SmsService.money(Double.NaN)).isNull();
        assertThat(SmsService.money(1e15)).isNull(); // does not fit NUMERIC(14, 2)
    }

    @ParameterizedTest
    @CsvSource({"debit,OUT", "transfer_out,OUT", "atm_withdrawal,OUT", "bill_payment,OUT", "credit,IN",
            "transfer_in,IN", "other,", "weird,"})
    void directionFollowsTheType(String type, String direction) {
        assertThat(SmsService.direction(type)).isEqualTo(direction);
    }

    @Test
    void dateOnlyHasNoTimeAndAnUnreadableDateIsDropped() {
        when(model.parse("a")).thenReturn(tx("debit", 50.0, "2026-10-14", null));
        when(model.parse("b")).thenReturn(tx("debit", 50.0, "14/10/2026", null));

        SmsParseResponse dateOnly = service().parse(USER, new SmsParseRequest(null, "a")).response();
        SmsParseResponse unreadable = service().parse(USER, new SmsParseRequest(null, "b")).response();

        assertThat(dateOnly.date()).isEqualTo(LocalDate.of(2026, 10, 14));
        assertThat(dateOnly.time()).isNull();
        assertThat(unreadable.date()).isNull();
        assertThat(unreadable.amount()).hasToString("50.00");
    }

    @Test
    void noAccountWhenNoCardOrNoMatchOrSeveralMatch() {
        when(model.parse("none")).thenReturn(tx("debit", 1.0, null, null));
        when(model.parse("unknown")).thenReturn(tx("debit", 1.0, null, "1111"));
        when(model.parse("twice")).thenReturn(tx("debit", 1.0, null, "4821"));
        account("CIB", "4821");
        account("CIB 2", "4821");

        assertThat(service().parse(USER, new SmsParseRequest(null, "none")).response().account()).isNull();
        assertThat(service().parse(USER, new SmsParseRequest(null, "unknown")).response().account()).isNull();
        assertThat(service().parse(USER, new SmsParseRequest(null, "twice")).response().account()).isNull();
        assertThat(stored).extracting(PendingTransaction::accountId).containsOnlyNulls();
    }

    @Test
    void valuesTheDatabaseWouldRefuseAreDroppedNotStored() {
        // Zero amount, negative fee, odd currency, unknown type, over-long merchant: never fail the insert.
        when(model.parse("odd")).thenReturn(new SmsPrediction(true, "refund", 0.0, "egp", -1.0, null,
                "M".repeat(200), "card", null, null, 1.7, null));

        SmsParseResponse r = service().parse(USER, new SmsParseRequest(null, "odd")).response();

        assertThat(r.type()).isEqualTo("other");
        assertThat(r.direction()).isNull();
        assertThat(r.amount()).isNull();
        assertThat(r.fee()).isNull();
        assertThat(r.currency()).isNull();
        assertThat(r.merchant()).hasSize(120);
        assertThat(r.confidence()).isEqualTo(1.0);
    }
}
