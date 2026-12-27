package com.masroofy.backend;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.google.firebase.FirebaseApp;
import com.google.firebase.auth.FirebaseAuth;
import com.masroofy.backend.firebase.FirebaseIdentityClient;
import com.masroofy.backend.firebase.VerifiedToken;
import com.masroofy.backend.service.EmailService;
import com.masroofy.backend.support.LedgerFixtures;
import com.masroofy.backend.support.PostgresTestSupport;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.containers.wait.strategy.Wait;
import org.testcontainers.images.builder.ImageFromDockerfile;

/**
 * The backend calling the REAL voice model (Agents/voice-model, rules pipeline), built from its light test image
 * (Dockerfile.test: no LLM). Only Firebase and email are mocked. Proves the parse → confirm chain end to end: parse
 * stores nothing (typed text, or speech with the recognizer's other guesses and confidence), confirm saves a
 * PostgreSQL transaction with source voice, and the model's own SQLite is never written.
 */
@SpringBootTest
@AutoConfigureMockMvc
class VoiceModelIntegrationTest extends PostgresTestSupport {

    static final GenericContainer<?> VOICE_MODEL = new GenericContainer<>(
            new ImageFromDockerfile("masroofy-voice-model:test", false)
                    .withDockerfile(Path.of("../Agents/voice-model/Dockerfile.test")))
            .withExposedPorts(8000)
            .waitingFor(Wait.forHttp("/health").forStatusCode(200).withStartupTimeout(Duration.ofMinutes(3)));

    static {
        VOICE_MODEL.start();
    }

    @DynamicPropertySource
    static void voiceModel(DynamicPropertyRegistry registry) {
        registry.add("app.voice-model.base-url",
                () -> "http://" + VOICE_MODEL.getHost() + ":" + VOICE_MODEL.getMappedPort(8000));
    }

    private static final String EMAIL = "voice-it@example.com";
    private static final ZoneId CAIRO = ZoneId.of("Africa/Cairo");

    @Autowired
    private MockMvc mvc;
    @Autowired
    private ObjectMapper json;
    @Autowired
    private JdbcTemplate jdbc;

    @MockitoBean
    private FirebaseApp firebaseApp;
    @MockitoBean
    private FirebaseAuth firebaseAuth;
    @MockitoBean
    private FirebaseIdentityClient firebase;
    @MockitoBean
    private EmailService emailService;

    private UUID user;
    private UUID account;

    @BeforeEach
    void setUp() {
        jdbc.update("DELETE FROM users WHERE email = ?", EMAIL);
        user = jdbc.queryForObject("""
                INSERT INTO users (id, firebase_uid, email, full_name, timezone, email_verified_at, terms_accepted_at,
                                   created_at, updated_at)
                VALUES (gen_random_uuid(), 'uid-voice', ?, 'Mariam Ali', 'Africa/Cairo', now(), now(), now(), now())
                RETURNING id""", UUID.class, EMAIL);
        account = new LedgerFixtures(jdbc).account(user, "Cash", "cash", "EGP", "0",
                Instant.now().minusSeconds(86400 * 30));
        when(firebase.verifyIdToken("voice-token", true)).thenReturn(new VerifiedToken("uid-voice", EMAIL));
    }

    @AfterEach
    void cleanUp() {
        jdbc.update("DELETE FROM users WHERE email = ?", EMAIL);
    }

    private JsonNode parse(String text) throws Exception {
        return parse(Map.of("text", text));
    }

    private JsonNode parse(Map<String, Object> body) throws Exception {
        String response = mvc.perform(post("/api/v1/voice/parse").header("Authorization", "Bearer voice-token")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsString(body)))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        return json.readTree(response);
    }

    private long transactions() {
        return jdbc.queryForObject("SELECT count(*) FROM transactions WHERE user_id = ?", Long.class, user);
    }

    private static LocalDate yesterday() {
        return LocalDate.now(CAIRO).minusDays(1);
    }

    @Test
    void arabicSentenceIsReadIntoACamelCaseDraftAndNothingIsStored() throws Exception {
        JsonNode r = parse("صرفت 250 على groceries امبارح");

        assertThat(r.path("type").asText()).isEqualTo("EXPENSE");
        assertThat(r.path("amount").asText()).isEqualTo("250.00");
        assertThat(r.path("currency").asText()).isEqualTo("EGP");
        assertThat(r.path("categoryKey").asText()).isEqualTo("groceries");
        assertThat(r.path("date").asText()).isEqualTo(yesterday().toString());
        assertThat(r.path("transcript").asText()).isEqualTo("صرفت 250 على groceries امبارح");
        assertThat(r.has("transaction_type")).isFalse();
        assertThat(transactions()).isZero();
    }

    @Test
    void severalExpensesInOneSentenceComeBackAsItems() throws Exception {
        JsonNode r = parse("دفعت 200 جنيه في كارفور و 50 جنيه في أوبر امبارح");

        assertThat(r.path("expenseCount").asInt()).isEqualTo(2);
        assertThat(r.path("items")).hasSize(2);
        assertThat(r.path("items").get(0).path("amount").asText()).isEqualTo("200.00");
        assertThat(r.path("items").get(1).path("amount").asText()).isEqualTo("50.00");
        assertThat(r.path("amount").asText()).isEqualTo("200.00");
    }

    @Test
    void aSentenceWithoutAnAmountIsNotAnError() throws Exception {
        JsonNode r = parse("دفعت تمن البنزين");

        assertThat(r.has("amount")).isFalse();
        assertThat(r.path("needsReview").toString()).contains("\"amount\"");
    }

    @Test
    void speechTheRecognizerWasUnsureOfFlagsTheAmount() throws Exception {
        JsonNode r = parse(Map.of("text", "دفعت ١٥٠ جنيه في اوبر امبارح", "source", "speech",
                "speechConfidence", 0.3));

        assertThat(r.path("amount").asText()).isEqualTo("150.00");
        assertThat(r.path("merchant").asText()).isEqualTo("Uber");
        assertThat(r.path("categoryKey").asText()).isEqualTo("transport");
        assertThat(r.path("date").asText()).isEqualTo(yesterday().toString());
        assertThat(r.path("needsReview").toString()).contains("\"amount\"");

        // The same sentence heard with confidence is not flagged.
        JsonNode sure = parse(Map.of("text", "دفعت ١٥٠ جنيه في اوبر امبارح", "source", "speech",
                "speechConfidence", 0.9));
        assertThat(sure.path("needsReview").toString()).doesNotContain("\"amount\"");
    }

    @Test
    void theRecognizerGuessThatGivesAnAmountIsUsedAndBecomesTheTranscript() throws Exception {
        JsonNode r = parse(Map.of("text", "دفعت جنيه في اوبر امبارح", "source", "speech",
                "alternatives", List.of("دفعت 150 جنيه في اوبر امبارح")));

        assertThat(r.path("amount").asText()).isEqualTo("150.00");
        assertThat(r.path("merchant").asText()).isEqualTo("Uber");
        assertThat(r.path("transcript").asText()).isEqualTo("دفعت 150 جنيه في اوبر امبارح");
        assertThat(r.path("needsReview").toString()).doesNotContain("\"amount\"");
        assertThat(transactions()).isZero();
    }

    @Test
    void theRecognizersGuessesWithTypedTextAreRefused() throws Exception {
        mvc.perform(post("/api/v1/voice/parse").header("Authorization", "Bearer voice-token")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsString(Map.of("text", "paid 50", "alternatives", List.of("paid 15")))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.fieldErrors[0].field").value("alternatives"));
    }

    @Test
    void parsedThenConfirmedIntoAVoiceTransactionOnce() throws Exception {
        JsonNode draft = parse("صرفت 250 على groceries امبارح");
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("clientRequestId", UUID.randomUUID().toString());
        body.put("type", draft.path("type").asText());
        body.put("amount", draft.path("amount").asText());
        body.put("title", "Groceries");
        body.put("categoryKey", draft.path("categoryKey").asText());
        body.put("date", draft.path("date").asText());
        body.put("accountId", account.toString());
        String request = json.writeValueAsString(body);

        String created = mvc.perform(post("/api/v1/voice/confirm").header("Authorization", "Bearer voice-token")
                        .contentType(MediaType.APPLICATION_JSON).content(request))
                .andExpect(status().isCreated())
                .andExpect(header().exists("Location"))
                .andReturn().getResponse().getContentAsString();
        JsonNode tx = json.readTree(created);
        assertThat(tx.path("source").asText()).isEqualTo("voice");
        assertThat(tx.path("amount").asText()).isEqualTo("250.00");
        assertThat(jdbc.queryForObject("SELECT source FROM transactions WHERE id = ?::uuid", String.class,
                tx.path("id").asText())).isEqualTo("voice");

        // A retry with the same clientRequestId returns the same transaction and saves nothing new.
        String again = mvc.perform(post("/api/v1/voice/confirm").header("Authorization", "Bearer voice-token")
                        .contentType(MediaType.APPLICATION_JSON).content(request))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        assertThat(json.readTree(again).path("id").asText()).isEqualTo(tx.path("id").asText());
        assertThat(transactions()).isEqualTo(1);
    }

    @Test
    void theModelsOwnSqliteIsNeverWritten() throws Exception {
        parse("صرفت 250 على groceries امبارح");

        // Dockerfile.test sets DB_PATH=/tmp/expenses.db; the model only creates it when its confirm is called.
        var result = VOICE_MODEL.execInContainer("sh", "-c", "test -e /tmp/expenses.db && echo exists || echo absent");
        assertThat(result.getStdout().trim()).isEqualTo("absent");
    }
}
