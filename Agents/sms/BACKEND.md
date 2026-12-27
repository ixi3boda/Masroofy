# SMS model and the backend

How the SMS model (this folder) is connected to the backend, how the app uses it, how to update the model, and how
the app can read bank and wallet SMS automatically on Android (a Kotlin module).

```
Phone (SMS text)                      Backend (Spring)                         SMS model service (this folder)
 ── POST /api/v1/sms/parse ──────────▶ SmsService ── POST /v1/sms/parse ─────▶ FastAPI + sms_txn_model.joblib
    {sender, body}                     │  same SMS before? return that row        (loaded once, kept in memory)
                                       │  transaction → stored as pending ◀─── {is_transaction, type, amount, ...}
 ◀── 201 pending / 200 not stored ─────┘
 ── POST /api/v1/sms/pending/{id}/confirm ──▶ creates the transaction (source sms)
```

## 1. Running it

**With the whole stack:** from `Backend/`, run `docker compose up -d --build`. This starts `sms-model` from
`Agents/sms` with one worker, so the model is loaded once. The backend reaches it at `http://sms-model:8000`.
Its Swagger UI is only open on this machine, at http://localhost:8001/docs.

**Backend settings** (`Backend/src/main/resources/application.yml`, `masroofy.sms-model`):

| Setting | Default | What it does |
|---|---|---|
| `base-url` (`SMS_MODEL_URL`) | `http://localhost:8001` | where the SMS service is; compose sets `http://sms-model:8000` |
| `connect-timeout` | `2s` | |
| `read-timeout` | `10s` | one SMS takes about 6 ms, so this only trips when the service hangs |

The backend starts without the SMS service, because compose marks it `required: false`. In that case only the SMS
endpoints fail, with `503 SMS_MODEL_UNAVAILABLE`. When a kept-alive connection drops (the container restarted),
the backend retries once. A timeout is not retried.

## 2. The service's own API (called only by the backend)

| | |
|---|---|
| `GET /health` | `{"status":"ok","model_loaded":true,"model_loads":1,...}` (`model_loads` stays 1) |
| `POST /v1/sms/parse` | `{"sms": "<1-2000 characters>"}` → `is_transaction, type, amount, currency, fee, balance_after, merchant, channel, datetime, account_last4, confidence, reason` |

The backend reads this answer as `SmsPrediction` (`Backend/.../smsmodel/`). A new field from the model needs a
matching field there; a changed model with the same fields needs no backend change.

## 3. The backend API the app calls (`/api/v1/sms`, needs the user's token)

| Call | Result |
|---|---|
| `POST /parse` `{"sender": "CIB", "body": "<SMS text, up to 2000 characters>"}` | **201**: a transaction, stored as a pending transaction (`id`, `status: pending`). **200**: not a transaction (OTP, ad, declined, request, reminder…; `transaction: false`, not stored), **or** this exact SMS was sent before (that row, with its status) |
| `GET /pending?status=pending\|confirmed\|ignored\|all&limit=50` | the user's SMS transactions, newest first (limit 1–200) |
| `GET /pending/{id}` | one SMS transaction |
| `POST /pending/{id}/confirm` `{"categoryKey": "groceries"}` | **201**: creates the transaction (source `sms`). Every other field (type, account, amount + fee, title, date, time, note) is optional and defaults to what the model read. Confirming again → 200, same transaction. Confirming an ignored SMS → 409 |
| `POST /pending/{id}/ignore` | marks it ignored. Ignoring a confirmed SMS → 409 |

Details that matter to the app:
- **Duplicates are handled for you.** The backend keeps the SHA-256 of the trimmed SMS text for each user, so the
  same SMS sent twice (a retry, or the inbox imported again) returns the stored row and is never stored twice. The
  app can safely send everything it finds.
- **Account matching:** when the SMS's last 4 digits match exactly one of the user's open accounts, the answer
  carries that `account`.
- Money comes back as strings with two decimals (`"850.00"`). Fields the SMS does not contain are left out.

## 4. Updating the model

Run these inside the `python:3.12-slim` image, because the pinned library versions matter (see README):

```bash
python sms_model.py train sms_dataset.jsonl sms_txn_model.joblib     # 1. retrain
python export_mobile.py sms_txn_model.joblib sms_dataset.jsonl mobile/   # 2. phone export + parity file
python -m pytest -q                                                   # 3. tests (they fail if step 2 was skipped)
python evaluate.py sms_dataset.jsonl manifest.csv --jobs 8            # 4. accuracy (optional, ~20 min)
```

Then rebuild the container from `Backend/` with `docker compose up -d --build sms-model`. The backend needs no change.

## 5. Getting the SMS on the phone

| Platform | How | Automatic? |
|---|---|---|
| Android | the Kotlin module below (`RECEIVE_SMS` + `READ_SMS`) | yes, even when the app is closed |
| Android without permission, and iPhone | the user shares or pastes the SMS into the app | no |
| iPhone | a Shortcuts automation the user creates ("when a message from CIB arrives → open Masroofy with the text") | after the user sets it up |

iPhone gives apps no access to SMS. No library or model format changes that.

**Google Play:** `READ_SMS`/`RECEIVE_SMS` are only allowed for default SMS apps or an approved exception. Budget apps
fit the "SMS-based money management" exception, which you declare in Play Console (permissions declaration form,
with a video of the feature and the privacy policy) and which Google reviews case by case. Check the live
[policy](https://support.google.com/googleplay/android-developer/answer/10208820) before releasing. Keep share and
paste as the fallback if the declaration is refused or the user says no.

### The Kotlin module (Android)

Why a module of our own and not `react-native-get-sms-android` / `react-native-android-sms-listener`:
- both were last published in 2022 and were written for the old React Native architecture;
- the listener only works while the app is running, so SMS that arrive while the app is closed are missed;
- neither filters by sender, so every personal message would reach JavaScript.

The module below is about 150 lines. It is an [Expo local module](https://docs.expo.dev/modules/get-started/), so
it needs a development build (`npx expo run:android` or EAS), the same as the speech recognizer. It does not run
in Expo Go.

**What it does:**
1. A `BroadcastReceiver` gets every new SMS, **even when the app is closed**. It keeps only known bank and wallet
   senders and writes them to a small queue on the phone. Nothing leaves the phone here.
2. When the app opens or comes to the foreground, JavaScript reads the queue and sends each SMS to
   `POST /api/v1/sms/parse`. Only after the backend answers is the item removed. Without internet the items stay
   queued for next time.
3. Once, after the user gives permission, the module reads past SMS from the inbox (for example the last 90 days),
   using the same sender filter. The backend's duplicate check makes re-imports harmless.

Files (in the app, `frontend/modules/masroofy-sms/`):

```
expo-module.config.json
index.ts
android/build.gradle                       (generated by `npx create-expo-module --local`)
android/src/main/AndroidManifest.xml
android/src/main/java/expo/modules/masroofysms/SmsReceiver.kt
android/src/main/java/expo/modules/masroofysms/SmsQueue.kt
android/src/main/java/expo/modules/masroofysms/Senders.kt
android/src/main/java/expo/modules/masroofysms/MasroofySmsModule.kt
```

`expo-module.config.json`:

```json
{ "platforms": ["android"], "android": { "modules": ["expo.modules.masroofysms.MasroofySmsModule"] } }
```

`AndroidManifest.xml` holds the permissions and the receiver. Android merges it into the app's manifest, so no
config plugin is needed:

```xml
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
  <uses-permission android:name="android.permission.RECEIVE_SMS" />
  <uses-permission android:name="android.permission.READ_SMS" />
  <application>
    <!-- BROADCAST_SMS: only the system can deliver to this receiver -->
    <receiver android:name="expo.modules.masroofysms.SmsReceiver"
              android:exported="true"
              android:permission="android.permission.BROADCAST_SMS">
      <intent-filter>
        <action android:name="android.provider.Telephony.SMS_RECEIVED" />
      </intent-filter>
    </receiver>
  </application>
</manifest>
```

`SmsReceiver.kt`:

```kotlin
package expo.modules.masroofysms

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony

/** Runs for every incoming SMS, even when the app is closed. Keeps only bank and wallet senders. */
class SmsReceiver : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent) {
    if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return
    val parts = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return
    if (parts.isEmpty()) return
    val sender = parts[0].displayOriginatingAddress ?: return
    if (!Senders.isFinancial(sender)) return                         // personal SMS and OTP-only senders: ignored
    val body = parts.joinToString("") { it.displayMessageBody ?: "" } // a long SMS arrives in several parts
    SmsQueue.add(context, sender, body, parts[0].timestampMillis)
    MasroofySmsModule.instance?.emitNew()                           // the app is open: tell JavaScript now
  }
}
```

`Senders.kt`:

```kotlin
package expo.modules.masroofysms

/**
 * Sender IDs whose SMS are read. Keep this list from what real phones show (the names in the training dataset are
 * partly guessed). Compared without case, spaces, dashes or dots: "VF-Cash" = "vfcash".
 */
object Senders {
  private val known = setOf(
    "nbe", "bankalahly", "banquemisr", "bm", "cib", "qnb", "hsbc", "aaib", "banqueducaire", "alexbank",
    "emiratesnbd", "adib", "faisalbank", "arabbank", "creditagricole", "mashreq", "hdb", "suezcanalbank",
    "albaraka", "adcb", "fabmisr", "egbank", "nbk", "saib", "kfh", "aibank", "midbank", "egyptpost", "citibank",
    "vfcash", "vodafonecash", "orangecash", "etisalatcash", "ecash", "wepay", "instapay", "fawry", "myfawry",
    "valu", "telda", "mnthalan", "halan", "khazna", "sympl", "contact", "souhoola", "aman", "meeza",
  )

  private fun key(sender: String) = sender.lowercase().filter { it.isLetterOrDigit() }

  fun isFinancial(sender: String): Boolean = key(sender) in known
}
```

`SmsQueue.kt` stores the queue on the phone in the app's private storage, which survives restarts:

```kotlin
package expo.modules.masroofysms

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/** SMS waiting to be sent to the backend. Items are removed only after the backend answered. */
object SmsQueue {
  private const val PREFS = "masroofy_sms_queue"
  private const val KEY = "items"
  private const val MAX_ITEMS = 500

  @Synchronized
  fun add(context: Context, sender: String, body: String, receivedAt: Long) {
    val items = read(context)
    items.put(JSONObject().put("id", UUID.randomUUID().toString()).put("sender", sender)
      .put("body", body).put("receivedAt", receivedAt))
    while (items.length() > MAX_ITEMS) items.remove(0)               // oldest first
    write(context, items)
  }

  @Synchronized
  fun list(context: Context): List<Map<String, Any>> {
    val items = read(context)
    return (0 until items.length()).map { i ->
      val o = items.getJSONObject(i)
      mapOf("id" to o.getString("id"), "sender" to o.getString("sender"), "body" to o.getString("body"),
            "receivedAt" to o.getLong("receivedAt"))
    }
  }

  @Synchronized
  fun remove(context: Context, ids: List<String>) {
    val items = read(context); val keep = JSONArray()
    for (i in 0 until items.length()) if (items.getJSONObject(i).getString("id") !in ids) keep.put(items.get(i))
    write(context, keep)
  }

  private fun read(c: Context) = JSONArray(c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(KEY, "[]"))
  private fun write(c: Context, a: JSONArray) =
    c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY, a.toString()).apply()
}
```

`MasroofySmsModule.kt`:

```kotlin
package expo.modules.masroofysms

import android.Manifest
import android.content.pm.PackageManager
import android.provider.Telephony
import androidx.core.content.ContextCompat
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

class MasroofySmsModule : Module() {
  companion object { @Volatile var instance: MasroofySmsModule? = null }

  private val context get() = requireNotNull(appContext.reactContext)

  fun emitNew() = sendEvent("onNewSms", mapOf("count" to SmsQueue.list(context).size))

  override fun definition() = ModuleDefinition {
    Name("MasroofySms")
    Events("onNewSms")
    OnCreate { instance = this@MasroofySmsModule }
    OnDestroy { instance = null }

    Function("hasPermission") {
      listOf(Manifest.permission.READ_SMS, Manifest.permission.RECEIVE_SMS).all {
        ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
      }
    }

    // SMS caught by the receiver and not yet sent to the backend
    Function("pending") { SmsQueue.list(context) }
    Function("remove") { ids: List<String> -> SmsQueue.remove(context, ids) }

    // Past bank and wallet SMS received after sinceMillis (once, after permission is given)
    AsyncFunction("readInbox") { sinceMillis: Double ->
      val out = mutableListOf<Map<String, Any>>()
      context.contentResolver.query(
        Telephony.Sms.Inbox.CONTENT_URI,
        arrayOf(Telephony.Sms.ADDRESS, Telephony.Sms.BODY, Telephony.Sms.DATE),
        "${Telephony.Sms.DATE} > ?", arrayOf(sinceMillis.toLong().toString()),
        "${Telephony.Sms.DATE} DESC",
      )?.use { c ->
        while (c.moveToNext()) {
          val sender = c.getString(0) ?: continue
          if (!Senders.isFinancial(sender)) continue
          out += mapOf("sender" to sender, "body" to (c.getString(1) ?: ""), "receivedAt" to c.getLong(2))
        }
      }
      out
    }
  }
}
```

`index.ts`. The module is optional: Expo Go, iPhone and jest don't have it, and fall back to share and paste:

```ts
import { requireOptionalNativeModule, type EventSubscription } from 'expo-modules-core';

export type QueuedSms = { id: string; sender: string; body: string; receivedAt: number };
export type InboxSms = Omit<QueuedSms, 'id'>;

type Native = {
  hasPermission(): boolean;
  pending(): QueuedSms[];
  remove(ids: string[]): void;
  readInbox(sinceMillis: number): Promise<InboxSms[]>;
  addListener(event: 'onNewSms', cb: (e: { count: number }) => void): EventSubscription;
};

/** null where automatic SMS reading is not available. */
export const MasroofySms = requireOptionalNativeModule<Native>('MasroofySms');
```

The app side (`frontend`), in outline:

```ts
import { PermissionsAndroid } from 'react-native';

// 1. After the app's own explanation screen, ask Android (both SMS permissions in one prompt):
await PermissionsAndroid.requestMultiple([
  PermissionsAndroid.PERMISSIONS.READ_SMS, PermissionsAndroid.PERMISSIONS.RECEIVE_SMS]);

// 2. Once: import the last 90 days. The backend skips SMS it already has.
for (const s of await MasroofySms.readInbox(Date.now() - 90 * 864e5)) await api.post('/sms/parse', s);

// 3. On app start, on return to the foreground, and on 'onNewSms': send the queue
for (const s of MasroofySms.pending()) {
  try {
    await api.post('/sms/parse', { sender: s.sender, body: s.body });   // 201 stored / 200 not stored or duplicate
    MasroofySms.remove([s.id]);
  } catch { break; }                                                     // offline or 503: keep it, try later
}
// 4. Show GET /sms/pending: the user confirms (with a category) or ignores each one.
```

**Privacy:** the receiver drops every SMS that isn't from a known financial sender before storing anything. The
queue lives in the app's private storage, and the backend stores only the SMS it was sent, per user. Say this in the
explanation screen and in the privacy policy, because Google's review asks for it.

## 6. Next: offline with the phone model

`mobile/` already holds the model for the phone (float16, 2.9 MB + 1.6 MB, 0 answers changed; see README). Once
`sms_model.py`'s predict code is ported to TypeScript and passes `mobile/parity.jsonl`, the app can read each SMS
on the phone without internet. The backend would then need an endpoint that takes the fields the phone already read
(this does not exist yet; `POST /parse` takes the SMS text). The server model stays as the backup for older app
versions.
