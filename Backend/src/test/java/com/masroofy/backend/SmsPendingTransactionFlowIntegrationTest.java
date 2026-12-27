package com.masroofy.backend;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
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
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

/**
 * The SMS review flow end to end on a real PostgreSQL: the app sends an SMS, it is stored as a pending transaction,
 * the user confirms it (a real TRANSACTION, counted by the dashboard) or ignores it. The SMS model is mocked here so
 * every answer is known; SmsModelIntegrationTest runs the same flow against the real model.
 */
@SpringBootTest
@AutoConfigureMockMvc
class SmsPendingTransactionFlowIntegrationTest extends PostgresTestSupport {

    private static final String EMAIL = "sms-flow@example.com";
    private static final String OTHER_EMAIL = "sms-flow-other@example.com";
    private static final String TOKEN = "Bearer sms-flow";
    private static final String OTHER_TOKEN = "Bearer sms-flow-other";
    private static final ZoneId CAIRO = ZoneId.of("Africa/Cairo");

    private static final String PURCHASE = "CIB: Purchase of EGP 850.00 at CARREFOUR using card **4821";
    private static final String TRANSFER = "تم تحويل 500 جنيه إلى أحمد محمد عبر انستاباي من حساب ***4821 رسوم 1 جنيه";
    private static final String SALARY = "Salary credited: EGP 25,000.00 to your account ***4821";
    private static final String NETFLIX = "Purchase of USD 49.99 at NETFLIX.COM using card **4821";
    private static final String OTP = "Your OTP is 482193. Do not share it.";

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

    private UUID user;
    private UUID otherUser;
    private UUID cib;
    private String today;

    @BeforeEach
    void setUp() {
        cleanUp();
        LedgerFixtures fx = new LedgerFixtures(jdbc);
        user = fx.user(EMAIL);
        otherUser = fx.user(OTHER_EMAIL);
        events.publishEvent(new UserRegisteredEvent(user, EMAIL)); // the Cash account every user gets
        cib = fx.account(user, "CIB Account", "bank", "EGP", "12000.00", Instant.now().minusSeconds(86400));
        jdbc.update("UPDATE accounts SET card_last4 = '4821' WHERE id = ?", cib);
        when(firebase.verifyIdToken("sms-flow", true)).thenReturn(new VerifiedToken("uid-" + user, EMAIL));
        when(firebase.verifyIdToken("sms-flow-other", true))
                .thenReturn(new VerifiedToken("uid-" + otherUser, OTHER_EMAIL));

        today = LocalDate.now(CAIRO).toString();
        when(smsModel.parse(PURCHASE)).thenReturn(new SmsPrediction(true, "debit", 850.0, "EGP", null, 11150.0,
                "CARREFOUR", "card", today, "4821", 0.99, null));
        when(smsModel.parse(TRANSFER)).thenReturn(new SmsPrediction(true, "transfer_out", 500.0, "EGP", 1.0, null,
                "أحمد محمد", "instapay", today, "4821", 0.98, null));
        when(smsModel.parse(SALARY)).thenReturn(new SmsPrediction(true, "credit", 25000.0, "EGP", null, null, null,
                "bank_transfer", today, "4821", 0.97, null));
        when(smsModel.parse(NETFLIX)).thenReturn(new SmsPrediction(true, "debit", 49.99, "USD", null, null,
                "NETFLIX.COM", "card", today, "4821", 0.99, null));
        when(smsModel.parse(OTP)).thenReturn(new SmsPrediction(false, null, null, null, null, null, null, null, null,
                null, 0.99, null));
    }

    @AfterEach
    void cleanUp() {
        jdbc.update("DELETE FROM users WHERE email IN (?, ?)", EMAIL, OTHER_EMAIL);
    }

    // ---- helpers ---------------------------------------------------------------------------------------------------

    private MockHttpServletResponse send(String token, String sms) throws Exception {
        return mvc.perform(post("/api/v1/sms/parse").header("Authorization", token)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsString(Map.of("sender", "CIB", "body", sms))))
                .andReturn().getResponse();
    }

    private String storedId(String sms) throws Exception {
        MockHttpServletResponse r = send(TOKEN, sms);
        assertThat(r.getStatus()).isEqualTo(201);
        return json.readTree(r.getContentAsString()).path("id").asText();
    }

    private MockHttpServletResponse confirm(String token, String id, String body) throws Exception {
        return mvc.perform(post("/api/v1/sms/pending/" + id + "/confirm").header("Authorization", token)
                .contentType(MediaType.APPLICATION_JSON).content(body)).andReturn().getResponse();
    }

    private MockHttpServletResponse ignore(String token, String id) throws Exception {
        return mvc.perform(post("/api/v1/sms/pending/" + id + "/ignore").header("Authorization", token))
                .andReturn().getResponse();
    }

    private JsonNode body(MockHttpServletResponse r) throws Exception {
        return json.readTree(r.getContentAsString());
    }

    private long count(String sql, Object... args) {
        return jdbc.queryForObject(sql, Long.class, args);
    }

    private Map<String, Object> pendingRow(String id) {
        return jdbc.queryForMap("SELECT * FROM pending_transactions WHERE id = ?::uuid", id);
    }

    // ---- the flow --------------------------------------------------------------------------------------------------

    @Test
    void smsIsStoredAsPendingThenConfirmedIntoATransactionTheDashboardCounts() throws Exception {
        // 1. The app sends the SMS: stored as pending, nothing in the ledger yet.
        MockHttpServletResponse parsed = send(TOKEN, PURCHASE);
        assertThat(parsed.getStatus()).isEqualTo(201);
        JsonNode sms = body(parsed);
        String id = sms.path("id").asText();
        assertThat(parsed.getHeader("Location")).isEqualTo("/api/v1/sms/pending/" + id);
        assertThat(sms.path("status").asText()).isEqualTo("pending");
        assertThat(sms.path("account").path("name").asText()).isEqualTo("CIB Account");

        Map<String, Object> row = pendingRow(id);
        assertThat(row.get("user_id")).isEqualTo(user);
        assertThat(row.get("status")).isEqualTo("pending");
        assertThat(row.get("body")).isEqualTo(PURCHASE);
        assertThat((String) row.get("body_sha256")).hasSize(64);
        assertThat(row.get("amount")).hasToString("850.00");
        assertThat(row.get("balance_after")).hasToString("11150.00");
        assertThat(row.get("account_id")).isEqualTo(cib);
        assertThat(count("SELECT count(*) FROM transactions WHERE user_id = ?", user)).isZero();
        mvc.perform(get("/api/v1/dashboard").header("Authorization", TOKEN))
                .andExpect(jsonPath("$.badges.pendingReview").value(1))   // Home's "to review" badge
                .andExpect(jsonPath("$.summary.totalExpense").value("0.00")); // not money yet

        // 2. The review list shows it; so does GET by id.
        mvc.perform(get("/api/v1/sms/pending").header("Authorization", TOKEN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(1))
                .andExpect(jsonPath("$[0].id").value(id))
                .andExpect(jsonPath("$[0].body").value(PURCHASE))
                .andExpect(jsonPath("$[0].amount").value("850.00"));
        mvc.perform(get("/api/v1/sms/pending/" + id).header("Authorization", TOKEN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.merchant").value("CARREFOUR"));

        // 3. Confirm with only a category.
        MockHttpServletResponse confirmed = confirm(TOKEN, id, "{\"categoryKey\":\"groceries\"}");
        assertThat(confirmed.getStatus()).isEqualTo(201);
        JsonNode result = body(confirmed);
        String txId = result.path("transaction").path("id").asText();
        assertThat(confirmed.getHeader("Location")).isEqualTo("/api/v1/transactions/" + txId);
        assertThat(result.path("transaction").path("type").asText()).isEqualTo("EXPENSE");
        assertThat(result.path("transaction").path("amount").asText()).isEqualTo("850.00");
        assertThat(result.path("transaction").path("title").asText()).isEqualTo("CARREFOUR");
        assertThat(result.path("transaction").path("category").path("key").asText()).isEqualTo("groceries");
        assertThat(result.path("transaction").path("account").path("id").asText()).isEqualTo(cib.toString());
        assertThat(result.path("transaction").path("date").asText()).isEqualTo(today);
        assertThat(result.path("transaction").path("source").asText()).isEqualTo("sms");
        assertThat(result.path("transaction").path("status").asText()).isEqualTo("confirmed");
        assertThat(result.path("pending").path("status").asText()).isEqualTo("confirmed");
        assertThat(result.path("pending").path("transactionId").asText()).isEqualTo(txId);

        // The database: one transaction (source sms, client_request_id = the pending id), its audit row, and the
        // pending row linked to it.
        Map<String, Object> tx = jdbc.queryForMap("SELECT * FROM transactions WHERE id = ?::uuid", txId);
        assertThat(tx.get("user_id")).isEqualTo(user);
        assertThat(tx.get("account_id")).isEqualTo(cib);
        assertThat(tx.get("type")).isEqualTo("expense");
        assertThat(tx.get("amount")).hasToString("850.00");
        assertThat(tx.get("currency")).isEqualTo("EGP");
        assertThat(tx.get("source")).isEqualTo("sms");
        assertThat(tx.get("status")).isEqualTo("confirmed");
        assertThat(tx.get("merchant")).isEqualTo("CARREFOUR");
        assertThat(tx.get("client_request_id")).hasToString(id);
        assertThat(tx.get("category_id")).isEqualTo(LedgerFixtures.GROCERIES);
        assertThat(jdbc.queryForObject("SELECT after->>'source' FROM audit_log WHERE entity_id = ?::uuid",
                String.class, txId)).isEqualTo("sms");
        row = pendingRow(id);
        assertThat(row.get("status")).isEqualTo("confirmed");
        assertThat(row.get("transaction_id")).hasToString(txId);
        assertThat(row.get("resolved_at")).isNotNull();

        // 4. Confirm again (a retry): the same transaction, nothing new.
        MockHttpServletResponse again = confirm(TOKEN, id, "{\"categoryKey\":\"groceries\"}");
        assertThat(again.getStatus()).isEqualTo(200);
        assertThat(body(again).path("transaction").path("id").asText()).isEqualTo(txId);
        assertThat(count("SELECT count(*) FROM transactions WHERE user_id = ?", user)).isEqualTo(1);
        assertThat(count("SELECT count(*) FROM audit_log WHERE user_id = ?", user)).isEqualTo(1);

        // 5. The same SMS sent again: the stored row, now confirmed; not stored twice.
        MockHttpServletResponse resent = send(TOKEN, PURCHASE);
        assertThat(resent.getStatus()).isEqualTo(200);
        assertThat(body(resent).path("id").asText()).isEqualTo(id);
        assertThat(body(resent).path("status").asText()).isEqualTo("confirmed");
        assertThat(count("SELECT count(*) FROM pending_transactions WHERE user_id = ?", user)).isEqualTo(1);

        // 6. A confirmed SMS cannot be ignored any more; the review list is empty.
        MockHttpServletResponse ignored = ignore(TOKEN, id);
        assertThat(ignored.getStatus()).isEqualTo(409);
        assertThat(body(ignored).path("code").asText()).isEqualTo("PENDING_TRANSACTION_RESOLVED");
        mvc.perform(get("/api/v1/sms/pending").header("Authorization", TOKEN))
                .andExpect(jsonPath("$").isEmpty());
        mvc.perform(get("/api/v1/sms/pending?status=confirmed").header("Authorization", TOKEN))
                .andExpect(jsonPath("$[0].transactionId").value(txId));

        // 7. Home: the dashboard counts it and the CIB balance dropped.
        JsonNode dashboard = body(mvc.perform(get("/api/v1/dashboard").header("Authorization", TOKEN))
                .andExpect(status().isOk()).andReturn().getResponse());
        assertThat(dashboard.path("summary").path("totalExpense").asText()).isEqualTo("850.00");
        assertThat(dashboard.path("badges").path("pendingReview").asLong()).isZero();
        assertThat(dashboard.path("recentTransactions").get(0).path("id").asText()).isEqualTo(txId);
        mvc.perform(get("/api/v1/transactions/" + txId).header("Authorization", TOKEN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.source").value("sms"));
    }

    @Test
    void anIgnoredSmsNeverBecomesATransaction() throws Exception {
        String id = storedId(TRANSFER);

        MockHttpServletResponse ignored = ignore(TOKEN, id);
        assertThat(ignored.getStatus()).isEqualTo(200);
        assertThat(body(ignored).path("status").asText()).isEqualTo("ignored");
        assertThat(ignore(TOKEN, id).getStatus()).isEqualTo(200); // ignoring again is fine

        MockHttpServletResponse confirm = confirm(TOKEN, id, "{\"categoryKey\":\"other\"}");
        assertThat(confirm.getStatus()).isEqualTo(409);
        assertThat(body(confirm).path("code").asText()).isEqualTo("PENDING_TRANSACTION_RESOLVED");

        Map<String, Object> row = pendingRow(id);
        assertThat(row.get("status")).isEqualTo("ignored");
        assertThat(row.get("resolved_at")).isNotNull();
        assertThat(row.get("transaction_id")).isNull();
        assertThat(count("SELECT count(*) FROM transactions WHERE user_id = ?", user)).isZero();
        mvc.perform(get("/api/v1/sms/pending?status=ignored").header("Authorization", TOKEN))
                .andExpect(jsonPath("$[0].id").value(id));
    }

    @Test
    void defaultsFollowTheSmsAndTheUsersChangesWin() throws Exception {
        // Money out with a fee: an expense of amount + fee, titled with the person.
        String transfer = storedId(TRANSFER);
        JsonNode t = body(confirm(TOKEN, transfer, "{\"categoryKey\":\"other\"}")).path("transaction");
        assertThat(t.path("type").asText()).isEqualTo("EXPENSE");
        assertThat(t.path("amount").asText()).isEqualTo("501.00");
        assertThat(t.path("title").asText()).isEqualTo("أحمد محمد");

        // Money in: income; no merchant, so the sender is the title. The user changes title and note.
        String salary = storedId(SALARY);
        JsonNode s = body(confirm(TOKEN, salary,
                "{\"categoryKey\":\"salary\",\"title\":\"November salary\",\"note\":\"Bonus included\"}"))
                .path("transaction");
        assertThat(s.path("type").asText()).isEqualTo("INCOME");
        assertThat(s.path("amount").asText()).isEqualTo("25000.00");
        assertThat(s.path("title").asText()).isEqualTo("November salary");
        assertThat(s.path("note").asText()).isEqualTo("Bonus included");
        assertThat(s.path("category").path("key").asText()).isEqualTo("salary");
    }

    @Test
    void whatCannotBeTakenFromTheSmsMustBeSent() throws Exception {
        String netflix = storedId(NETFLIX);

        // Nothing sent: one answer lists everything still missing (the category, and the amount in EGP).
        MockHttpServletResponse noCategory = confirm(TOKEN, netflix, "{}");
        assertThat(noCategory.getStatus()).isEqualTo(400);
        assertThat(body(noCategory).path("fieldErrors").findValuesAsText("field"))
                .containsExactly("categoryKey", "amount");

        // A USD amount cannot go into the EGP account as is.
        MockHttpServletResponse usd = confirm(TOKEN, netflix, "{\"categoryKey\":\"shopping\"}");
        assertThat(usd.getStatus()).isEqualTo(400);
        assertThat(body(usd).path("fieldErrors").get(0).path("field").asText()).isEqualTo("amount");
        assertThat(body(usd).path("fieldErrors").get(0).path("code").asText()).isEqualTo("CurrencyMismatch");

        // An income category for an expense.
        MockHttpServletResponse kind = confirm(TOKEN, netflix,
                "{\"categoryKey\":\"salary\",\"amount\":\"2475.00\"}");
        assertThat(kind.getStatus()).isEqualTo(400);
        assertThat(body(kind).path("fieldErrors").get(0).path("code").asText()).isEqualTo("KindMismatch");

        // A date in the future.
        MockHttpServletResponse future = confirm(TOKEN, netflix,
                "{\"categoryKey\":\"shopping\",\"amount\":\"2475.00\",\"date\":\"" + LocalDate.now(CAIRO).plusDays(2)
                        + "\"}");
        assertThat(future.getStatus()).isEqualTo(400);
        assertThat(body(future).path("fieldErrors").get(0).path("field").asText()).isEqualTo("date");

        // Nothing was saved by the refused attempts; the SMS is still pending.
        assertThat(count("SELECT count(*) FROM transactions WHERE user_id = ?", user)).isZero();
        assertThat(pendingRow(netflix).get("status")).isEqualTo("pending");

        // With the EGP amount the card was charged.
        MockHttpServletResponse ok = confirm(TOKEN, netflix, "{\"categoryKey\":\"shopping\",\"amount\":\"2475.00\"}");
        assertThat(ok.getStatus()).isEqualTo(201);
        assertThat(body(ok).path("transaction").path("amount").asText()).isEqualTo("2475.00");
        assertThat(body(ok).path("transaction").path("currency").asText()).isEqualTo("EGP");
    }

    @Test
    void anOtpIsNeverStored() throws Exception {
        MockHttpServletResponse r = send(TOKEN, OTP);
        assertThat(r.getStatus()).isEqualTo(200);
        assertThat(body(r).path("transaction").asBoolean()).isFalse();
        assertThat(count("SELECT count(*) FROM pending_transactions WHERE user_id = ?", user)).isZero();
    }

    @Test
    void anotherUserCannotSeeConfirmOrIgnoreIt() throws Exception {
        String id = storedId(PURCHASE);

        mvc.perform(get("/api/v1/sms/pending/" + id).header("Authorization", OTHER_TOKEN))
                .andExpect(status().isNotFound());
        mvc.perform(get("/api/v1/sms/pending?status=all").header("Authorization", OTHER_TOKEN))
                .andExpect(jsonPath("$").isEmpty());
        assertThat(confirm(OTHER_TOKEN, id, "{\"categoryKey\":\"groceries\"}").getStatus()).isEqualTo(404);
        assertThat(ignore(OTHER_TOKEN, id).getStatus()).isEqualTo(404);
        assertThat(pendingRow(id).get("status")).isEqualTo("pending");

        // The same SMS text is the other user's own SMS: stored for them separately, not matched to our card.
        MockHttpServletResponse theirs = send(OTHER_TOKEN, PURCHASE);
        assertThat(theirs.getStatus()).isEqualTo(201);
        assertThat(body(theirs).path("id").asText()).isNotEqualTo(id);
        assertThat(body(theirs).path("account").isMissingNode()).isTrue();
        // ... and they cannot put it into our account.
        MockHttpServletResponse intoOurs = confirm(OTHER_TOKEN, body(theirs).path("id").asText(),
                "{\"categoryKey\":\"groceries\",\"accountId\":\"" + cib + "\"}");
        assertThat(intoOurs.getStatus()).isEqualTo(400);
        assertThat(body(intoOurs).path("fieldErrors").get(0).path("field").asText()).isEqualTo("accountId");
    }

    @Test
    void confirmingManyTimesAtOnceCreatesOneTransaction() throws Exception {
        String id = storedId(PURCHASE);
        List<Integer> statuses = runAtOnce(8, () -> confirm(TOKEN, id, "{\"categoryKey\":\"groceries\"}"));

        assertThat(statuses).containsOnly(200, 201);
        assertThat(statuses.stream().filter(s -> s == 201)).hasSize(1);
        assertThat(count("SELECT count(*) FROM transactions WHERE user_id = ?", user)).isEqualTo(1);
        assertThat(count("SELECT count(*) FROM audit_log WHERE user_id = ?", user)).isEqualTo(1);
        assertThat(pendingRow(id).get("status")).isEqualTo("confirmed");
    }

    @Test
    void confirmAndIgnoreAtOnceEndConsistent() throws Exception {
        when(smsModel.parse(anyString())).thenReturn(new SmsPrediction(true, "debit", 850.0, "EGP", null, null,
                "CARREFOUR", "card", today, "4821", 0.99, null));
        for (int round = 0; round < 5; round++) {
            String id = storedId(PURCHASE + " #" + round);
            List<MockHttpServletResponse> answers = new ArrayList<>();
            ExecutorService pool = Executors.newFixedThreadPool(2);
            CountDownLatch start = new CountDownLatch(1);
            try {
                Future<MockHttpServletResponse> c = pool.submit(() -> {
                    start.await();
                    return confirm(TOKEN, id, "{\"categoryKey\":\"groceries\"}");
                });
                Future<MockHttpServletResponse> i = pool.submit(() -> {
                    start.await();
                    return ignore(TOKEN, id);
                });
                start.countDown();
                answers.add(c.get());
                answers.add(i.get());
            } finally {
                pool.shutdown();
            }
            Map<String, Object> row = pendingRow(id);
            long txs = count("SELECT count(*) FROM transactions WHERE client_request_id = ?::uuid", id);
            if ("confirmed".equals(row.get("status"))) {
                assertThat(answers.get(0).getStatus()).isEqualTo(201);
                assertThat(answers.get(1).getStatus()).isEqualTo(409);
                assertThat(txs).isEqualTo(1);
                assertThat(row.get("transaction_id")).isNotNull();
            } else {
                assertThat(row.get("status")).isEqualTo("ignored");
                assertThat(answers.get(0).getStatus()).isEqualTo(409);
                assertThat(answers.get(1).getStatus()).isEqualTo(200);
                assertThat(txs).isZero();
            }
        }
    }

    @Test
    void theTableRefusesInconsistentRows() {
        String insert = """
                INSERT INTO pending_transactions (id, user_id, body, body_sha256, model_type, confidence, status,
                                                  resolved_at, transaction_id, created_at, updated_at)
                VALUES (gen_random_uuid(), ?, 'x', ?, 'debit', 0.9, ?, %s, %s, now(), now())""";
        String hash = "a".repeat(64);
        // confirmed / ignored need resolved_at; pending must not have one; only confirmed has a transaction.
        assertThatThrownBy(() -> jdbc.update(insert.formatted("NULL", "NULL"), user, hash, "confirmed"))
                .isInstanceOf(DataIntegrityViolationException.class);
        assertThatThrownBy(() -> jdbc.update(insert.formatted("now()", "NULL"), user, hash, "pending"))
                .isInstanceOf(DataIntegrityViolationException.class);
        assertThatThrownBy(() -> jdbc.update(insert.formatted("NULL", "NULL"), user, hash, "done"))
                .isInstanceOf(DataIntegrityViolationException.class);
        assertThatThrownBy(() -> jdbc.update("""
                INSERT INTO pending_transactions (id, user_id, body, body_sha256, model_type, confidence, amount,
                                                  status, created_at, updated_at)
                VALUES (gen_random_uuid(), ?, 'x', ?, 'debit', 0.9, -5, 'pending', now(), now())""", user, hash))
                .isInstanceOf(DataIntegrityViolationException.class);

        // Deleting the user deletes their SMS.
        jdbc.update(insert.formatted("NULL", "NULL"), user, hash, "pending");
        jdbc.update("DELETE FROM users WHERE id = ?", user);
        assertThat(count("SELECT count(*) FROM pending_transactions WHERE user_id = ?", user)).isZero();
    }

    private interface Call {
        MockHttpServletResponse run() throws Exception;
    }

    private static List<Integer> runAtOnce(int times, Call call) throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(times);
        CountDownLatch start = new CountDownLatch(1);
        try {
            List<Future<Integer>> answers = new ArrayList<>();
            for (int i = 0; i < times; i++) {
                answers.add(pool.submit(() -> {
                    start.await();
                    return call.run().getStatus();
                }));
            }
            start.countDown();
            List<Integer> statuses = new ArrayList<>();
            for (Future<Integer> answer : answers) {
                statuses.add(answer.get());
            }
            return statuses;
        } finally {
            pool.shutdown();
        }
    }
}
