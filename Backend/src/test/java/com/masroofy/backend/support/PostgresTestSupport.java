package com.masroofy.backend.support;

import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.PostgreSQLContainer;

/**
 * Runs database tests against a real PostgreSQL (same major version as Database/Dockerfile) in Docker.
 * One container is shared by every test class in the run.
 */
public abstract class PostgresTestSupport {

    protected static final PostgreSQLContainer<?> POSTGRES =
            new PostgreSQLContainer<>("postgres:16-alpine")
                    .withDatabaseName("masroofy_test")
                    .withUsername("masroofy")
                    .withPassword("masroofy")
                    // Every cached Spring test context keeps its own pool of 10 connections open; the default limit
                    // of 100 runs out once there are a dozen of them ("FATAL: sorry, too many clients already").
                    .withCommand("postgres", "-c", "max_connections=300");

    static {
        POSTGRES.start();
    }

    @DynamicPropertySource
    static void postgresProperties(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
    }
}
