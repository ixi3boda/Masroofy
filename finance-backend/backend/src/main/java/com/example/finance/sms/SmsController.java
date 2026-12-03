package com.example.finance.sms;

import java.util.List;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestClientException;
import org.springframework.web.server.ResponseStatusException;

/** SMS parsing for the Android app, backed by the Python model service. */
@RestController
@RequestMapping("/api/sms")
public class SmsController {
    private final SmsClient sms;

    public SmsController(SmsClient sms) {
        this.sms = sms;
    }

    public record SmsRequest(String text) {}

    public record SmsBatchRequest(List<String> texts) {}

    /** POST /api/sms/parse  {"text": "..."} */
    @PostMapping("/parse")
    public Map<String, Object> parse(@RequestBody SmsRequest req) {
        if (req.text() == null || req.text().isBlank())
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "text is required");
        return sms.parse(req.text());
    }

    /** POST /api/sms/parse/batch  {"texts": ["...", "..."]} (max 100) */
    @PostMapping("/parse/batch")
    public List<Map<String, Object>> parseAll(@RequestBody SmsBatchRequest req) {
        if (req.texts() == null || req.texts().isEmpty() || req.texts().size() > 100)
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "texts must hold 1 to 100 SMS");
        return sms.parseAll(req.texts());
    }

    @ExceptionHandler(RestClientException.class)
    @ResponseStatus(HttpStatus.SERVICE_UNAVAILABLE)
    public Map<String, String> modelDown(RestClientException e) {
        return Map.of("error", "SMS model service unavailable: " + e.getMessage());
    }
}
