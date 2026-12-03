package com.example.sms;

import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

/**
 * SMS reader for the Android app.
 *
 * <pre>
 * POST /api/sms/parse        {"sms": "تم خصم 250.00 جنيه من حسابك ****4321 لدى CARREFOUR MAADI"}
 * POST /api/sms/parse/batch  {"messages": ["...", "..."]}           (up to 500 messages)
 * </pre>
 */
@RestController
@RequestMapping("/api/sms")
public class SmsController {
    static final int MAX_LENGTH = 5_000;
    static final int MAX_BATCH = 500;

    public record ParseRequest(String sms) {}
    public record BatchRequest(List<String> messages) {}

    private final SmsParser parser;

    public SmsController(SmsParser parser) {
        this.parser = parser;
    }

    @PostMapping("/parse")
    public SmsResult parse(@RequestBody ParseRequest req) {
        return parser.parse(check(req == null ? null : req.sms()));
    }

    @PostMapping("/parse/batch")
    public List<SmsResult> parseBatch(@RequestBody BatchRequest req) {
        if (req == null || req.messages() == null || req.messages().isEmpty())
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "\"messages\" must be a non-empty list");
        if (req.messages().size() > MAX_BATCH)
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "at most " + MAX_BATCH + " messages per request");
        return req.messages().stream().map(s -> parser.parse(check(s))).toList();
    }

    private static String check(String sms) {
        if (sms == null || sms.isBlank())
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "\"sms\" must be a non-empty string");
        if (sms.length() > MAX_LENGTH)
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "SMS longer than " + MAX_LENGTH + " characters");
        return sms;
    }
}
