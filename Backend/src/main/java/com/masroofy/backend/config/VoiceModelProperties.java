package com.masroofy.backend.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Where the voice model service (Agents/voice-model) runs (app.voice-model.*). The backend sends it text only
 * (POST /v1/expenses/parse-text), which takes milliseconds, so the timeouts are as short as the SMS model's.
 *
 * @param baseUrl        e.g. http://voice-model:8000 inside docker-compose
 * @param connectTimeout how long to wait for a connection
 * @param readTimeout    how long to wait for the model's answer
 */
@ConfigurationProperties(prefix = "app.voice-model")
public record VoiceModelProperties(
        @DefaultValue("http://localhost:8002") String baseUrl,
        @DefaultValue("2s") Duration connectTimeout,
        @DefaultValue("10s") Duration readTimeout) {
}
