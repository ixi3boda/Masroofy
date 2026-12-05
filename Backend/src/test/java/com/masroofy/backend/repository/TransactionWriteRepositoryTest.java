package com.masroofy.backend.repository;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.masroofy.backend.model.Account;
import com.masroofy.backend.model.Category;
import com.masroofy.backend.model.NewTransaction;
import com.masroofy.backend.repository.TransactionRepository.TransactionRow;
import com.masroofy.backend.support.LedgerFixtures;
import com.masroofy.backend.support.PostgresTestSupport;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase;
import org.springframework.boot.test.autoconfigure.jdbc.JdbcTest;
import org.springframework.context.annotation.Import;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.JdbcTemplate;

/** Accounts, categories, transactions and the audit log on real PostgreSQL with migrations V1-V5. */
@JdbcTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@Import({AccountRepository.class, CategoryRepository.class, TransactionRepository.class, AuditLogRepository.class})
class TransactionWriteRepositoryTest extends PostgresTestSupport {

    private static final Instant NOW = Instant.parse("2026-11-20T10:00:00Z");
    private static final Instant CREATED = Instant.parse("2026-09-01T00:00:00Z");

    @Autowired
    private AccountRepository accounts;
    @Autowired
    private CategoryRepository categories;
    @Autowired
    private TransactionRepository transactions;
    @Autowired
    private AuditLogRepository auditLog;
    @Autowired
    private JdbcTemplate jdbc;

    private LedgerFixtures fx;
    private UUID user;
    private UUID cib;

    @BeforeEach
    void setUp() {
        fx = new LedgerFixtures(jdbc);
        user = fx.user("write-" + UUID.randomUUID() + "@example.com");
        cib = fx.account(user, "CIB Account", "bank", "EGP", "5000.00", CREATED);
    }

    private NewTransaction expense(UUID clientRequestId, UUID categoryId) {
        return new NewTransaction(UUID.randomUUID(), user, cib, categoryId, "expense", new BigDecimal("850.00"),
                "EGP", BigDecimal.ONE, NOW, "Carrefour", "Weekly groceries", "a".repeat(64), clientRequestId,
                NewTransaction.SOURCE_MANUAL, NOW);
    }

    // ---- Accounts --------------------------------------------------------------------------------------------------

    @Test
    void defaultCashIsCreatedOnceInTheUsersBaseCurrency() {
        assertThat(accounts.insertDefaultCash(UUID.randomUUID(), user, NOW)).isTrue();
        assertThat(accounts.insertDefaultCash(UUID.randomUUID(), user, NOW)).isFalse();

        List<Account> open = accounts.findOpenByUser(user);
        assertThat(open).extracting(Account::name).containsExactly("CIB Account", "Cash");
        assertThat(open.get(1).currency()).isEqualTo("EGP");
        assertThat(open.get(1).type()).isEqualTo("cash");
    }

    @Test
    void findOpenIgnoresArchivedAndOtherUsersAccounts() {
        UUID other = fx.user("other-" + UUID.randomUUID() + "@example.com");
        UUID otherAccount = fx.account(other, "Theirs", "cash", "EGP", "0", CREATED);
        UUID archived = fx.account(user, "Old card", "card", "EGP", "0", CREATED);
        jdbc.update("UPDATE accounts SET is_archived = TRUE WHERE id = ?", archived);

        assertThat(accounts.findOpen(user, cib)).isPresent();
        assertThat(accounts.findOpen(user, otherAccount)).isEmpty();
        assertThat(accounts.findOpen(user, archived)).isEmpty();
        assertThat(accounts.findOpenByUser(user)).extracting(Account::id).containsExactly(cib);
    }

    // ---- Categories ------------------------------------------------------------------------------------------------

    @Test
    void systemCategoriesComeInTheAppsOrder() {
        assertThat(categories.findVisible(user, "expense")).extracting(Category::key)
                .containsExactly("groceries", "transport", "bills", "rent", "dining", "health", "shopping", "other");
        assertThat(categories.findVisible(user, "income")).extracting(Category::key)
                .containsExactly("salary", "freelance", "investment", "gift", "refund", "otherIncome");
        assertThat(categories.findVisible(user, null)).hasSize(14);
    }

    @Test
    void categoriesByKeyAndIdSeeOnlySystemAndOwnVisibleOnes() {
        UUID other = fx.user("cat-" + UUID.randomUUID() + "@example.com");
        UUID theirs = UUID.randomUUID();
        jdbc.update("""
                INSERT INTO categories (id, user_id, name, kind, icon, is_hidden, created_at, updated_at)
                VALUES (?, ?, 'Pets', 'expense', 'pets', FALSE, now(), now())""", theirs, other);

        assertThat(categories.findVisibleByKey(user, "groceries")).map(Category::id).contains(LedgerFixtures.GROCERIES);
        assertThat(categories.findVisibleByKey(user, "pets")).isEmpty();
        assertThat(categories.findVisibleById(user, theirs)).isEmpty();
        assertThat(categories.findVisibleById(other, theirs)).isPresent();
    }

    // ---- Transactions ----------------------------------------------------------------------------------------------

    @Test
    void insertsAndReadsBackWithAccountAndCategoryNames() {
        NewTransaction tx = expense(UUID.randomUUID(), LedgerFixtures.GROCERIES);

        transactions.insert(tx);

        TransactionRow row = transactions.findVisible(user, tx.id()).orElseThrow();
        assertThat(row.type()).isEqualTo("expense");
        assertThat(row.amount()).isEqualByComparingTo("850.00");
        assertThat(row.occurredAt()).isEqualTo(NOW);
        assertThat(row.source()).isEqualTo("manual");
        assertThat(row.status()).isEqualTo("confirmed");
        assertThat(row.categoryKey()).isEqualTo("groceries");
        assertThat(row.accountName()).isEqualTo("CIB Account");
        assertThat(transactions.findByClientRequestId(user, tx.clientRequestId())).map(TransactionRow::id)
                .contains(tx.id());
    }

    @Test
    void anotherUserOrADeletedRowIsNotVisible() {
        NewTransaction tx = expense(UUID.randomUUID(), LedgerFixtures.GROCERIES);
        transactions.insert(tx);
        UUID other = fx.user("peek-" + UUID.randomUUID() + "@example.com");

        assertThat(transactions.findVisible(other, tx.id())).isEmpty();
        jdbc.update("UPDATE transactions SET is_deleted = TRUE WHERE id = ?", tx.id());
        assertThat(transactions.findVisible(user, tx.id())).isEmpty();
    }

    @Test
    void aClientRequestIdIsUniquePerUserOnly() {
        UUID requestId = UUID.randomUUID();
        transactions.insert(expense(requestId, LedgerFixtures.GROCERIES));

        // Another user may use the same id.
        UUID other = fx.user("same-id-" + UUID.randomUUID() + "@example.com");
        UUID otherAccount = fx.account(other, "Cash", "cash", "EGP", "0", CREATED);
        transactions.insert(new NewTransaction(UUID.randomUUID(), other, otherAccount, LedgerFixtures.GROCERIES,
                "expense", BigDecimal.TEN, "EGP", BigDecimal.ONE, NOW, "Kiosk", null, "b".repeat(64), requestId,
                NewTransaction.SOURCE_MANUAL, NOW));

        // The same user may not (last: a violation ends the test's database transaction).
        assertThatThrownBy(() -> transactions.insert(expense(requestId, LedgerFixtures.GROCERIES)))
                .isInstanceOf(DuplicateKeyException.class);
    }

    @Test
    void theDatabaseRefusesACategoryOfTheWrongKind() {
        assertThatThrownBy(() -> transactions.insert(expense(UUID.randomUUID(), LedgerFixtures.SALARY)))
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    // ---- Audit log -------------------------------------------------------------------------------------------------

    @Test
    void auditRowsKeepTheJson() {
        UUID entityId = UUID.randomUUID();

        auditLog.insert(UUID.randomUUID(), user, "transaction", entityId, "create", null,
                "{\"amount\":\"850.00\",\"type\":\"expense\"}", NOW);

        assertThat(jdbc.queryForObject("SELECT after ->> 'amount' FROM audit_log WHERE entity_id = ?", String.class,
                entityId)).isEqualTo("850.00");
    }

    @Test
    void aCreateAuditRowHasNoBefore() {
        assertThatThrownBy(() -> auditLog.insert(UUID.randomUUID(), user, "transaction", UUID.randomUUID(), "create",
                "{}", "{}", NOW)).isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    void aCreateAuditRowNeedsAfter() {
        assertThatThrownBy(() -> auditLog.insert(UUID.randomUUID(), user, "transaction", UUID.randomUUID(), "create",
                null, null, NOW)).isInstanceOf(DataIntegrityViolationException.class);
    }

    // ---- Listing (03-01) -------------------------------------------------------------------------------------------

    @Test
    void findPageListsOnlyTheUsersConfirmedIncomeAndExpenseNewestFirst() {
        Instant day = Instant.parse("2026-11-10T09:00:00Z");
        UUID groceries = fx.expense(user, cib, "850.00", day.plusSeconds(60), "Carrefour");
        UUID salary = fx.income(user, cib, "30000.00", day, "Employer");
        fx.tx(user, cib, LedgerFixtures.GROCERIES, "expense", "1.00", "EGP", "1", day, "Deleted", "confirmed", true);
        fx.tx(user, cib, LedgerFixtures.GROCERIES, "expense", "2.00", "EGP", "1", day, "Review", "pending_review",
                false);
        UUID cash = fx.account(user, "Cash", "cash", "EGP", "0", CREATED);
        fx.transfer(user, cib, cash, "100.00", "EGP", day);
        UUID other = fx.user("other-" + UUID.randomUUID() + "@example.com");
        fx.expense(other, fx.account(other, "Theirs", "cash", "EGP", "0", CREATED), "5.00", day, "Not yours");

        List<TransactionRow> page = transactions.findPage(user, null, null, null, null, 10);

        assertThat(page).extracting(TransactionRow::id).containsExactly(groceries, salary);
        assertThat(page.get(0).categoryKey()).isEqualTo("groceries");
        assertThat(page.get(0).accountName()).isEqualTo("CIB Account");
    }

    @Test
    void findPageFiltersByTypeAndAHalfOpenTimeRange() {
        Instant from = Instant.parse("2026-10-31T22:00:00Z");
        Instant until = Instant.parse("2026-11-30T22:00:00Z");
        UUID first = fx.expense(user, cib, "1.00", from, "First instant");
        fx.expense(user, cib, "2.00", from.minusMillis(1), "Day before");
        fx.expense(user, cib, "3.00", until, "Next month");
        UUID last = fx.expense(user, cib, "4.00", until.minusMillis(1), "Last instant");
        UUID income = fx.income(user, cib, "5.00", from.plusSeconds(3600), "Salary");

        assertThat(transactions.findPage(user, from, until, null, null, 10)).extracting(TransactionRow::id)
                .containsExactly(last, income, first);
        assertThat(transactions.findPage(user, from, until, "expense", null, 10)).extracting(TransactionRow::id)
                .containsExactly(last, first);
        assertThat(transactions.findPage(user, null, null, "income", null, 10)).extracting(TransactionRow::id)
                .containsExactly(income);
    }

    @Test
    void keysetPagesReturnEveryRowOnceEvenWhenTimesAreEqual() {
        Instant same = Instant.parse("2026-11-10T09:00:00Z");
        List<UUID> all = new java.util.ArrayList<>();
        for (int i = 0; i < 7; i++) {
            all.add(fx.expense(user, cib, (i + 1) + ".00", i < 5 ? same : same.minusSeconds(i), "Row " + i));
        }

        List<UUID> seen = new java.util.ArrayList<>();
        TransactionRepository.PageCursor after = null;
        List<TransactionRow> page;
        do {
            page = transactions.findPage(user, null, null, null, after, 2);
            page.forEach(row -> seen.add(row.id()));
            if (!page.isEmpty()) {
                TransactionRow lastRow = page.get(page.size() - 1);
                after = new TransactionRepository.PageCursor(lastRow.occurredAt(), lastRow.id());
            }
        } while (page.size() == 2);

        assertThat(seen).hasSize(7).containsExactlyInAnyOrderElementsOf(all).doesNotHaveDuplicates();
    }
}
