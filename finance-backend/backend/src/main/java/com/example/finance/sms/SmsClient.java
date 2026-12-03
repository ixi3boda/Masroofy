package com.example.finance.sms;

import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

/** Calls the Python SMS model service (sms_service/app.py) over HTTP. */
@Component
public class SmsClient {
    private static final ParameterizedTypeReference<Map<String, Object>> ONE = new ParameterizedTypeReference<>() {};
    private static final ParameterizedTypeReference<List<Map<String, Object>>> MANY = new ParameterizedTypeReference<>() {};

    private final RestClient http;

    public SmsClient(@Value("${app.sms.url}") String baseUrl,
                     @Value("${app.sms.timeout-seconds:30}") int timeoutSeconds) {
        var factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(Duration.ofSeconds(5));
        factory.setReadTimeout(Duration.ofSeconds(timeoutSeconds));
        this.http = RestClient.builder().baseUrl(baseUrl).requestFactory(factory).build();
    }

    /** One SMS -> {is_transaction, type, amount, currency, direction, merchant, class, ...}. */
    public Map<String, Object> parse(String text) {
        return http.post().uri("/predict").contentType(MediaType.APPLICATION_JSON)
                .body(Map.of("text", text)).retrieve().body(ONE);
    }

    /** Up to 100 SMS in one call. */
    public List<Map<String, Object>> parseAll(List<String> texts) {
        return http.post().uri("/predict/batch").contentType(MediaType.APPLICATION_JSON)
                .body(Map.of("texts", texts)).retrieve().body(MANY);
    }
}
