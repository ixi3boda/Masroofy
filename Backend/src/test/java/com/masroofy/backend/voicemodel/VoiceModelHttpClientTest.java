package com.masroofy.backend.voicemodel;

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
import java.math.BigDecimal;
import java.time.Duration;
import java.time.OffsetDateTime;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.ExpectedCount;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

class VoiceModelHttpClientTest {

    private static final String URL = "http://voice-model:8000/v1/expenses/parse-text";
    private static final OffsetDateTime REF = OffsetDateTime.parse("2026-12-06T14:00:00+02:00");
    private static final String DRAFT = """
            {"transaction_type": "expense", "amount": 150.0, "currency": "EGP", "merchant": "Uber",
             "category": "transport", "date": "2026-12-05", "time": null, "payment_method": "unknown", "note": null,
             "confidence": {"amount": 0.95, "merchant": 0.9}, "needs_review": [], "language": "mixed",
             "transcript": "دفعت 150 جنيه في اوبر امبارح", "expense_count": 1, "items": [], "something_new": 1}""";

    private MockRestServiceServer server;
    private VoiceModelHttpClient client;

    @BeforeEach
    void setUp() {
        RestClient.Builder builder = RestClient.builder().baseUrl("http://voice-model:8000");
        server = MockRestServiceServer.bindTo(builder).build();
        client = new VoiceModelHttpClient(builder.build());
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
    void postsTheTextWithTheReferenceTimeAndTheRulesExtractorAndReadsTheDraft() {
        server.expect(requestTo(URL))
                .andExpect(method(HttpMethod.POST))
                .andExpect(content().json("{\"text\":\"دفعت 150 جنيه في اوبر امبارح\","
                        + "\"reference_time\":\"2026-12-06T14:00:00+02:00\",\"extractor\":\"rules\"}", true))
                .andRespond(withSuccess(DRAFT, MediaType.APPLICATION_JSON));

        VoicePrediction p = client.parse("دفعت 150 جنيه في اوبر امبارح", REF);

        assertThat(p.transactionType()).isEqualTo("expense");
        assertThat(p.amount()).isEqualByComparingTo(new BigDecimal("150"));
        assertThat(p.currency()).isEqualTo("EGP");
        assertThat(p.merchant()).isEqualTo("Uber");
        assertThat(p.category()).isEqualTo("transport");
        assertThat(p.date()).isEqualTo("2026-12-05");
        assertThat(p.time()).isNull();
        assertThat(p.confidence()).containsEntry("amount", 0.95);
        assertThat(p.needsReview()).isEmpty();
        assertThat(p.transcript()).isEqualTo("دفعت 150 جنيه في اوبر امبارح");
        assertThat(p.expenseCount()).isEqualTo(1);
        server.verify();
    }

    @Test
    void severalExpensesComeBackAsItems() {
        server.expect(requestTo(URL)).andRespond(withSuccess("""
                {"transaction_type": "expense", "amount": 200.0, "category": "groceries", "date": "2026-12-05",
                 "expense_count": 2, "items": [
                   {"transaction_type": "expense", "amount": 200.0, "merchant": "Carrefour", "date": "2026-12-05"},
                   {"transaction_type": "expense", "amount": 50.0, "merchant": "Uber", "date": "2026-12-05"}]}""",
                MediaType.APPLICATION_JSON));

        VoicePrediction p = client.parse("x", REF);

        assertThat(p.expenseCount()).isEqualTo(2);
        assertThat(p.items()).extracting(VoicePrediction::merchant).containsExactly("Carrefour", "Uber");
    }

    @Test
    void modelServerErrorIsUnavailable() {
        server.expect(requestTo(URL)).andRespond(withServerError());

        assertThat(codeOf(() -> client.parse("x", REF))).isEqualTo(ErrorCode.VOICE_MODEL_UNAVAILABLE);
    }

    @Test
    void modelRejectingTheTextIsAValidationErrorOnText() {
        server.expect(requestTo(URL)).andRespond(withStatus(HttpStatus.UNPROCESSABLE_ENTITY)
                .body("{\"error_code\": \"validation_error\", \"message\": \"text: too long\"}")
                .contentType(MediaType.APPLICATION_JSON));

        assertThatThrownBy(() -> client.parse("x", REF)).isInstanceOfSatisfying(ApiException.class, e -> {
            assertThat(e.getErrorCode()).isEqualTo(ErrorCode.VALIDATION_FAILED);
            assertThat(e.getFieldErrors()).extracting("field").containsExactly("text");
        });
    }

    @Test
    void answerWithoutTransactionTypeOrNotJsonIsUnavailable() {
        server.expect(requestTo(URL)).andRespond(withSuccess("{\"amount\": 5}", MediaType.APPLICATION_JSON));
        assertThat(codeOf(() -> client.parse("x", REF))).isEqualTo(ErrorCode.VOICE_MODEL_UNAVAILABLE);

        server.reset();
        server.expect(requestTo(URL)).andRespond(withSuccess("<html>gateway</html>", MediaType.TEXT_HTML));
        assertThat(codeOf(() -> client.parse("x", REF))).isEqualTo(ErrorCode.VOICE_MODEL_UNAVAILABLE);
    }

    @Test
    void aBrokenKeptAliveConnectionIsRetriedOnceOnAFreshOne() {
        server.expect(requestTo(URL)).andRespond(request -> {
            throw new java.io.IOException("connection reset: model container restarted");
        });
        server.expect(requestTo(URL)).andRespond(withSuccess(DRAFT, MediaType.APPLICATION_JSON));

        assertThat(client.parse("x", REF).merchant()).isEqualTo("Uber");
        server.verify();
    }

    @Test
    void twoConnectionFailuresInARowAreUnavailable() {
        for (int i = 0; i < 2; i++) {
            server.expect(requestTo(URL)).andRespond(request -> {
                throw new java.io.IOException("connection refused");
            });
        }

        assertThat(codeOf(() -> client.parse("x", REF))).isEqualTo(ErrorCode.VOICE_MODEL_UNAVAILABLE);
        server.verify();
    }

    @Test
    void aTimeoutIsNotRetried() {
        server.expect(ExpectedCount.once(), requestTo(URL)).andRespond(request -> {
            throw new java.net.http.HttpTimeoutException("request timed out");
        });

        assertThat(codeOf(() -> client.parse("x", REF))).isEqualTo(ErrorCode.VOICE_MODEL_UNAVAILABLE);
        server.verify();
    }

    @Test
    void stoppedModelIsUnavailableNotA500() {
        // Nothing listens on port 1: the connection is refused at once.
        java.net.http.HttpClient http = java.net.http.HttpClient.newBuilder()
                .connectTimeout(Duration.ofSeconds(1)).build();
        RestClient real = RestClient.builder().baseUrl("http://127.0.0.1:1")
                .requestFactory(new org.springframework.http.client.JdkClientHttpRequestFactory(http)).build();

        assertThat(codeOf(() -> new VoiceModelHttpClient(real).parse("x", REF)))
                .isEqualTo(ErrorCode.VOICE_MODEL_UNAVAILABLE);
    }
}
