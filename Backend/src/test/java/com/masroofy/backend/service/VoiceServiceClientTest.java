package com.masroofy.backend.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.masroofy.backend.config.VoiceServiceProperties;
import com.masroofy.backend.dto.request.ParseVoiceTextRequest;
import com.masroofy.backend.exception.ApiException;
import com.masroofy.backend.exception.ErrorCode;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.web.client.RestClient;

/** Against a real local HTTP server standing in for the Python voice service. */
class VoiceServiceClientTest {

    private static final ObjectMapper JSON = new ObjectMapper();

    private HttpServer server;
    private final AtomicReference<String> lastBody = new AtomicReference<>();

    @AfterEach
    void stop() {
        if (server != null) {
            server.stop(0);
        }
    }

    private VoiceServiceClient answering(int status, String body) throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", exchange -> {
            lastBody.set(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.start();
        return client("127.0.0.1:" + server.getAddress().getPort());
    }

    private static VoiceServiceClient client(String url) {
        return new VoiceServiceClient(new VoiceServiceProperties(url, Duration.ofSeconds(2), Duration.ofSeconds(5)),
                RestClient.builder(), JSON);
    }

    @Test
    void parseTextSendsSnakeCaseAndReturnsTheDraft() throws Exception {
        VoiceServiceClient client = answering(200, "{\"amount\": 150.0, \"merchant\": \"Uber\"}");

        JsonNode draft = client.parseText(new ParseVoiceTextRequest(
                "دفعت 150 في Uber", "2026-11-20T14:00:00+02:00", null, null, null, null));

        assertThat(draft.get("merchant").asText()).isEqualTo("Uber");
        JsonNode sent = JSON.readTree(lastBody.get());
        assertThat(sent.get("text").asText()).isEqualTo("دفعت 150 في Uber");
        assertThat(sent.get("reference_time").asText()).isEqualTo("2026-11-20T14:00:00+02:00");
        assertThat(sent.has("extractor")).isFalse();
        assertThat(sent.has("source")).isFalse();
        assertThat(sent.has("alternatives")).isFalse();
        assertThat(sent.has("speech_confidence")).isFalse();
    }

    @Test
    void parseTextSendsTheSpeechRecognizerFields() throws Exception {
        VoiceServiceClient client = answering(200, "{\"amount\": 150.0, \"input_source\": \"speech\"}");

        client.parseText(new ParseVoiceTextRequest("دفعت ١٥٠ جنيه في اوبر", null, null, "speech",
                List.of("دفعت ١٥ جنيه في اوبر"), 0.87));

        JsonNode sent = JSON.readTree(lastBody.get());
        assertThat(sent.get("source").asText()).isEqualTo("speech");
        assertThat(sent.get("alternatives").get(0).asText()).isEqualTo("دفعت ١٥ جنيه في اوبر");
        assertThat(sent.get("speech_confidence").asDouble()).isEqualTo(0.87);
    }

    @Test
    void confirmSendsTheDraftAndEmptyCorrections() throws Exception {
        VoiceServiceClient client = answering(200, "{\"amount\": 150.0}");

        client.confirm(JSON.readTree("{\"amount\": 150}"), null);

        JsonNode sent = JSON.readTree(lastBody.get());
        assertThat(sent.get("draft").get("amount").asInt()).isEqualTo(150);
        assertThat(sent.get("corrections").isObject()).isTrue();
        assertThat(sent.get("corrections").isEmpty()).isTrue();
    }

    @Test
    void aRefusalKeepsTheVoiceServicesMessageAndCode() throws Exception {
        VoiceServiceClient client = answering(422,
                "{\"error_code\": \"amount_required\", \"message\": \"An amount is required before saving.\"}");

        assertThatThrownBy(() -> client.parseText(new ParseVoiceTextRequest("hello", null, null, null, null, null)))
                .isInstanceOfSatisfying(ApiException.class, e -> {
                    assertThat(e.getErrorCode()).isEqualTo(ErrorCode.VOICE_INPUT_REJECTED);
                    assertThat(e.getMessage()).isEqualTo("An amount is required before saving.");
                    assertThat(e.getDetails()).containsEntry("voiceErrorCode", "amount_required");
                });
    }

    @Test
    void aServerErrorIsUnavailable() throws Exception {
        VoiceServiceClient client = answering(500, "boom");

        assertThatThrownBy(client::health)
                .isInstanceOfSatisfying(ApiException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.VOICE_SERVICE_UNAVAILABLE));
    }

    @Test
    void aServiceThatIsNotRunningIsUnavailable() throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        int freePort = server.getAddress().getPort();
        server.stop(0);
        server = null;

        assertThatThrownBy(() -> client("http://127.0.0.1:" + freePort + "/").health())
                .isInstanceOfSatisfying(ApiException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.VOICE_SERVICE_UNAVAILABLE));
    }

    @Test
    void baseUrlAcceptsHostPortAndTrailingSlash() {
        assertThat(VoiceServiceClient.baseUrl(" voice:8000 ")).isEqualTo("http://voice:8000");
        assertThat(VoiceServiceClient.baseUrl("https://voice.example.com/")).isEqualTo("https://voice.example.com");
    }
}
