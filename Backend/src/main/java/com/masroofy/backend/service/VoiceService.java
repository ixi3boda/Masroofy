package com.masroofy.backend.service;

import com.masroofy.backend.dto.request.CreateTransactionRequest;
import com.masroofy.backend.dto.request.VoiceParseRequest;
import com.masroofy.backend.dto.response.VoiceParseResponse;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.exception.FieldErrorDetail;
import com.masroofy.backend.model.NewTransaction;
import com.masroofy.backend.model.User;
import com.masroofy.backend.repository.UserRepository;
import com.masroofy.backend.service.TransactionService.CreateResult;
import com.masroofy.backend.voicemodel.VoiceModelClient;
import com.masroofy.backend.voicemodel.VoicePrediction;
import com.masroofy.backend.voicemodel.VoiceText;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Clock;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Pattern;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

/**
 * Voice entry, the SMS way but without a pending table: {@link #parse} asks the voice model to read a sentence and
 * returns a cleaned draft (nothing is stored); after the user reviews it, {@link #confirm} saves the transaction in
 * PostgreSQL with source {@code voice}, with the same rules as Add Expense / Add Income. The voice model is never
 * asked to save anything.
 */
@Service
public class VoiceService {

    private static final Logger log = LoggerFactory.getLogger(VoiceService.class);

    /** Voice model category → the app's expense category key (V4__create_core_ledger.sql). Anything else: other. */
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
    /** The model's field names in needs_review → this API's names. payment_method is not part of a transaction. */
    private static final Map<String, String> REVIEW_FIELDS = Map.of(
            "transaction_type", "type", "amount", "amount", "currency", "currency", "merchant", "merchant",
            "category", "categoryKey", "date", "date", "time", "time", "note", "note");
    private static final Pattern CURRENCY = Pattern.compile("[A-Z]{3}");
    private static final BigDecimal MAX_MONEY = new BigDecimal("999999999999.99"); // NUMERIC(14, 2)
    static final int MERCHANT_MAX = 120; // the transaction title limit
    static final int NOTE_MAX = 1000;
    static final String SPEECH_ONLY = "Only with source speech";

    private final VoiceModelClient voiceModel;
    private final TransactionService transactionService;
    private final UserRepository userRepository;
    private final Clock clock;

    public VoiceService(VoiceModelClient voiceModel, TransactionService transactionService,
                        UserRepository userRepository, Clock clock) {
        this.voiceModel = voiceModel;
        this.transactionService = transactionService;
        this.userRepository = userRepository;
        this.clock = clock;
    }

    /**
     * Reads the sentence with the voice model. Nothing is stored. For speech, the model reads the recognizer guess it
     * understands best ({@code transcript} is that guess) and flags the amount when the recognizer was unsure.
     */
    public VoiceParseResponse parse(UUID userId, VoiceParseRequest request) {
        VoiceText input = input(request);
        User user = userRepository.findById(userId).orElseThrow(() -> new ApiException(ErrorCode.USER_NOT_FOUND));
        ZoneId zone = DashboardService.zoneOf(user.timezone());
        // "Now" in the user's time zone, so "yesterday" is the user's yesterday.
        OffsetDateTime now = clock.instant().atZone(zone).toOffsetDateTime();
        VoicePrediction p = voiceModel.parse(input, now);

        LocalDate today = now.toLocalDate();
        int count = Math.max(1, p.expenseCount() == null ? 1 : p.expenseCount());
        List<VoiceParseResponse> items = null;
        if (count > 1 && p.items() != null && !p.items().isEmpty()) {
            items = p.items().stream().map(item -> draft(item, today, null, null, null)).toList();
        }
        return draft(p, today, trimTo(p.transcript(), 1000), count, items);
    }

    /**
     * The request as the voice model takes it. The recognizer's other guesses and confidence only make sense for
     * speech (the model refuses them for typed text), so they are refused here first, on their own field.
     */
    static VoiceText input(VoiceParseRequest request) {
        boolean speech = request.isSpeech();
        List<String> alternatives = request.alternatives() == null ? List.of() : request.alternatives();
        if (!speech) {
            List<FieldErrorDetail> errors = new ArrayList<>();
            if (!alternatives.isEmpty()) {
                errors.add(new FieldErrorDetail("alternatives", "SpeechOnly", SPEECH_ONLY));
            }
            if (request.speechConfidence() != null) {
                errors.add(new FieldErrorDetail("speechConfidence", "SpeechOnly", SPEECH_ONLY));
            }
            if (!errors.isEmpty()) {
                throw new ApiException(ErrorCode.VALIDATION_FAILED, ErrorCode.VALIDATION_FAILED.defaultMessage(),
                        Map.of(), errors, null);
            }
        }
        return new VoiceText(request.text().strip(), speech, alternatives.stream().map(String::strip).toList(),
                request.speechConfidence());
    }

    /** Saves the reviewed transaction with source voice. The same clientRequestId again returns the first one. */
    public CreateResult confirm(UUID userId, CreateTransactionRequest request) {
        return transactionService.create(userId, request, NewTransaction.SOURCE_VOICE, transactionId -> { });
    }

    private static VoiceParseResponse draft(VoicePrediction p, LocalDate today, String transcript, Integer count,
                                            List<VoiceParseResponse> items) {
        boolean income = "income".equalsIgnoreCase(p.transactionType()) || "income".equals(p.category());
        BigDecimal amount = money(p.amount());
        LocalDate date = date(p.date(), today);
        String currency = p.currency() == null ? null : p.currency().strip().toUpperCase(Locale.ROOT);
        return new VoiceParseResponse(
                income ? "INCOME" : "EXPENSE",
                amount,
                currency != null && CURRENCY.matcher(currency).matches() ? currency : null,
                trimTo(p.merchant(), MERCHANT_MAX),
                categoryKey(p.category(), income),
                date,
                time(p.time()),
                trimTo(p.note(), NOTE_MAX),
                transcript,
                needsReview(p.needsReview(), amount == null, date == null),
                amountConfidence(p.confidence()),
                count,
                items);
    }

    static String categoryKey(String voiceCategory, boolean income) {
        if (income) {
            return OTHER_INCOME;
        }
        return voiceCategory == null ? OTHER_EXPENSE : EXPENSE_CATEGORY_KEYS.getOrDefault(voiceCategory, OTHER_EXPENSE);
    }

    /** Two decimals, half-up. Dropped when not positive or too large for NUMERIC(14, 2). */
    static BigDecimal money(BigDecimal value) {
        if (value == null) {
            return null;
        }
        BigDecimal money = value.setScale(2, RoundingMode.HALF_UP);
        return money.signum() <= 0 || money.compareTo(MAX_MONEY) > 0 ? null : money;
    }

    /** The model's date; dropped when unreadable or in the future (a transaction cannot be in the future). */
    static LocalDate date(String value, LocalDate today) {
        if (value == null || value.isBlank()) {
            return null;
        }
        try {
            LocalDate date = LocalDate.parse(value.strip());
            return date.isAfter(today) ? null : date;
        } catch (DateTimeParseException e) {
            log.warn("Voice model returned an unreadable date: {}", value);
            return null;
        }
    }

    /** "9:05" or "09:05:00" → "09:05"; null when absent or not a time. */
    static String time(String value) {
        if (value == null) {
            return null;
        }
        String[] parts = value.strip().split(":");
        if (parts.length < 2) {
            return null;
        }
        try {
            int hour = Integer.parseInt(parts[0]);
            int minute = Integer.parseInt(parts[1]);
            if (hour < 0 || hour > 23 || minute < 0 || minute > 59) {
                return null;
            }
            return String.format(Locale.ROOT, "%02d:%02d", hour, minute);
        } catch (NumberFormatException e) {
            return null;
        }
    }

    /** The model's review list in this API's field names; amount and date are added when they were dropped. */
    static List<String> needsReview(List<String> modelFields, boolean noAmount, boolean noDate) {
        Set<String> fields = new LinkedHashSet<>();
        if (modelFields != null) {
            for (String field : modelFields) {
                String mapped = REVIEW_FIELDS.get(field);
                if (mapped != null) {
                    fields.add(mapped);
                }
            }
        }
        if (noAmount) {
            fields.add("amount");
        }
        if (noDate) {
            fields.add("date");
        }
        return new ArrayList<>(fields);
    }

    private static Double amountConfidence(Map<String, Double> confidence) {
        Double value = confidence == null ? null : confidence.get("amount");
        return value == null || value.isNaN() ? null : Math.min(1.0, Math.max(0.0, value));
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
