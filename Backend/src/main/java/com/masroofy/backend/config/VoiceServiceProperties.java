package com.masroofy.backend.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Where the Python voice service (Agents/voice-model) runs. It turns speech or a typed sentence into a draft
 * transaction; the transaction itself is only saved here, in PostgreSQL.
 *
 * @param url            base URL, e.g. http://localhost:8000. A bare "host:port" (Render private services) also works.
 * @param connectTimeout how long to wait for a connection
 * @param readTimeout    how long to wait for an answer; speech-to-text on CPU can take several seconds
 */
@ConfigurationProperties(prefix = "app.voice")
public record VoiceServiceProperties(
        @DefaultValue("http://localhost:8000") String url,
        @DefaultValue("5s") Duration connectTimeout,
        @DefaultValue("120s") Duration readTimeout) {
}
