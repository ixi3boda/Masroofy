package com.masroofy.backend.repository;

import static com.masroofy.backend.repository.JdbcTimestamps.fromDb;
import static com.masroofy.backend.repository.JdbcTimestamps.toDb;

import com.masroofy.backend.model.PendingTransaction;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Repository;

/** PENDING_TRANSACTION: SMS waiting for review. Every query is scoped to one user. */
@Repository
public class PendingTransactionRepository {

    private static final String SELECT_ROW = """
            SELECT p.id, p.user_id, p.sender, p.body, p.body_sha256, p.model_type, p.direction, p.amount, p.currency,
                   p.fee, p.balance_after, p.merchant, p.channel, p.sms_date, p.sms_time, p.account_last4,
                   p.confidence, p.account_id, a.name AS account_name, p.status, p.transaction_id, p.resolved_at,
                   p.created_at
            FROM pending_transactions p
            LEFT JOIN accounts a ON a.id = p.account_id
            """;

    private static final RowMapper<PendingTransaction> ROW_MAPPER = (rs, rowNum) -> new PendingTransaction(
            rs.getObject("id", UUID.class),
            rs.getObject("user_id", UUID.class),
            rs.getString("sender"),
            rs.getString("body"),
            rs.getString("body_sha256"),
            rs.getString("model_type"),
            rs.getString("direction"),
            rs.getBigDecimal("amount"),
            rs.getString("currency"),
            rs.getBigDecimal("fee"),
            rs.getBigDecimal("balance_after"),
            rs.getString("merchant"),
            rs.getString("channel"),
            rs.getObject("sms_date", LocalDate.class),
            rs.getObject("sms_time", LocalTime.class),
            rs.getString("account_last4"),
            rs.getDouble("confidence"),
            rs.getObject("account_id", UUID.class),
            rs.getString("account_name"),
            rs.getString("status"),
            rs.getObject("transaction_id", UUID.class),
            fromDb(rs, "resolved_at"),
            fromDb(rs, "created_at"));

    private final JdbcTemplate jdbcTemplate;

    public PendingTransactionRepository(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    /**
     * Stores a new pending row ({@code status}, {@code transactionId}, {@code resolvedAt} and {@code accountName} of
     * the argument are ignored).
     *
     * @throws org.springframework.dao.DuplicateKeyException when the user already sent this exact SMS
     */
    public void insert(PendingTransaction p) {
        jdbcTemplate.update("""
                INSERT INTO pending_transactions (id, user_id, sender, body, body_sha256, model_type, direction,
                                                  amount, currency, fee, balance_after, merchant, channel, sms_date,
                                                  sms_time, account_last4, confidence, account_id, status,
                                                  created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
                p.id(), p.userId(), p.sender(), p.body(), p.bodySha256(), p.modelType(), p.direction(), p.amount(),
                p.currency(), p.fee(), p.balanceAfter(), p.merchant(), p.channel(),
                p.smsDate(), p.smsTime(),
                p.accountLast4(), p.confidence(), p.accountId(), toDb(p.createdAt()), toDb(p.createdAt()));
    }

    public Optional<PendingTransaction> find(UUID userId, UUID id) {
        return jdbcTemplate.query(SELECT_ROW + "WHERE p.id = ? AND p.user_id = ?", ROW_MAPPER, id, userId)
                .stream().findFirst();
    }

    /** The row for this exact SMS text, whatever its status. */
    public Optional<PendingTransaction> findByBodyHash(UUID userId, String bodySha256) {
        return jdbcTemplate.query(SELECT_ROW + "WHERE p.user_id = ? AND p.body_sha256 = ?", ROW_MAPPER, userId,
                bodySha256).stream().findFirst();
    }

    /** The user's rows with this status ({@code null} = all), newest first. */
    public List<PendingTransaction> findByUser(UUID userId, String status, int limit) {
        if (status == null) {
            return jdbcTemplate.query(SELECT_ROW + "WHERE p.user_id = ? ORDER BY p.created_at DESC, p.id LIMIT ?",
                    ROW_MAPPER, userId, limit);
        }
        return jdbcTemplate.query(SELECT_ROW + "WHERE p.user_id = ? AND p.status = ? "
                + "ORDER BY p.created_at DESC, p.id LIMIT ?", ROW_MAPPER, userId, status, limit);
    }

    /** pending → confirmed. False when the row is not (or no longer) pending, e.g. ignored meanwhile. */
    public boolean markConfirmed(UUID userId, UUID id, UUID transactionId, Instant now) {
        return jdbcTemplate.update("""
                UPDATE pending_transactions
                SET status = 'confirmed', transaction_id = ?, resolved_at = ?, updated_at = ?
                WHERE id = ? AND user_id = ? AND status = 'pending'""",
                transactionId, toDb(now), toDb(now), id, userId) == 1;
    }

    /** pending → ignored. False when the row is not (or no longer) pending, e.g. confirmed meanwhile. */
    public boolean markIgnored(UUID userId, UUID id, Instant now) {
        return jdbcTemplate.update("""
                UPDATE pending_transactions
                SET status = 'ignored', resolved_at = ?, updated_at = ?
                WHERE id = ? AND user_id = ? AND status = 'pending'""",
                toDb(now), toDb(now), id, userId) == 1;
    }
}
