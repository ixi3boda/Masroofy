package com.example.sms;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.core.env.Environment;
import org.springframework.web.server.ResponseStatusException;
import tools.jackson.databind.json.JsonMapper;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class SmsApiTest {
    @Autowired SmsController api;
    @Autowired JsonMapper json;
    @Autowired Environment env;

    HttpResponse<String> post(String path, String body) throws Exception {
        String url = "http://localhost:" + env.getProperty("local.server.port") + path;
        return HttpClient.newHttpClient().send(HttpRequest.newBuilder(URI.create(url))
                .header("Content-Type", "application/json; charset=utf-8")
                .POST(HttpRequest.BodyPublishers.ofString(body)).build(), HttpResponse.BodyHandlers.ofString());
    }

    @Test
    void overHttp() throws Exception {
        HttpResponse<String> r = post("/api/sms/parse",
                "{\"sms\": \"تم خصم 250.00 جنيه من حسابك ****4321 لدى CARREFOUR MAADI\"}");
        assertThat(r.statusCode()).isEqualTo(200);
        assertThat(r.body()).contains("\"is_transaction\":true", "\"amount\":250.0", "\"account_last4\":\"4321\"");
        assertThat(post("/api/sms/parse/batch", "{\"messages\": [\"تم سحب 500 جنيه\"]}").statusCode()).isEqualTo(200);
        assertThat(post("/api/sms/parse", "{\"sms\": \"\"}").statusCode()).isEqualTo(400);
    }

    @Test
    void readsACardPurchase() {
        SmsResult r = api.parse(new SmsController.ParseRequest(
                "تم خصم 195.15EGP من بطاقة الخصم المباشر رقم 1049 عند TOTALENERGIES 6OCT يوم 05/19 الساعه 16:10 المتاح 2.10"));
        assertThat(r.isTransaction()).isTrue();
        assertThat(r.type()).isEqualTo("debit");
        assertThat(r.amount()).isEqualTo(195.15);
        assertThat(r.currency()).isEqualTo("EGP");
        assertThat(r.balanceAfter()).isEqualTo(2.10);
        assertThat(r.merchant()).isEqualTo("TOTALENERGIES 6OCT");
        assertThat(r.channel()).isEqualTo("card");
        assertThat(r.accountLast4()).isEqualTo("1049");
    }

    @Test
    void rejectsAnOtp() {
        SmsResult r = api.parse(new SmsController.ParseRequest(
                "Your OTP is 482913. Do not share it with anyone. It expires in 5 minutes."));
        assertThat(r.isTransaction()).isFalse();
        assertThat(r.amount()).isNull();
    }

    @Test
    void jsonUsesThePythonFieldNames() {
        String out = json.writeValueAsString(api.parse(new SmsController.ParseRequest(
                "تم تحويل 121 جنيه لرقم 01517114061 مصاريف الخدمة 0 جنيه رصيد حسابك فى فودافون كاش الحالي 2826.80.")));
        assertThat(out).contains("\"is_transaction\":true", "\"balance_after\":2826.8", "\"account_last4\"",
                "\"confidence\"").doesNotContain("\"reason\"");
    }

    @Test
    void batchAndValidation() {
        assertThat(api.parseBatch(new SmsController.BatchRequest(List.of("تم سحب 500 جنيه", "مرحبا")))).hasSize(2);
        assertThatThrownBy(() -> api.parse(new SmsController.ParseRequest("  ")))
                .isInstanceOf(ResponseStatusException.class);
        assertThatThrownBy(() -> api.parseBatch(new SmsController.BatchRequest(List.of())))
                .isInstanceOf(ResponseStatusException.class);
    }
}
