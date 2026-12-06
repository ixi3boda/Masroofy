package com.masroofy.backend.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.masroofy.backend.dto.request.ConfirmVoiceExpenseRequest;
import com.masroofy.backend.dto.request.CreateTransactionRequest;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.exception.FieldErrorDetail;
import com.masroofy.backend.model.NewTransaction;
import com.masroofy.backend.repository.AccountRepository;
import com.masroofy.backend.service.TransactionService.CreateResult;
import jakarta.validation.ConstraintViolation;
import jakarta.validation.Validator;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;

/**
 * Saves a voice or typed-sentence draft after the user reviewed it.
 *
 * <p>The voice service applies the user's corrections and gives the final values; they are then saved through
 * {@link TransactionService}, with the same rules as Add Expense / Add Income (account, category kind, date not in
 * the future, clientRequestId). The voice service's categories are mapped to the app's category keys, and its
 * {@code payment_method} is not stored: here the account says how the user paid.
 */
@Service
public class VoiceExpenseService {

    /** Voice service category → the app's expense category key (V4__create_core_ledger.sql). */
    static final Map<String, String> EXPENSE_CATEGORY_KEYS = Map.ofEntries(
            Map.entry("food_dining", "dining"),
            Map.entry("groceries", "groceries"),
            Map.entry("transport", "transport"),
            Map.entry("fuel", "transport"),
            Map.entry("travel", "transport"),
            Map.entry("shopping", "shopping"),
            Map.entry("electronics", "shopping"),
            Map.entry("personal_care", "shopping"),
            Map.entry("bills_utilities", "bills"),
            Map.entry("mobile_internet", "bills"),
            Map.entry("subscriptions", "bills"),
            Map.entry("housing", "rent"),
            Map.entry("health", "health"));
    static final String OTHER_EXPENSE = "other";
    static final String OTHER_INCOME = "otherIncome";
    static final int TITLE_MAX = 120;
    static final int NOTE_MAX = 1000;

    private final VoiceServiceClient voice;
    private final TransactionService transactionService;
    private final AccountRepository accountRepository;
    private final Validator validator;

    public VoiceExpenseService(VoiceServiceClient voice, TransactionService transactionService,
                               AccountRepository accountRepository, Validator validator) {
        this.voice = voice;
        this.transactionService = transactionService;
        this.accountRepository = accountRepository;
        this.validator = validator;
    }

    public CreateResult confirm(UUID userId, ConfirmVoiceExpenseRequest request) {
        JsonNode confirmed = voice.confirm(request.draft(), request.corrections());
        checkCurrency(userId, request.accountId(), confirmed);
        CreateTransactionRequest create = toCreateRequest(request, confirmed);
        validate(create);
        return transactionService.create(userId, create, source(confirmed));
    }

    /** The final voice values as an Add Expense / Add Income request. */
    static CreateTransactionRequest toCreateRequest(ConfirmVoiceExpenseRequest request, JsonNode confirmed) {
        boolean income = "income".equals(text(confirmed, "transaction_type"));
        String merchant = text(confirmed, "merchant");
        String note = text(confirmed, "note");
        String title = merchant != null ? merchant : note != null ? note : income ? "Voice income" : "Voice expense";
        String categoryKey = request.categoryKey() != null && !request.categoryKey().isBlank()
                ? request.categoryKey().trim()
                : categoryKey(text(confirmed, "category"), income);
        return new CreateTransactionRequest(
                request.clientRequestId(),
                income ? "INCOME" : "EXPENSE",
                amount(confirmed),
                truncate(title, TITLE_MAX),
                categoryKey,
                null,
                date(confirmed),
                time(text(confirmed, "time")),
                request.accountId(),
                truncate(note, NOTE_MAX));
    }

    static String categoryKey(String voiceCategory, boolean income) {
        if (income) {
            return OTHER_INCOME;
        }
        return voiceCategory == null ? OTHER_EXPENSE : EXPENSE_CATEGORY_KEYS.getOrDefault(voiceCategory, OTHER_EXPENSE);
    }

    /**
     * "voice" when the words were spoken (the phone's recognizer or a server recording), "text" when typed.
     * Drafts made before {@code input_source} existed only show speech by the time spent transcribing.
     */
    static String source(JsonNode confirmed) {
        String input = confirmed.path("input_source").asText("");
        boolean spoken = "speech".equals(input) || "audio".equals(input)
                || (input.isEmpty() && confirmed.path("timings_ms").path("asr").asDouble(0) > 0);
        return spoken ? NewTransaction.SOURCE_VOICE : NewTransaction.SOURCE_TEXT;
    }

    /** "9:05" or "09:05:00" → "09:05"; null when absent or not a time. */
    static String time(String value) {
        if (value == null) {
            return null;
        }
        String[] parts = value.split(":");
        if (parts.length < 2) {
            return null;
        }
        try {
            int hour = Integer.parseInt(parts[0].trim());
            int minute = Integer.parseInt(parts[1].trim());
            if (hour < 0 || hour > 23 || minute < 0 || minute > 59) {
                return null;
            }
            return String.format(Locale.ROOT, "%02d:%02d", hour, minute);
        } catch (NumberFormatException e) {
            return null;
        }
    }

    private static BigDecimal amount(JsonNode confirmed) {
        JsonNode amount = confirmed.path("amount");
        if (amount.isNumber()) {
            return amount.decimalValue();
        }
        if (amount.isTextual()) {
            try {
                return new BigDecimal(amount.asText().trim());
            } catch (NumberFormatException e) {
                return null;
            }
        }
        return null;
    }

    private static LocalDate date(JsonNode confirmed) {
        String date = text(confirmed, "date");
        if (date == null) {
            return null;
        }
        try {
            return LocalDate.parse(date);
        } catch (DateTimeParseException e) {
            return null;
        }
    }

    /** The account keeps one currency; an amount said in another currency would be saved wrong. */
    private void checkCurrency(UUID userId, UUID accountId, JsonNode confirmed) {
        String spoken = text(confirmed, "currency");
        if (spoken == null) {
            return;
        }
        accountRepository.findOpen(userId, accountId).ifPresent(account -> {
            if (!account.currency().equalsIgnoreCase(spoken)) {
                throw new ApiException(ErrorCode.VALIDATION_FAILED, ErrorCode.VALIDATION_FAILED.defaultMessage(),
                        Map.of(), List.of(new FieldErrorDetail("currency", "Mismatch",
                                "The amount is in " + spoken.toUpperCase(Locale.ROOT) + " but this account is in "
                                        + account.currency() + ". Choose an account in "
                                        + spoken.toUpperCase(Locale.ROOT) + " or correct the currency")),
                        null);
            }
        });
    }

    /** The same format rules as POST /api/v1/transactions. */
    private void validate(CreateTransactionRequest create) {
        List<FieldErrorDetail> errors = new ArrayList<>();
        for (ConstraintViolation<CreateTransactionRequest> v : validator.validate(create)) {
            String code = v.getConstraintDescriptor().getAnnotation().annotationType().getSimpleName();
            errors.add(new FieldErrorDetail(v.getPropertyPath().toString(), code, v.getMessage()));
        }
        if (!errors.isEmpty()) {
            errors.sort(Comparator.comparing(FieldErrorDetail::field));
            throw new ApiException(ErrorCode.VALIDATION_FAILED, ErrorCode.VALIDATION_FAILED.defaultMessage(),
                    Map.of(), errors, null);
        }
    }

    private static String text(JsonNode node, String field) {
        JsonNode value = node.path(field);
        if (value.isMissingNode() || value.isNull()) {
            return null;
        }
        String s = value.asText().trim();
        return s.isEmpty() ? null : s;
    }

    private static String truncate(String s, int max) {
        return s == null || s.length() <= max ? s : s.substring(0, max);
    }
}
