package com.masroofy.backend;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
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
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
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
import com.github.dockerjava.api.exception.NotFoundException;
import org.testcontainers.DockerClientFactory;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.containers.wait.strategy.Wait;
import org.testcontainers.images.builder.ImageFromDockerfile;
import org.testcontainers.utility.DockerImageName;

/**
 * The backend calling the REAL SMS model, in the same image docker-compose runs (masroofy-sms-model:local, built from
 * Agents/sms/Dockerfile; built here when missing). Only Firebase and email are mocked.
 */
@SpringBootTest
@AutoConfigureMockMvc
class SmsModelIntegrationTest extends PostgresTestSupport {

    /** The image docker-compose builds (masroofy-sms-model:local); built here from the Dockerfile when absent. */
    static final String COMPOSE_IMAGE = "masroofy-sms-model:local";

    static final GenericContainer<?> SMS_MODEL = smsModelContainer()
            .withExposedPorts(8000)
            .waitingFor(Wait.forHttp("/health").forStatusCode(200).withStartupTimeout(Duration.ofMinutes(2)));

    static {
        SMS_MODEL.start();
    }

    private static GenericContainer<?> smsModelContainer() {
        boolean built;
        try {
            DockerClientFactory.instance().client().inspectImageCmd(COMPOSE_IMAGE).exec();
            built = true;
        } catch (NotFoundException e) {
            built = false;
        }
        return built
                ? new GenericContainer<>(DockerImageName.parse(COMPOSE_IMAGE))
                : new GenericContainer<>(new ImageFromDockerfile(COMPOSE_IMAGE, false)
                        .withDockerfile(Path.of("../Agents/sms/Dockerfile")));
    }

    @DynamicPropertySource
    static void smsModel(DynamicPropertyRegistry registry) {
        registry.add("app.sms-model.base-url",
                () -> "http://" + SMS_MODEL.getHost() + ":" + SMS_MODEL.getMappedPort(8000));
    }

    private static final String EMAIL = "sms-it@example.com";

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
    private UUID cardAccount;

    @BeforeEach
    void setUp() {
        jdbc.update("DELETE FROM users WHERE email = ?", EMAIL);
        LedgerFixtures fx = new LedgerFixtures(jdbc);
        user = jdbc.queryForObject("""
                INSERT INTO users (id, firebase_uid, email, full_name, email_verified_at, terms_accepted_at,
                                   created_at, updated_at)
                VALUES (gen_random_uuid(), 'uid-sms', ?, 'Mariam Ali', now(), now(), now(), now()) RETURNING id""",
                UUID.class, EMAIL);
        cardAccount = fx.account(user, "SphinxCard Visa", "card", "EGP", "0", Instant.now().minusSeconds(3600));
        jdbc.update("UPDATE accounts SET card_last4 = '9507' WHERE id = ?", cardAccount);
        when(firebase.verifyIdToken("sms-token", true)).thenReturn(new VerifiedToken("uid-sms", EMAIL));
    }

    @AfterEach
    void cleanUp() {
        jdbc.update("DELETE FROM users WHERE email = ?", EMAIL);
    }

    /** POST /parse; 201 = stored as a new pending transaction, 200 = not stored or stored before. */
    private JsonNode parse(String sms, int expectedStatus) throws Exception {
        String response = mvc.perform(post("/api/v1/sms/parse").header("Authorization", "Bearer sms-token")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsString(Map.of("sender", "SphinxCard", "body", sms))))
                .andExpect(status().is(expectedStatus))
                .andReturn().getResponse().getContentAsString();
        return json.readTree(response);
    }

    private long pendingRows() {
        return jdbc.queryForObject("SELECT count(*) FROM pending_transactions WHERE user_id = ?", Long.class, user);
    }

    private static int modelLoads() throws Exception {
        HttpResponse<String> health = HttpClient.newHttpClient().send(HttpRequest.newBuilder(URI.create(
                        "http://" + SMS_MODEL.getHost() + ":" + SMS_MODEL.getMappedPort(8000) + "/health")).build(),
                HttpResponse.BodyHandlers.ofString());
        return new ObjectMapper().readTree(health.body()).path("model_loads").asInt();
    }

    @Test
    void englishCardPurchaseIsReadAndMatchedToTheUsersCard() throws Exception {
        JsonNode r = parse("SphinxCard: Purchase of EGP 38.32 at NADA JUICE BAR OBOUR using card **9507 on "
                + "25 Sep 2026 07:58. Avail. limit EGP 9,079.09", 201);

        assertThat(r.path("status").asText()).isEqualTo("pending");
        assertThat(r.path("transaction").asBoolean()).isTrue();
        assertThat(r.path("type").asText()).isEqualTo("debit");
        assertThat(r.path("direction").asText()).isEqualTo("OUT");
        assertThat(r.path("amount").asText()).isEqualTo("38.32");
        assertThat(r.path("currency").asText()).isEqualTo("EGP");
        assertThat(r.path("merchant").asText()).isEqualTo("NADA JUICE BAR OBOUR");
        assertThat(r.path("channel").asText()).isEqualTo("card");
        assertThat(r.path("date").asText()).isEqualTo("2026-09-25");
        assertThat(r.path("time").asText()).isEqualTo("07:58");
        assertThat(r.path("accountLast4").asText()).isEqualTo("9507");
        assertThat(r.path("account").path("id").asText()).isEqualTo(cardAccount.toString());
        assertThat(r.path("account").path("name").asText()).isEqualTo("SphinxCard Visa");

        // Stored exactly as read.
        Map<String, Object> row = jdbc.queryForMap("SELECT * FROM pending_transactions WHERE id = ?::uuid",
                r.path("id").asText());
        assertThat(row.get("user_id")).isEqualTo(user);
        assertThat(row.get("status")).isEqualTo("pending");
        assertThat(row.get("sender")).isEqualTo("SphinxCard");
        assertThat(row.get("model_type")).isEqualTo("debit");
        assertThat(row.get("direction")).isEqualTo("OUT");
        assertThat(row.get("amount")).hasToString("38.32");
        assertThat(row.get("currency")).isEqualTo("EGP");
        assertThat(row.get("merchant")).isEqualTo("NADA JUICE BAR OBOUR");
        assertThat(row.get("sms_date")).hasToString("2026-09-25");
        assertThat(row.get("sms_time")).hasToString("07:58:00");
        assertThat(row.get("account_id")).isEqualTo(cardAccount);
        assertThat(row.get("transaction_id")).isNull();
        assertThat(row.get("resolved_at")).isNull();
    }

    @Test
    void readByTheRealModelThenConfirmedIntoATransaction() throws Exception {
        JsonNode parsed = parse("SphinxCard: Purchase of EGP 38.32 at NADA JUICE BAR OBOUR using card **9507 on "
                + "25 Sep 2026 07:58. Avail. limit EGP 9,079.09", 201);

        String confirmed = mvc.perform(post("/api/v1/sms/pending/" + parsed.path("id").asText() + "/confirm")
                        .header("Authorization", "Bearer sms-token").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"categoryKey\":\"dining\"}"))
                .andExpect(status().isCreated())
                .andReturn().getResponse().getContentAsString();
        JsonNode tx = json.readTree(confirmed).path("transaction");

        assertThat(tx.path("type").asText()).isEqualTo("EXPENSE");
        assertThat(tx.path("amount").asText()).isEqualTo("38.32");
        assertThat(tx.path("title").asText()).isEqualTo("NADA JUICE BAR OBOUR");
        assertThat(tx.path("account").path("id").asText()).isEqualTo(cardAccount.toString());
        assertThat(tx.path("date").asText()).isEqualTo("2026-09-25");
        assertThat(tx.path("time").asText()).isEqualTo("07:58");
        assertThat(tx.path("source").asText()).isEqualTo("sms");
        assertThat(jdbc.queryForObject("SELECT source FROM transactions WHERE id = ?::uuid", String.class,
                tx.path("id").asText())).isEqualTo("sms");
        assertThat(jdbc.queryForObject("SELECT transaction_id FROM pending_transactions WHERE id = ?::uuid",
                UUID.class, parsed.path("id").asText())).hasToString(tx.path("id").asText());
    }

    @Test
    void arabicInstapayTransfer() throws Exception {
        JsonNode r = parse("عزيزي العميل، تم خصم 1,028.31 جنيه من حسابكم ****3682 مقابل تحويل لحظي (IPN) إلى رامي "
                + "البدري يوم 10/08/26 الساعة 15:49. الرصيد المتاح 21,397.59 جنيه", 201);

        assertThat(r.path("type").asText()).isEqualTo("transfer_out");
        assertThat(r.path("amount").asText()).isEqualTo("1028.31");
        assertThat(r.path("balanceAfter").asText()).isEqualTo("21397.59");
        assertThat(r.path("merchant").asText()).isEqualTo("رامي البدري");
        assertThat(r.path("channel").asText()).isEqualTo("instapay");
        assertThat(r.path("date").asText()).isEqualTo("2026-08-10");
        assertThat(r.path("account").isMissingNode()).isTrue();   // the user has no card ending 3682
    }

    @Test
    void anOtpIsNotATransaction() throws Exception {
        JsonNode r = parse("Your CIB verification code is 482915. Never share it with anyone.", 200);

        assertThat(r.path("transaction").asBoolean()).isFalse();
        assertThat(r.path("id").isMissingNode()).isTrue();
        assertThat(pendingRows()).isZero(); // an OTP is never stored
        assertThat(r.path("amount").isMissingNode()).isTrue();
        assertThat(r.path("confidence").asDouble()).isBetween(0.0, 1.0);
    }

    @Test
    void theModelIsLoadedOnceNoMatterHowManyRequests() throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(8);
        try {
            List<Future<JsonNode>> answers = new ArrayList<>();
            for (int i = 0; i < 24; i++) {
                int n = i;
                answers.add(pool.submit(() -> parse("CIB: Purchase of EGP " + (100 + n) + ".00 at CARREFOUR using "
                        + "card **9507 on 28 Oct 2026 14:32", 201)));
            }
            for (int i = 0; i < answers.size(); i++) {
                assertThat(answers.get(i).get().path("amount").asText()).isEqualTo((100 + i) + ".00");
            }
        } finally {
            pool.shutdown();
        }
        assertThat(pendingRows()).isEqualTo(24);
        assertThat(modelLoads()).isEqualTo(1);
    }

    @Test
    void theSameSmsSentManyTimesAtOnceIsStoredOnce() throws Exception {
        String sms = "CIB: Purchase of EGP 77.00 at KFC using card **9507 on 28 Oct 2026 20:15";
        ExecutorService pool = Executors.newFixedThreadPool(8);
        List<String> ids = new ArrayList<>();
        try {
            List<Future<String>> answers = new ArrayList<>();
            for (int i = 0; i < 16; i++) {
                answers.add(pool.submit(() -> {
                    var result = mvc.perform(post("/api/v1/sms/parse").header("Authorization", "Bearer sms-token")
                                    .contentType(MediaType.APPLICATION_JSON)
                                    .content(json.writeValueAsString(Map.of("body", sms))))
                            .andReturn().getResponse();
                    assertThat(result.getStatus()).isIn(200, 201);
                    return result.getStatus() + " " + json.readTree(result.getContentAsString()).path("id").asText();
                }));
            }
            for (Future<String> answer : answers) {
                ids.add(answer.get());
            }
        } finally {
            pool.shutdown();
        }
        assertThat(ids.stream().filter(s -> s.startsWith("201"))).hasSize(1);
        assertThat(ids.stream().map(s -> s.substring(4)).distinct()).hasSize(1);
        assertThat(pendingRows()).isEqualTo(1);
    }

    @Test
    void emptySmsNeverReachesTheModel() throws Exception {
        mvc.perform(post("/api/v1/sms/parse").header("Authorization", "Bearer sms-token")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"body\":\"  \"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.fieldErrors[0].field").value("body"));
    }
}
