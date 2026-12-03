package com.masroofy.backend.service;

import com.masroofy.backend.dto.request.ConfirmPendingTransactionRequest;
import com.masroofy.backend.dto.request.CreateTransactionRequest;
import com.masroofy.backend.dto.response.ConfirmPendingTransactionResponse;
import com.masroofy.backend.dto.response.PendingTransactionResponse;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.exception.FieldErrorDetail;
import com.masroofy.backend.model.Account;
import com.masroofy.backend.model.NewTransaction;
import com.masroofy.backend.model.PendingTransaction;
import com.masroofy.backend.model.User;
import com.masroofy.backend.repository.AccountRepository;
import com.masroofy.backend.repository.PendingTransactionRepository;
import com.masroofy.backend.repository.UserRepository;
import com.masroofy.backend.service.TransactionService.CreateResult;
import java.math.BigDecimal;
import java.time.Clock;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import org.springframework.stereotype.Service;

/**
 * Review of SMS transactions: list them, confirm one (it becomes a TRANSACTION with source {@code sms}) or ignore one.
 *
 * <p>Confirming goes through {@link TransactionService}'s rules (account and category of this user, category kind,
 * date not in the future, exchange rate, AUDIT_LOG) and marks the pending row confirmed in the same database
 * transaction. The pending row's id is the transaction's {@code clientRequestId}, so confirming twice never creates a
 * second transaction.
 */
@Service
public class PendingTransactionService {

    /** The confirmed SMS and its transaction, and whether this request created the transaction (201) or not (200). */
    public record ConfirmResult(ConfirmPendingTransactionResponse response, boolean created) {
    }

    public static final int DEFAULT_LIST_LIMIT = 50;
    public static final int MAX_LIST_LIMIT = 200;
    static final String STATUS_ALL = "all";
    static final String DEFAULT_TITLE = "Bank SMS";

    private static final Set<String> STATUSES = Set.of(PendingTransaction.STATUS_PENDING,
            PendingTransaction.STATUS_CONFIRMED, PendingTransaction.STATUS_IGNORED, STATUS_ALL);
    private static final DateTimeFormatter TIME = DateTimeFormatter.ofPattern("HH:mm");

    private final PendingTransactionRepository pendingRepository;
    private final AccountRepository accountRepository;
    private final UserRepository userRepository;
    private final TransactionService transactionService;
    private final Clock clock;

    public PendingTransactionService(PendingTransactionRepository pendingRepository,
                                     AccountRepository accountRepository, UserRepository userRepository,
                                     TransactionService transactionService, Clock clock) {
        this.pendingRepository = pendingRepository;
        this.accountRepository = accountRepository;
        this.userRepository = userRepository;
        this.transactionService = transactionService;
        this.clock = clock;
    }

    // ---- Read ------------------------------------------------------------------------------------------------------

    /** The user's SMS transactions with this status (default pending; {@code all} for every status), newest first. */
    public List<PendingTransactionResponse> list(UUID userId, String status, Integer limit) {
        String wanted = status == null || status.isBlank() ? PendingTransaction.STATUS_PENDING
                : status.trim().toLowerCase(Locale.ROOT);
        List<FieldErrorDetail> errors = new ArrayList<>();
        if (!STATUSES.contains(wanted)) {
            errors.add(new FieldErrorDetail("status", "Invalid", "Must be pending, confirmed, ignored or all"));
        }
        int max = limit == null ? DEFAULT_LIST_LIMIT : limit;
        if (max < 1 || max > MAX_LIST_LIMIT) {
            errors.add(new FieldErrorDetail("limit", "Invalid", "Must be between 1 and " + MAX_LIST_LIMIT));
        }
        if (!errors.isEmpty()) {
            throw validation(errors);
        }
        return pendingRepository.findByUser(userId, STATUS_ALL.equals(wanted) ? null : wanted, max).stream()
                .map(PendingTransactionService::toResponse)
                .toList();
    }

    public PendingTransactionResponse get(UUID userId, UUID id) {
        return toResponse(load(userId, id));
    }

    // ---- Ignore ----------------------------------------------------------------------------------------------------

    /** pending → ignored. Ignoring again is fine; ignoring a confirmed SMS is refused (409). */
    public PendingTransactionResponse ignore(UUID userId, UUID id) {
        PendingTransaction p = load(userId, id);
        if (PendingTransaction.STATUS_PENDING.equals(p.status())) {
            pendingRepository.markIgnored(userId, id, clock.instant());
            p = load(userId, id); // ignored now, or confirmed / ignored by another request meanwhile
        }
        if (PendingTransaction.STATUS_CONFIRMED.equals(p.status())) {
            throw new ApiException(ErrorCode.PENDING_TRANSACTION_RESOLVED);
        }
        return toResponse(p);
    }

    // ---- Confirm ---------------------------------------------------------------------------------------------------

    /**
     * pending → confirmed, creating the transaction. Confirming an already confirmed SMS returns its transaction
     * (200); confirming an ignored one is refused (409).
     */
    public ConfirmResult confirm(UUID userId, UUID id, ConfirmPendingTransactionRequest request) {
        PendingTransaction p = load(userId, id);
        if (!PendingTransaction.STATUS_PENDING.equals(p.status())) {
            return alreadyResolved(userId, p);
        }
        User user = userRepository.findById(userId).orElseThrow(() -> new ApiException(ErrorCode.USER_NOT_FOUND));
        ZoneId zone = DashboardService.zoneOf(user.timezone());
        CreateTransactionRequest create = toCreateRequest(userId, p, request, zone);

        CreateResult result;
        try {
            result = transactionService.create(userId, create, NewTransaction.SOURCE_SMS, transactionId -> {
                if (!pendingRepository.markConfirmed(userId, id, transactionId, clock.instant())) {
                    // Ignored (or confirmed) by another request since it was read: save nothing.
                    throw new ApiException(ErrorCode.PENDING_TRANSACTION_RESOLVED);
                }
            });
        } catch (ApiException e) {
            if (e.getErrorCode() != ErrorCode.PENDING_TRANSACTION_RESOLVED
                    && e.getErrorCode() != ErrorCode.IDEMPOTENCY_KEY_REUSED) {
                throw e;
            }
            // Another request confirmed or ignored it at the same time.
            return alreadyResolved(userId, load(userId, id));
        }
        if (!result.created()) {
            // Another request with the same content confirmed it first.
            return alreadyResolved(userId, load(userId, id));
        }
        return new ConfirmResult(new ConfirmPendingTransactionResponse(toResponse(load(userId, id)),
                result.transaction()), true);
    }

    private ConfirmResult alreadyResolved(UUID userId, PendingTransaction p) {
        if (!PendingTransaction.STATUS_CONFIRMED.equals(p.status()) || p.transactionId() == null) {
            throw new ApiException(ErrorCode.PENDING_TRANSACTION_RESOLVED);
        }
        return new ConfirmResult(new ConfirmPendingTransactionResponse(toResponse(p),
                transactionService.get(userId, p.transactionId())), false);
    }

    /** The user's choices, else what the SMS model read. */
    private CreateTransactionRequest toCreateRequest(UUID userId, PendingTransaction p,
                                                     ConfirmPendingTransactionRequest request, ZoneId zone) {
        List<FieldErrorDetail> errors = new ArrayList<>();

        // Checked here too (TransactionService checks it again, with whether it exists), so that one answer lists
        // everything the user must still choose.
        boolean byKey = request.categoryKey() != null && !request.categoryKey().isBlank();
        if (byKey == (request.categoryId() != null)) {
            errors.add(byKey
                    ? new FieldErrorDetail("categoryKey", "Invalid", "Send categoryKey or categoryId, not both")
                    : new FieldErrorDetail("categoryKey", "NotNull", "Choose a category"));
        }

        String type = request.type();
        if (type == null) {
            if (PendingTransaction.DIRECTION_OUT.equals(p.direction())) {
                type = "EXPENSE";
            } else if (PendingTransaction.DIRECTION_IN.equals(p.direction())) {
                type = "INCOME";
            } else {
                errors.add(new FieldErrorDetail("type", "NotNull",
                        "The SMS does not say whether money left or arrived; choose expense or income"));
            }
        }

        UUID accountId = request.accountId() != null ? request.accountId() : p.accountId();
        if (accountId == null) {
            errors.add(new FieldErrorDetail("accountId", "NotNull", "Choose an account"));
        }

        BigDecimal amount = request.amount();
        if (amount == null) {
            amount = defaultAmount(userId, p, type, accountId, errors);
        }

        String title = firstNonBlank(request.title(), p.merchant(), p.sender(), DEFAULT_TITLE);

        LocalDate date = request.date();
        String time = request.time();
        if (date == null) {
            if (p.smsDate() != null) {
                date = p.smsDate();
                if (time == null && p.smsTime() != null) {
                    time = TIME.format(p.smsTime());
                }
            } else {
                // The SMS has no date: it arrived when the app sent it.
                ZonedDateTime received = p.createdAt().atZone(zone);
                date = received.toLocalDate();
                if (time == null) {
                    time = TIME.format(received);
                }
            }
        }

        if (!errors.isEmpty()) {
            throw validation(errors);
        }
        return new CreateTransactionRequest(p.id(), type, amount, title, request.categoryKey(), request.categoryId(),
                date, time, accountId, request.note());
    }

    /**
     * The SMS amount (plus its fee for an expense: what left the account). It is in the SMS currency, so it is only
     * used when that is the account's currency; otherwise the user must type the amount the account was charged.
     */
    private BigDecimal defaultAmount(UUID userId, PendingTransaction p, String type, UUID accountId,
                                     List<FieldErrorDetail> errors) {
        if (p.amount() == null) {
            errors.add(new FieldErrorDetail("amount", "NotNull", "The SMS has no amount; enter it"));
            return null;
        }
        if (p.currency() != null && accountId != null) {
            Optional<Account> account = accountRepository.findOpen(userId, accountId);
            if (account.isPresent() && !account.get().currency().equals(p.currency())) {
                errors.add(new FieldErrorDetail("amount", "CurrencyMismatch",
                        "The SMS amount is in " + p.currency() + "; enter the amount in "
                                + account.get().currency() + " for " + account.get().name()));
                return null;
            }
        }
        boolean expense = "EXPENSE".equals(type);
        return expense && p.fee() != null ? p.amount().add(p.fee()) : p.amount();
    }

    // ---- Helpers ---------------------------------------------------------------------------------------------------

    private PendingTransaction load(UUID userId, UUID id) {
        return pendingRepository.find(userId, id).orElseThrow(() -> new ApiException(ErrorCode.NOT_FOUND));
    }

    static PendingTransactionResponse toResponse(PendingTransaction p) {
        return new PendingTransactionResponse(p.id(), p.status(), p.sender(), p.body(), p.createdAt(), p.modelType(),
                p.direction(), p.amount(), p.currency(), p.fee(), p.balanceAfter(), p.merchant(), p.channel(),
                p.smsDate(), p.smsTime() == null ? null : TIME.format(p.smsTime()), p.accountLast4(),
                SmsService.accountRef(p), p.confidence(), p.transactionId(), p.resolvedAt());
    }

    private static ApiException validation(List<FieldErrorDetail> errors) {
        return new ApiException(ErrorCode.VALIDATION_FAILED, ErrorCode.VALIDATION_FAILED.defaultMessage(), Map.of(),
                errors, null);
    }

    private static String firstNonBlank(String... values) {
        for (String value : values) {
            if (value != null && !value.isBlank()) {
                String trimmed = value.strip();
                return trimmed.length() <= 120 ? trimmed : trimmed.substring(0, 120).strip();
            }
        }
        return DEFAULT_TITLE;
    }
}
