package com.masroofy.backend.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.masroofy.backend.config.VoiceServiceProperties;
import com.masroofy.backend.dto.request.ParseVoiceTextRequest;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.function.Supplier;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.HttpStatusCodeException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.multipart.MultipartFile;

/**
 * Calls the Python voice service (Agents/voice-model/voice_expense/api.py). Its answers are passed through as JSON.
 *
 * <p>Errors: a 4xx from the voice service (unreadable audio, no amount, invalid correction...) becomes
 * VOICE_INPUT_REJECTED with the service's own message, and its {@code error_code} in {@code details.voiceErrorCode};
 * a 5xx, a timeout or "not running" becomes VOICE_SERVICE_UNAVAILABLE.
 */
@Component
public class VoiceServiceClient {

    private static final Logger log = LoggerFactory.getLogger(VoiceServiceClient.class);

    private final RestClient http;
    private final ObjectMapper objectMapper;

    public VoiceServiceClient(VoiceServiceProperties properties, RestClient.Builder builder, ObjectMapper objectMapper) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(properties.connectTimeout());
        factory.setReadTimeout(properties.readTimeout());
        this.http = builder.baseUrl(baseUrl(properties.url())).requestFactory(factory).build();
        this.objectMapper = objectMapper;
    }

    static String baseUrl(String configured) {
        String url = configured.trim();
        if (!url.contains("://")) {
            url = "http://" + url;
        }
        return url.endsWith("/") ? url.substring(0, url.length() - 1) : url;
    }

    /** GET /health: whether the service is up and which models it loaded. */
    public JsonNode health() {
        return call(() -> http.get().uri("/health").retrieve().body(JsonNode.class));
    }

    /** POST /v1/expenses/parse-text: a typed sentence, or the phone recognizer's text, to a draft. Nothing is saved. */
    public JsonNode parseText(ParseVoiceTextRequest request) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("text", request.text());
        putIfPresent(body, "reference_time", request.referenceTime());
        putIfPresent(body, "extractor", request.extractor());
        putIfPresent(body, "source", request.source());
        if (request.alternatives() != null && !request.alternatives().isEmpty()) {
            body.put("alternatives", request.alternatives());
        }
        if (request.speechConfidence() != null) {
            body.put("speech_confidence", request.speechConfidence());
        }
        return call(() -> http.post().uri("/v1/expenses/parse-text")
                .contentType(MediaType.APPLICATION_JSON)
                .body(body)
                .retrieve()
                .body(JsonNode.class));
    }

    /** POST /v1/expenses/parse-audio: a recording to a draft. Nothing is saved. */
    public JsonNode parseAudio(MultipartFile file, String referenceTime, String language, String extractor) {
        byte[] bytes;
        try {
            bytes = file.getBytes();
        } catch (IOException e) {
            throw new ApiException(ErrorCode.MALFORMED_REQUEST, "The recording could not be read.");
        }
        // Keep the file name: the voice service picks the audio format from its extension (.m4a, .wav...).
        String original = file.getOriginalFilename();
        String filename = original == null || original.isBlank() ? "recording.m4a" : original;
        ByteArrayResource audio = new ByteArrayResource(bytes) {
            @Override
            public String getFilename() {
                return filename;
            }
        };
        MultiValueMap<String, Object> parts = new LinkedMultiValueMap<>();
        parts.add("file", audio);
        if (hasText(referenceTime)) {
            parts.add("reference_time", referenceTime);
        }
        if (hasText(language)) {
            parts.add("language", language);
        }
        if (hasText(extractor)) {
            parts.add("extractor", extractor);
        }
        return call(() -> http.post().uri("/v1/expenses/parse-audio")
                .contentType(MediaType.MULTIPART_FORM_DATA)
                .body(parts)
                .retrieve()
                .body(JsonNode.class));
    }

    /**
     * POST /v1/expenses/confirm {draft, corrections}: the final values. The voice service validates the corrections
     * and logs which fields the user corrected, for its accuracy report.
     */
    public JsonNode confirm(JsonNode draft, JsonNode corrections) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("draft", draft);
        body.put("corrections", corrections == null || corrections.isNull() ? Map.of() : corrections);
        return call(() -> http.post().uri("/v1/expenses/confirm")
                .contentType(MediaType.APPLICATION_JSON)
                .body(body)
                .retrieve()
                .body(JsonNode.class));
    }

    private JsonNode call(Supplier<JsonNode> request) {
        try {
            JsonNode answer = request.get();
            if (answer == null) {
                throw new ApiException(ErrorCode.VOICE_SERVICE_UNAVAILABLE);
            }
            return answer;
        } catch (HttpStatusCodeException e) {
            if (e.getStatusCode().is4xxClientError()) {
                throw rejected(e);
            }
            log.warn("Voice service answered {}: {}", e.getStatusCode(), e.getResponseBodyAsString());
            throw new ApiException(ErrorCode.VOICE_SERVICE_UNAVAILABLE, e);
        } catch (RestClientException e) {
            log.warn("Voice service unreachable: {}", e.getMessage());
            throw new ApiException(ErrorCode.VOICE_SERVICE_UNAVAILABLE, e);
        }
    }

    /** The voice service's {"error_code", "message"} body, kept for the app. */
    private ApiException rejected(HttpStatusCodeException e) {
        String message = ErrorCode.VOICE_INPUT_REJECTED.defaultMessage();
        Map<String, Object> details = new LinkedHashMap<>();
        try {
            JsonNode body = objectMapper.readTree(e.getResponseBodyAsString());
            if (body != null && body.hasNonNull("message")) {
                message = body.get("message").asText();
            }
            if (body != null && body.hasNonNull("error_code")) {
                details.put("voiceErrorCode", body.get("error_code").asText());
            }
        } catch (IOException notJson) {
            // keep the default message
        }
        return new ApiException(ErrorCode.VOICE_INPUT_REJECTED, message, details, java.util.List.of(), e);
    }

    private static void putIfPresent(Map<String, Object> body, String key, String value) {
        if (hasText(value)) {
            body.put(key, value);
        }
    }

    private static boolean hasText(String s) {
        return s != null && !s.isBlank();
    }
}
