package com.masroofy.backend.smsmodel;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withServerError;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import java.time.Duration;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

class SmsModelHttpClientTest {

    private static final String URL = "http://sms-model:8000/v1/sms/parse";

    private MockRestServiceServer server;
    private SmsModelHttpClient client;

    @BeforeEach
    void setUp() {
        RestClient.Builder builder = RestClient.builder().baseUrl("http://sms-model:8000");
        server = MockRestServiceServer.bindTo(builder).build();
        client = new SmsModelHttpClient(builder.build());
    }

    private static ErrorCode codeOf(Runnable call) {
        try {
            call.run();
        } catch (ApiException e) {
            return e.getErrorCode();
        }
        throw new AssertionError("expected an ApiException");
    }

    @Test
    void postsTheSmsAndReadsEveryField() {
        server.expect(requestTo(URL))
                .andExpect(method(HttpMethod.POST))
                .andExpect(content().json("{\"sms\":\"Purchase of EGP 38.32\"}"))
                .andRespond(withSuccess("""
                        {"is_transaction": true, "type": "debit", "amount": 38.32, "currency": "EGP", "fee": null,
                         "balance_after": 9079.09, "merchant": "NADA JUICE BAR", "channel": "card",
                         "datetime": "2026-09-25T07:58:00", "account_last4": "9507", "confidence": 0.987,
                         "reason": null, "something_new": 1}""", MediaType.APPLICATION_JSON));

        SmsPrediction p = client.parse("Purchase of EGP 38.32");

        assertThat(p.transaction()).isTrue();
        assertThat(p.type()).isEqualTo("debit");
        assertThat(p.amount()).isEqualTo(38.32);
        assertThat(p.currency()).isEqualTo("EGP");
        assertThat(p.fee()).isNull();
        assertThat(p.balanceAfter()).isEqualTo(9079.09);
        assertThat(p.merchant()).isEqualTo("NADA JUICE BAR");
        assertThat(p.channel()).isEqualTo("card");
        assertThat(p.datetime()).isEqualTo("2026-09-25T07:58:00");
        assertThat(p.accountLast4()).isEqualTo("9507");
        assertThat(p.confidence()).isEqualTo(0.987);
        server.verify();
    }

    @Test
    void notATransactionKeepsTheReason() {
        server.expect(requestTo(URL)).andRespond(withSuccess(
                "{\"is_transaction\": false, \"confidence\": 0.61, \"reason\": \"no amount found\"}",
                MediaType.APPLICATION_JSON));

        SmsPrediction p = client.parse("hello");

        assertThat(p.transaction()).isFalse();
        assertThat(p.reason()).isEqualTo("no amount found");
    }

    @Test
    void modelServerErrorIsUnavailable() {
        server.expect(requestTo(URL)).andRespond(withServerError());

        assertThat(codeOf(() -> client.parse("x"))).isEqualTo(ErrorCode.SMS_MODEL_UNAVAILABLE);
    }

    @Test
    void modelRejectingTheTextIsAValidationError() {
        server.expect(requestTo(URL)).andRespond(withStatus(HttpStatus.UNPROCESSABLE_ENTITY));

        assertThatThrownBy(() -> client.parse("x")).isInstanceOfSatisfying(ApiException.class, e -> {
            assertThat(e.getErrorCode()).isEqualTo(ErrorCode.VALIDATION_FAILED);
            assertThat(e.getFieldErrors()).extracting("field").containsExactly("body");
        });
    }

    @Test
    void answerWithoutIsTransactionOrNotJsonIsUnavailable() {
        server.expect(requestTo(URL)).andRespond(withSuccess("{\"type\": \"debit\"}", MediaType.APPLICATION_JSON));
        assertThat(codeOf(() -> client.parse("x"))).isEqualTo(ErrorCode.SMS_MODEL_UNAVAILABLE);

        server.reset();
        server.expect(requestTo(URL)).andRespond(withSuccess("<html>gateway</html>", MediaType.TEXT_HTML));
        assertThat(codeOf(() -> client.parse("x"))).isEqualTo(ErrorCode.SMS_MODEL_UNAVAILABLE);
    }

    @Test
    void aBrokenKeptAliveConnectionIsRetriedOnceOnAFreshOne() {
        server.expect(requestTo(URL)).andRespond(request -> {
            throw new java.io.IOException("connection reset: model container restarted");
        });
        server.expect(requestTo(URL)).andRespond(withSuccess(
                "{\"is_transaction\": true, \"type\": \"debit\", \"amount\": 10.0, \"confidence\": 0.9}",
                MediaType.APPLICATION_JSON));

        assertThat(client.parse("x").amount()).isEqualTo(10.0);
        server.verify();
    }

    @Test
    void twoConnectionFailuresInARowAreUnavailable() {
        for (int i = 0; i < 2; i++) {
            server.expect(requestTo(URL)).andRespond(request -> {
                throw new java.io.IOException("connection refused");
            });
        }

        assertThat(codeOf(() -> client.parse("x"))).isEqualTo(ErrorCode.SMS_MODEL_UNAVAILABLE);
        server.verify();
    }

    @Test
    void aTimeoutIsNotRetried() {
        server.expect(org.springframework.test.web.client.ExpectedCount.once(), requestTo(URL))
                .andRespond(request -> {
                    throw new java.net.http.HttpTimeoutException("request timed out");
                });

        assertThat(codeOf(() -> client.parse("x"))).isEqualTo(ErrorCode.SMS_MODEL_UNAVAILABLE);
        server.verify();
    }

    @Test
    void stoppedModelIsUnavailableNotA500() {
        // Nothing listens on port 1: the connection is refused at once.
        java.net.http.HttpClient http = java.net.http.HttpClient.newBuilder()
                .connectTimeout(Duration.ofSeconds(1)).build();
        RestClient real = RestClient.builder().baseUrl("http://127.0.0.1:1")
                .requestFactory(new org.springframework.http.client.JdkClientHttpRequestFactory(http)).build();

        assertThat(codeOf(() -> new SmsModelHttpClient(real).parse("x"))).isEqualTo(ErrorCode.SMS_MODEL_UNAVAILABLE);
    }
}
