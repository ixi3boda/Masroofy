package com.masroofy.backend.voicemodel;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.exception.FieldErrorDetail;
import java.io.IOException;
import java.io.InputStream;
import java.time.OffsetDateTime;
import java.time.format.DateTimeFormatter;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
import org.springframework.http.client.ClientHttpResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

@Component
public class VoiceModelHttpClient implements VoiceModelClient {

    private static final Logger log = LoggerFactory.getLogger(VoiceModelHttpClient.class);
    static final String PARSE_PATH = "/v1/expenses/parse-text";
    /** The model's rule-based extractor: no LLM, no API key, the same answer every time. */
    static final String EXTRACTOR = "rules";
    private static final DateTimeFormatter REFERENCE_TIME = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ssXXX");
    /** Only to read the model's error body ({"error_code": "...", "message": "..."}). */
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final int MAX_ERROR_BODY = 4096;

    private final RestClient restClient;

    public VoiceModelHttpClient(@Qualifier("voiceModelRestClient") RestClient restClient) {
        this.restClient = restClient;
    }

    @Override
    public VoicePrediction parse(VoiceText input, OffsetDateTime referenceTime) {
        Map<String, Object> body = body(input, referenceTime);
        VoicePrediction prediction;
        try {
            prediction = call(body);
        } catch (ResourceAccessException e) {
            if (isTimeout(e)) {
                log.error("Voice model too slow: {}", e.getMessage());
                throw new ApiException(ErrorCode.VOICE_MODEL_UNAVAILABLE, e);
            }
            // Typically a kept-alive connection to a model container that has since restarted. parse-text stores
            // nothing, so one immediate retry on a fresh connection is safe.
            log.warn("Voice model connection failed ({}); retrying once", e.getMessage());
            try {
                prediction = call(body);
            } catch (ResourceAccessException retryFailed) {
                log.error("Voice model unreachable: {}", retryFailed.getMessage());
                throw new ApiException(ErrorCode.VOICE_MODEL_UNAVAILABLE, retryFailed);
            }
        }
        if (prediction == null || prediction.transactionType() == null) {
            log.error("Voice model answered without transaction_type");
            throw new ApiException(ErrorCode.VOICE_MODEL_UNAVAILABLE);
        }
        return prediction;
    }

    /**
     * The model's ParseTextRequest (snake_case). The speech fields are sent only for speech: the model answers 422
     * speech_fields_without_speech when typed text carries them.
     */
    static Map<String, Object> body(VoiceText input, OffsetDateTime referenceTime) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("text", input.text());
        body.put("reference_time", REFERENCE_TIME.format(referenceTime));
        body.put("extractor", EXTRACTOR);
        body.put("source", input.speech() ? "speech" : "typed");
        if (input.speech()) {
            if (!input.alternatives().isEmpty()) {
                body.put("alternatives", input.alternatives());
            }
            if (input.speechConfidence() != null) {
                body.put("speech_confidence", input.speechConfidence());
            }
        }
        return body;
    }

    private static boolean isTimeout(Throwable e) {
        for (Throwable t = e; t != null; t = t.getCause()) {
            if (t instanceof java.net.http.HttpTimeoutException || t instanceof java.net.SocketTimeoutException) {
                return true;
            }
        }
        return false;
    }

    /** One HTTP call. Connection problems surface as ResourceAccessException; everything else as ApiException. */
    private VoicePrediction call(Map<String, Object> body) {
        try {
            return restClient.post()
                    .uri(PARSE_PATH)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(body)
                    .retrieve()
                    .onStatus(HttpStatusCode::is4xxClientError, (req, res) -> {
                        // The backend validates first, so this only happens if the two sets of rules ever drift apart.
                        ModelError error = readError(res);
                        log.warn("Voice model rejected the input with HTTP {} ({})", res.getStatusCode().value(),
                                error.code());
                        throw new ApiException(ErrorCode.VALIDATION_FAILED, ErrorCode.VALIDATION_FAILED.defaultMessage(),
                                Map.of(), List.of(new FieldErrorDetail(error.field(), "Invalid",
                                        "The voice model could not accept this input")), null);
                    })
                    .onStatus(HttpStatusCode::is5xxServerError, (req, res) -> {
                        log.error("Voice model failed with HTTP {}", res.getStatusCode().value());
                        throw new ApiException(ErrorCode.VOICE_MODEL_UNAVAILABLE);
                    })
                    .body(VoicePrediction.class);
        } catch (ResourceAccessException | ApiException e) {
            throw e;
        } catch (RestClientException e) {
            log.error("Unreadable answer from the voice model: {}", e.getMessage());
            throw new ApiException(ErrorCode.VOICE_MODEL_UNAVAILABLE, e);
        }
    }

    /** The model's error code, and the request field (this API's name) it is about. */
    record ModelError(String code, String field) {
    }

    static ModelError readError(ClientHttpResponse res) {
        String code = "unknown";
        String message = "";
        try (InputStream in = res.getBody()) {
            JsonNode node = JSON.readTree(in.readNBytes(MAX_ERROR_BODY));
            if (node != null) {
                code = node.path("error_code").asText(code);
                message = node.path("message").asText("");
            }
        } catch (IOException | RuntimeException e) {
            // Not the model's error JSON: keep the defaults.
        }
        return new ModelError(code, fieldOf(code, message));
    }

    /**
     * The model's validation message starts with its field name ("alternatives.0: ...", "speech_confidence: ...");
     * speech_fields_without_speech is about the source. Anything else is reported on the text.
     */
    static String fieldOf(String code, String message) {
        if ("speech_fields_without_speech".equals(code)) {
            return "source";
        }
        if (message.startsWith("alternatives")) {
            return "alternatives";
        }
        if (message.startsWith("speech_confidence")) {
            return "speechConfidence";
        }
        if (message.startsWith("source")) {
            return "source";
        }
        return "text";
    }
}
