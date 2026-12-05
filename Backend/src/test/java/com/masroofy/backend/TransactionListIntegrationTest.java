package com.masroofy.backend;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.google.firebase.FirebaseApp;
import com.google.firebase.auth.FirebaseAuth;
import com.masroofy.backend.firebase.FirebaseIdentityClient;
import com.masroofy.backend.firebase.VerifiedToken;
import com.masroofy.backend.service.EmailService;
import com.masroofy.backend.service.UserRegisteredEvent;
import com.masroofy.backend.smsmodel.SmsModelClient;
import com.masroofy.backend.smsmodel.SmsPrediction;
import com.masroofy.backend.support.LedgerFixtures;
import com.masroofy.backend.support.PostgresTestSupport;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

/**
 * "View all" (03-01) end to end on a real PostgreSQL: GET /api/v1/transactions lists what the user added by hand and
 * what they confirmed from an SMS, but not an SMS still waiting for review or one they ignored. The SMS model is
 * mocked so every answer is known.
 */
@SpringBootTest
@AutoConfigureMockMvc
class TransactionListIntegrationTest extends PostgresTestSupport {

    private static final String EMAIL = "list-flow@example.com";
    private static final String OTHER_EMAIL = "list-flow-other@example.com";
    private static final String TOKEN = "Bearer list-flow";
    private static final String OTHER_TOKEN = "Bearer list-flow-other";
    private static final ZoneId CAIRO = ZoneId.of("Africa/Cairo");

    private static final String PURCHASE = "CIB: Purchase of EGP 850.00 at CARREFOUR using card **4821";
    private static final String SALARY = "Salary credited: EGP 25,000.00 to your account ***4821";
    private static final String OLD_PURCHASE = "CIB: Purchase of EGP 444.00 at IKEA using card **4821";
    private static final String WAITING = "CIB: Purchase of EGP 99.00 at UBER using card **4821";
    private static final String IGNORED = "CIB: Purchase of EGP 77.00 at TALABAT using card **4821";

    @Autowired
    private MockMvc mvc;
    @Autowired
    private JdbcTemplate jdbc;
    @Autowired
    private ObjectMapper json;
    @Autowired
    private ApplicationEventPublisher events;

    @MockitoBean
    private FirebaseApp firebaseApp;
    @MockitoBean
    private FirebaseAuth firebaseAuth;
    @MockitoBean
    private FirebaseIdentityClient firebase;
    @MockitoBean
    private EmailService emailService;
    @MockitoBean
    private SmsModelClient smsModel;

    private UUID cib;
    private UUID otherCash;
    private LocalDate today;
    private LocalDate lastMonth;

    @BeforeEach
    void setUp() {
        cleanUp();
        LedgerFixtures fx = new LedgerFixtures(jdbc);
        UUID user = fx.user(EMAIL);
        UUID otherUser = fx.user(OTHER_EMAIL);
        events.publishEvent(new UserRegisteredEvent(user, EMAIL));
        cib = fx.account(user, "CIB Account", "bank", "EGP", "12000.00", Instant.now().minusSeconds(90L * 86400));
        jdbc.update("UPDATE accounts SET card_last4 = '4821' WHERE id = ?", cib);
        otherCash = fx.account(otherUser, "Cash", "cash", "EGP", "0", Instant.now().minusSeconds(86400));
        when(firebase.verifyIdToken("list-flow", true)).thenReturn(new VerifiedToken("uid-" + user, EMAIL));
        when(firebase.verifyIdToken("list-flow-other", true))
                .thenReturn(new VerifiedToken("uid-" + otherUser, OTHER_EMAIL));

        today = LocalDate.now(CAIRO);
        lastMonth = today.minusMonths(1).withDayOfMonth(15);
        prediction(PURCHASE, "debit", 850.0, "CARREFOUR", today);
        prediction(SALARY, "credit", 25000.0, null, today);
        prediction(OLD_PURCHASE, "debit", 444.0, "IKEA", lastMonth);
        prediction(WAITING, "debit", 99.0, "UBER", today);
        prediction(IGNORED, "debit", 77.0, "TALABAT", today);
    }

    @AfterEach
    void cleanUp() {
        jdbc.update("DELETE FROM users WHERE email IN (?, ?)", EMAIL, OTHER_EMAIL);
    }

    // ---- helpers ---------------------------------------------------------------------------------------------------

    private void prediction(String sms, String type, double amount, String merchant, LocalDate date) {
        when(smsModel.parse(sms)).thenReturn(new SmsPrediction(true, type, amount, "EGP", null, null, merchant,
                "card", date.toString(), "4821", 0.99, null));
    }

    private JsonNode call(MockHttpServletResponse response, int expectedStatus) throws Exception {
        assertThat(response.getStatus()).as(response.getContentAsString()).isEqualTo(expectedStatus);
        return json.readTree(response.getContentAsString());
    }

    private String smsPending(String sms) throws Exception {
        return call(mvc.perform(post("/api/v1/sms/parse").header("Authorization", TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content(json.writeValueAsString(Map.of("sender", "CIB", "body", sms))))
                .andReturn().getResponse(), 201).path("id").asText();
    }

    private String confirmSms(String sms, String categoryKey) throws Exception {
        String id = smsPending(sms);
        return call(mvc.perform(post("/api/v1/sms/pending/" + id + "/confirm").header("Authorization", TOKEN)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"categoryKey\":\"" + categoryKey + "\"}"))
                .andReturn().getResponse(), 201).path("transaction").path("id").asText();
    }

    private String addByHand(String token, UUID accountId, String title, String amount) throws Exception {
        String body = json.writeValueAsString(Map.of("clientRequestId", UUID.randomUUID().toString(),
                "type", "EXPENSE", "amount", amount, "title", title, "categoryKey", "transport",
                "date", today.toString(), "accountId", accountId.toString()));
        return call(mvc.perform(post("/api/v1/transactions").header("Authorization", token)
                .contentType(MediaType.APPLICATION_JSON).content(body))
                .andReturn().getResponse(), 201).path("id").asText();
    }

    private JsonNode list(String token, String query) throws Exception {
        return call(mvc.perform(get("/api/v1/transactions" + query).header("Authorization", token))
                .andReturn().getResponse(), 200);
    }

    private static List<String> ids(JsonNode page) {
        List<String> ids = new ArrayList<>();
        page.path("items").forEach(item -> ids.add(item.path("id").asText()));
        return ids;
    }

    // ---- tests -----------------------------------------------------------------------------------------------------

    @Test
    void listsHandAddedAndSmsConfirmedTransactionsButNotSmsStillUnderReviewOrIgnored() throws Exception {
        String manual = addByHand(TOKEN, cib, "Uber ride", "120.00");
        String carrefour = confirmSms(PURCHASE, "groceries");
        String salary = confirmSms(SALARY, "salary");
        String ikea = confirmSms(OLD_PURCHASE, "shopping");
        smsPending(WAITING);
        String ignored = smsPending(IGNORED);
        call(mvc.perform(post("/api/v1/sms/pending/" + ignored + "/ignore").header("Authorization", TOKEN))
                .andReturn().getResponse(), 200);
        addByHand(OTHER_TOKEN, otherCash, "Someone else", "5.00");

        JsonNode page = list(TOKEN, "");

        assertThat(ids(page)).containsExactlyInAnyOrder(manual, carrefour, salary, ikea);
        assertThat(ids(page).get(3)).isEqualTo(ikea); // last month's SMS comes last: newest first
        assertThat(page.has("nextCursor")).isFalse();
        for (JsonNode item : page.path("items")) {
            String id = item.path("id").asText();
            assertThat(item.path("source").asText()).isEqualTo(id.equals(manual) ? "manual" : "sms");
            assertThat(item.path("status").asText()).isEqualTo("confirmed");
            if (id.equals(carrefour)) {
                assertThat(item.path("signedAmount").asText()).isEqualTo("-850.00");
                assertThat(item.path("category").path("key").asText()).isEqualTo("groceries");
                assertThat(item.path("account").path("name").asText()).isEqualTo("CIB Account");
                assertThat(item.path("date").asText()).isEqualTo(today.toString());
            }
            if (id.equals(salary)) {
                assertThat(item.path("type").asText()).isEqualTo("INCOME");
                assertThat(item.path("signedAmount").asText()).isEqualTo("25000.00");
            }
            if (id.equals(ikea)) {
                assertThat(item.path("date").asText()).isEqualTo(lastMonth.toString());
            }
        }

        // The other user sees only their own.
        assertThat(ids(list(OTHER_TOKEN, ""))).hasSize(1);
    }

    @Test
    void filtersByDatesAndTypeAndPagesThroughEverythingOnce() throws Exception {
        List<String> all = new ArrayList<>();
        for (int i = 1; i <= 5; i++) {
            all.add(addByHand(TOKEN, cib, "Ride " + i, i + "0.00"));
        }
        String salary = confirmSms(SALARY, "salary");
        String ikea = confirmSms(OLD_PURCHASE, "shopping");
        all.add(salary);
        all.add(ikea);

        String month = "?from=" + lastMonth.withDayOfMonth(1) + "&to=" + lastMonth.withDayOfMonth(
                lastMonth.lengthOfMonth());
        assertThat(ids(list(TOKEN, month))).containsExactly(ikea);
        assertThat(ids(list(TOKEN, "?from=" + today + "&to=" + today))).hasSize(6).doesNotContain(ikea);
        assertThat(ids(list(TOKEN, "?type=income"))).containsExactly(salary);

        List<String> seen = new ArrayList<>();
        String query = "?limit=3";
        int pages = 0;
        while (true) {
            JsonNode page = list(TOKEN, query);
            pages++;
            seen.addAll(ids(page));
            if (!page.has("nextCursor")) {
                break;
            }
            query = "?limit=3&cursor=" + page.path("nextCursor").asText();
        }
        assertThat(pages).isEqualTo(3);
        assertThat(seen).hasSize(7).doesNotHaveDuplicates().containsExactlyInAnyOrderElementsOf(all);
    }

    @Test
    void badQueriesAre400WithEveryProblemAndNoTokenIs401() throws Exception {
        JsonNode error = call(mvc.perform(get("/api/v1/transactions?from=2026-13-01&to=x&type=transfer"
                        + "&cursor=nope&limit=500").header("Authorization", TOKEN)).andReturn().getResponse(), 400);
        assertThat(error.path("code").asText()).isEqualTo("VALIDATION_FAILED");
        List<String> fields = new ArrayList<>();
        error.path("fieldErrors").forEach(f -> fields.add(f.path("field").asText()));
        assertThat(fields).containsExactly("from", "to", "type", "cursor", "limit");

        call(mvc.perform(get("/api/v1/transactions?limit=abc").header("Authorization", TOKEN))
                .andReturn().getResponse(), 400);
        assertThat(mvc.perform(get("/api/v1/transactions")).andReturn().getResponse().getStatus()).isEqualTo(401);
    }
}
