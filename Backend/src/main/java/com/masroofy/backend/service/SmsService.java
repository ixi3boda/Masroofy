package com.masroofy.backend.service;

import com.masroofy.backend.dto.request.SmsParseRequest;
import com.masroofy.backend.dto.response.SmsParseResponse;
import com.masroofy.backend.dto.response.SmsParseResponse.AccountRef;
import com.masroofy.backend.model.Account;
import com.masroofy.backend.model.PendingTransaction;
import com.masroofy.backend.repository.AccountRepository;
import com.masroofy.backend.repository.PendingTransactionRepository;
import com.masroofy.backend.smsmodel.SmsModelClient;
import com.masroofy.backend.smsmodel.SmsPrediction;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Clock;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.LocalTime;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.HexFormat;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Pattern;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.stereotype.Service;

/**
 * Sends an SMS to the SMS model. When the model reads a transaction, it is stored as a pending transaction for the
 * user to confirm or ignore ({@link PendingTransactionService}); anything else is returned and not stored.
 * The same SMS text sent again returns the row already stored, without asking the model again.
 */
@Service
public class SmsService {

    /** The pending transaction, and whether this request stored it (201) or it already existed / was not stored. */
    public record ParseResult(SmsParseResponse response, boolean created) {
    }

    private static final Logger log = LoggerFactory.getLogger(SmsService.class);
    static final Set<String> MODEL_TYPES = Set.of("debit", "credit", "transfer_out", "transfer_in", "atm_withdrawal",
            "bill_payment", "other");
    private static final Set<String> MONEY_OUT = Set.of("debit", "transfer_out", "atm_withdrawal", "bill_payment");
    private static final Set<String> MONEY_IN = Set.of("credit", "transfer_in");
    private static final Pattern CURRENCY = Pattern.compile("[A-Z]{3}");
    private static final DateTimeFormatter TIME = DateTimeFormatter.ofPattern("HH:mm");
    private static final BigDecimal MAX_MONEY = new BigDecimal("999999999999.99"); // NUMERIC(14, 2)

    private final SmsModelClient smsModel;
    private final AccountRepository accountRepository;
    private final PendingTransactionRepository pendingRepository;
    private final Clock clock;

    public SmsService(SmsModelClient smsModel, AccountRepository accountRepository,
                      PendingTransactionRepository pendingRepository, Clock clock) {
        this.smsModel = smsModel;
        this.accountRepository = accountRepository;
        this.pendingRepository = pendingRepository;
        this.clock = clock;
    }

    public ParseResult parse(UUID userId, SmsParseRequest request) {
        String hash = sha256(request.body().strip());
        var earlier = pendingRepository.findByBodyHash(userId, hash);
        if (earlier.isPresent()) {
            return new ParseResult(toParseResponse(earlier.get()), false);
        }

        SmsPrediction p = smsModel.parse(request.body());
        double confidence = p.confidence() == null ? 0.0 : Math.min(1.0, Math.max(0.0, p.confidence()));
        if (!Boolean.TRUE.equals(p.transaction())) {
            return new ParseResult(new SmsParseResponse(null, null, false, null, null, null, null, null, null, null,
                    null, null, null, null, null, confidence, p.reason()), false);
        }

        String type = p.type() != null && MODEL_TYPES.contains(p.type()) ? p.type() : "other";
        LocalDate date = null;
        LocalTime time = null;
        if (p.datetime() != null) {
            try {
                if (p.datetime().length() > 10) {
                    LocalDateTime at = LocalDateTime.parse(p.datetime());
                    date = at.toLocalDate();
                    time = at.toLocalTime().withSecond(0).withNano(0);
                } else {
                    date = LocalDate.parse(p.datetime());
                }
            } catch (DateTimeParseException e) {
                log.warn("SMS model returned an unreadable date: {}", p.datetime());
            }
        }
        BigDecimal amount = money(p.amount());
        BigDecimal fee = money(p.fee());
        String last4 = trimTo(p.accountLast4(), 16);
        Account account = matchAccount(userId, last4);

        PendingTransaction pending = new PendingTransaction(UUID.randomUUID(), userId, trimTo(request.sender(), 60),
                request.body(), hash, type, direction(type),
                amount != null && amount.signum() > 0 ? amount : null,
                p.currency() != null && CURRENCY.matcher(p.currency()).matches() ? p.currency() : null,
                fee != null && fee.signum() >= 0 ? fee : null,
                money(p.balanceAfter()), trimTo(p.merchant(), 120), trimTo(p.channel(), 16), date, time, last4,
                confidence, account == null ? null : account.id(), null, PendingTransaction.STATUS_PENDING, null,
                null, clock.instant());
        try {
            pendingRepository.insert(pending);
        } catch (DuplicateKeyException e) {
            // The same SMS sent twice at the same moment: the other request stored it first.
            return new ParseResult(toParseResponse(pendingRepository.findByBodyHash(userId, hash).orElseThrow(() -> e)),
                    false);
        }
        PendingTransaction saved = pendingRepository.find(userId, pending.id()).orElseThrow();
        return new ParseResult(toParseResponse(saved), true);
    }

    static String direction(String type) {
        if (type == null) {
            return null;
        }
        if (MONEY_OUT.contains(type)) {
            return PendingTransaction.DIRECTION_OUT;
        }
        return MONEY_IN.contains(type) ? PendingTransaction.DIRECTION_IN : null;
    }

    /**
     * The model's number as money: two decimals, from its shortest decimal form (no binary-float noise). A value that
     * does not fit NUMERIC(14, 2) (or is not a number) is dropped.
     */
    static BigDecimal money(Double value) {
        if (value == null || value.isNaN() || value.isInfinite()) {
            return null;
        }
        BigDecimal money = BigDecimal.valueOf(value).setScale(2, RoundingMode.HALF_UP);
        return money.abs().compareTo(MAX_MONEY) > 0 ? null : money;
    }

    /** SHA-256 (64 hex characters) of the SMS text, to recognise the same SMS sent again. */
    static String sha256(String text) {
        try {
            byte[] hash = MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(hash);
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 is not available", e);
        }
    }

    static SmsParseResponse toParseResponse(PendingTransaction p) {
        return new SmsParseResponse(p.id(), p.status(), true, p.modelType(), p.direction(), p.amount(), p.currency(),
                p.fee(), p.balanceAfter(), p.merchant(), p.channel(), p.smsDate(),
                p.smsTime() == null ? null : TIME.format(p.smsTime()), p.accountLast4(), accountRef(p), p.confidence(),
                null);
    }

    static AccountRef accountRef(PendingTransaction p) {
        return p.accountId() == null ? null : new AccountRef(p.accountId(), p.accountName());
    }

    /** The user's one open account whose card ends with these digits; none when zero or several match. */
    private Account matchAccount(UUID userId, String last4) {
        if (last4 == null) {
            return null;
        }
        List<Account> matches = accountRepository.findOpenByUser(userId).stream()
                .filter(a -> last4.equals(a.cardLast4()))
                .toList();
        return matches.size() == 1 ? matches.get(0) : null;
    }

    private static String trimTo(String value, int max) {
        if (value == null || value.isBlank()) {
            return null;
        }
        String trimmed = value.strip();
        if (trimmed.length() <= max) {
            return trimmed;
        }
        // Never cut an emoji (a surrogate pair) in half.
        int end = Character.isHighSurrogate(trimmed.charAt(max - 1)) ? max - 1 : max;
        return trimmed.substring(0, end).strip();
    }
}
