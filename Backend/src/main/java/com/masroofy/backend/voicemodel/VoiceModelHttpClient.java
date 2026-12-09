package com.masroofy.backend.voicemodel;

import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.exception.FieldErrorDetail;
import java.time.OffsetDateTime;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.MediaType;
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

    private final RestClient restClient;

    public VoiceModelHttpClient(@Qualifier("voiceModelRestClient") RestClient restClient) {
        this.restClient = restClient;
    }

    @Override
    public VoicePrediction parse(String text, OffsetDateTime referenceTime) {
        Map<String, String> body = Map.of("text", text, "reference_time", REFERENCE_TIME.format(referenceTime),
                "extractor", EXTRACTOR);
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

    private static boolean isTimeout(Throwable e) {
        for (Throwable t = e; t != null; t = t.getCause()) {
            if (t instanceof java.net.http.HttpTimeoutException || t instanceof java.net.SocketTimeoutException) {
                return true;
            }
        }
        return false;
    }

    /** One HTTP call. Connection problems surface as ResourceAccessException; everything else as ApiException. */
    private VoicePrediction call(Map<String, String> body) {
        try {
            return restClient.post()
                    .uri(PARSE_PATH)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(body)
                    .retrieve()
                    .onStatus(HttpStatusCode::is4xxClientError, (req, res) -> {
                        // The backend validates first, so this only happens if the two limits ever drift apart.
                        log.warn("Voice model rejected the text with HTTP {}", res.getStatusCode().value());
                        throw new ApiException(ErrorCode.VALIDATION_FAILED, ErrorCode.VALIDATION_FAILED.defaultMessage(),
                                Map.of(), List.of(new FieldErrorDetail("text", "Invalid",
                                        "The voice model could not accept this text")), null);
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
}
