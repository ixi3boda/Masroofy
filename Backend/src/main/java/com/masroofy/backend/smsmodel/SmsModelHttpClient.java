package com.masroofy.backend.smsmodel;

import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.masroofy.backend.exception.FieldErrorDetail;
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
public class SmsModelHttpClient implements SmsModelClient {

    private static final Logger log = LoggerFactory.getLogger(SmsModelHttpClient.class);
    static final String PARSE_PATH = "/v1/sms/parse";

    private final RestClient restClient;

    public SmsModelHttpClient(@Qualifier("smsModelRestClient") RestClient restClient) {
        this.restClient = restClient;
    }

    @Override
    public SmsPrediction parse(String sms) {
        SmsPrediction prediction;
        try {
            prediction = call(sms);
        } catch (ResourceAccessException e) {
            if (isTimeout(e)) {
                log.error("SMS model too slow: {}", e.getMessage());
                throw new ApiException(ErrorCode.SMS_MODEL_UNAVAILABLE, e);
            }
            // Typically a kept-alive connection to a model container that has since restarted. Reading an SMS has
            // no side effects, so one immediate retry on a fresh connection is safe.
            log.warn("SMS model connection failed ({}); retrying once", e.getMessage());
            try {
                prediction = call(sms);
            } catch (ResourceAccessException retryFailed) {
                log.error("SMS model unreachable: {}", retryFailed.getMessage());
                throw new ApiException(ErrorCode.SMS_MODEL_UNAVAILABLE, retryFailed);
            }
        }
        if (prediction == null || prediction.transaction() == null) {
            log.error("SMS model answered without is_transaction");
            throw new ApiException(ErrorCode.SMS_MODEL_UNAVAILABLE);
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
    private SmsPrediction call(String sms) {
        try {
            return restClient.post()
                    .uri(PARSE_PATH)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(Map.of("sms", sms))
                    .retrieve()
                    .onStatus(HttpStatusCode::is4xxClientError, (req, res) -> {
                        // The backend validates first, so this only happens if the two limits ever drift apart.
                        log.warn("SMS model rejected the message with HTTP {}", res.getStatusCode().value());
                        throw new ApiException(ErrorCode.VALIDATION_FAILED, ErrorCode.VALIDATION_FAILED.defaultMessage(),
                                Map.of(), List.of(new FieldErrorDetail("body", "Invalid",
                                        "The SMS model could not accept this text")), null);
                    })
                    .onStatus(HttpStatusCode::is5xxServerError, (req, res) -> {
                        log.error("SMS model failed with HTTP {}", res.getStatusCode().value());
                        throw new ApiException(ErrorCode.SMS_MODEL_UNAVAILABLE);
                    })
                    .body(SmsPrediction.class);
        } catch (ResourceAccessException | ApiException e) {
            throw e;
        } catch (RestClientException e) {
            log.error("Unreadable answer from the SMS model: {}", e.getMessage());
            throw new ApiException(ErrorCode.SMS_MODEL_UNAVAILABLE, e);
        }
    }
}
