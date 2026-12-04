package com.masroofy.backend.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * Where the SMS model service (Agents/sms) runs (app.sms-model.*).
 *
 * @param baseUrl        e.g. http://sms-model:8000 inside docker-compose
 * @param connectTimeout how long to wait for a connection
 * @param readTimeout    how long to wait for the model's answer
 */
@ConfigurationProperties(prefix = "app.sms-model")
public record SmsModelProperties(
        @DefaultValue("http://localhost:8001") String baseUrl,
        @DefaultValue("2s") Duration connectTimeout,
        @DefaultValue("10s") Duration readTimeout) {
}
