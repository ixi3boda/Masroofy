package com.masroofy.backend.market;

import com.google.firebase.FirebaseApp;
import com.google.firebase.auth.FirebaseAuth;
import com.masroofy.backend.firebase.FirebaseIdentityClient;
import com.masroofy.backend.service.EmailService;
import com.masroofy.backend.support.PostgresTestSupport;
import org.junit.jupiter.api.BeforeEach;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

/**
 * The whole backend on real PostgreSQL for the market-price tests (gold, silver, currencies, stocks).
 * Firebase and email are mocked, nothing is fetched from the internet, and the price tables are emptied
 * before each test. Same context setup as the other integration tests, so they share one Spring context
 * (and its database connections).
 */
@SpringBootTest
@AutoConfigureMockMvc
abstract class MarketTestSupport extends PostgresTestSupport {

    @MockitoBean
    FirebaseApp firebaseApp;
    @MockitoBean
    FirebaseAuth firebaseAuth;
    @MockitoBean
    FirebaseIdentityClient firebase;
    @MockitoBean
    EmailService emailService;

    @Autowired
    JdbcTemplate jdbc;
    @Autowired
    MockMvc mvc;

    @BeforeEach
    void emptyPriceTables() {
        jdbc.execute("TRUNCATE fx_rates, stock_prices, metal_prices, price_history RESTART IDENTITY");
    }
}
