# SMS backend (Spring Boot)

Reads an Egyptian bank or wallet SMS (Arabic, English or mixed) and returns the transaction in it.
This is model v3 from `sms_eval_final/`, ported to plain Java (package `com.example.sms`, no
Python needed at run time). It loads in about half a second at startup and takes a few milliseconds
per message.

| Path | Body | Returns |
|---|---|---|
| `POST /api/sms/parse` | `{"sms": "..."}` | one result |
| `POST /api/sms/parse/batch` | `{"messages": ["...", "..."]}` (up to 500) | a list of results |

An empty SMS, an empty list or an SMS over 5,000 characters gets a `400`.

    curl -X POST localhost:8080/api/sms/parse -H 'Content-Type: application/json' \
         -d '{"sms": "تم خصم 250.00 جنيه من حسابك ****4321 لدى CARREFOUR MAADI"}'

    {"is_transaction":true,"type":"debit","amount":250.0,"currency":"EGP","fee":null,
     "balance_after":null,"merchant":"CARREFOUR MAADI","channel":"card","datetime":null,
     "account_last4":"4321","confidence":0.947}

- `type`: `debit`, `credit`, `transfer_out`, `transfer_in`, `atm_withdrawal`, `bill_payment`, `other`
- `channel`: `card`, `instapay`, `wallet`, `bank_transfer`, `atm`, `other`, `unknown`
- `datetime`: `2026-08-10T15:49:00`, or just the date when the SMS has no time. It is `null` when the
  SMS has no full date (e.g. NBE's `يوم 04-17`); use the SMS arrival time then.
- Non-transactions (OTP, promos, declines, statements, balance notices) come back with
  `"is_transaction": false` and every other field `null`. `reason` appears only when a message
  looked like a transaction but had no amount.

## Retraining

The model is trained in Python and exported to `src/main/resources/sms/sms_model.json.gz`. After
changing `sms_eval_final/sms_model.py` or the data, run from `sms_eval_final/`:

    python3 sms_model.py train sms_dataset_2200.jsonl sms_txn_model.joblib
    python3 export_java.py sms_txn_model.joblib ../sms-backend/src/main/resources/sms/sms_model.json.gz
    python3 make_parity_fixture.py sms_txn_model.joblib sms_dataset_2200.jsonl \
            ../sms-backend/src/test/resources/sms/parity_fixture.tsv
    cd ../sms-backend && ./mvnw test

The Python side needs `scikit-learn==1.7.2`, `numpy`, `scipy` and `joblib`. `SmsParityTest` checks
that the Java code gives exactly the Python answer for all 2,200 messages. If you change a rule or a
feature in `sms_model.py`, make the same change in `SmsFeatures.java`, or that test fails.

## Run

    ./mvnw spring-boot:run            # development (Windows: mvnw.cmd spring-boot:run)
    ./mvnw package                    # runs the tests, builds target/sms-backend-1.0.0.jar
    java -jar target/sms-backend-1.0.0.jar

Needs Java 21. You don't need Maven installed: `mvnw` downloads it the first time. No database is needed.

## Android (Retrofit, Kotlin)

```kotlin
data class SmsRequest(val sms: String)
data class SmsResult(@SerializedName("is_transaction") val isTransaction: Boolean, val type: String?,
                     val amount: Double?, val currency: String?, val fee: Double?,
                     @SerializedName("balance_after") val balanceAfter: Double?, val merchant: String?,
                     val channel: String?, val datetime: String?,
                     @SerializedName("account_last4") val accountLast4: String?, val confidence: Double)

interface SmsApi {
    @POST("api/sms/parse") suspend fun parse(@Body body: SmsRequest): SmsResult
    @POST("api/sms/parse/batch") suspend fun parseBatch(@Body body: Map<String, List<String>>): List<SmsResult>
}

val api = Retrofit.Builder()
    .baseUrl("https://your-server.example.com/")   // emulator + local server: http://10.0.2.2:8080/
    .addConverterFactory(GsonConverterFactory.create())
    .build()
    .create(SmsApi::class.java)
```

Use HTTPS in production; Android blocks plain `http://` unless you allow it.
