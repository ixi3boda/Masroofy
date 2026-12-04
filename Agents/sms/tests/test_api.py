"""SMS model service tests: run inside the service's Python (see README):  pytest -q"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sms_service import api
from sms_service.model_store import ModelStore

HERE = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def client():
    with TestClient(api.app) as c:          # runs the lifespan: the model is loaded here, once
        yield c


def test_health_reports_the_model_loaded_once(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["model_loaded"] is True
    assert body["model_loads"] == 1
    assert body["sklearn_version"] == "1.7.2"


def test_many_requests_never_reload_the_model(client):
    for _ in range(5):
        assert client.post("/v1/sms/parse", json={"sms": "CIB: Purchase of EGP 10.00 at X"}).status_code == 200
    assert client.get("/health").json()["model_loads"] == 1
    assert api.store.load_count == 1


def test_english_card_purchase(client):
    r = client.post("/v1/sms/parse", json={"sms": "SphinxCard: Purchase of EGP 38.32 at NADA JUICE BAR OBOUR using "
                                                  "card **9507 on 25 Sep 2026 07:58. Avail. limit EGP 9,079.09"})
    assert r.status_code == 200
    body = r.json()
    assert body["is_transaction"] is True
    assert body["type"] == "debit"
    assert body["amount"] == 38.32
    assert body["currency"] == "EGP"
    assert body["merchant"] == "NADA JUICE BAR OBOUR"
    assert body["channel"] == "card"
    assert body["datetime"] == "2026-09-25T07:58:00"
    assert body["account_last4"] == "9507"
    assert 0 < body["confidence"] <= 1


def test_arabic_instapay_transfer(client):
    sms = ("عزيزي العميل، تم خصم 1,028.31 جنيه من حسابكم ****3682 مقابل تحويل لحظي (IPN) إلى رامي البدري يوم "
           "10/08/26 الساعة 15:49. الرصيد المتاح 21,397.59 جنيه")
    body = client.post("/v1/sms/parse", json={"sms": sms}).json()
    assert body["is_transaction"] is True
    assert body["type"] == "transfer_out"
    assert body["amount"] == 1028.31
    assert body["balance_after"] == 21397.59
    assert body["merchant"] == "رامي البدري"
    assert body["channel"] == "instapay"
    assert body["account_last4"] == "3682"


def test_otp_is_not_a_transaction(client):
    body = client.post("/v1/sms/parse", json={
        "sms": "Your CIB verification code is 482915. Never share it with anyone."}).json()
    assert body["is_transaction"] is False
    for field in ("type", "amount", "merchant", "currency"):
        assert body[field] is None


@pytest.mark.parametrize("payload", [{}, {"sms": ""}, {"sms": "   "}, {"sms": "x" * 2001}, {"sms": 5}])
def test_invalid_requests_are_422(client, payload):
    assert client.post("/v1/sms/parse", json=payload).status_code == 422


def test_service_answers_the_same_as_the_model_on_the_dataset(client):
    """The HTTP layer must not change anything the model returns: compare 200 dataset messages."""
    model = api.store.load()
    rows = [json.loads(line) for line in (HERE / "sms_dataset_2200.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()][:200]
    for row in rows:
        expected = model.predict(row["sms"])
        got = client.post("/v1/sms/parse", json={"sms": row["sms"]}).json()
        for key in ("is_transaction", "type", "amount", "currency", "fee", "balance_after", "merchant", "channel",
                    "datetime", "account_last4"):
            assert got[key] == expected.get(key), (row["id"], key)
        assert got["confidence"] == expected["_confidence"]


def test_store_loads_once_even_when_asked_twice(tmp_path):
    store = ModelStore()
    first = store.load()
    assert store.load() is first
    assert store.load_count == 1


def test_missing_model_file_fails_loudly(tmp_path):
    with pytest.raises(FileNotFoundError):
        ModelStore(tmp_path / "missing.joblib").load()


def test_predict_before_load_is_an_error():
    with pytest.raises(RuntimeError):
        ModelStore().predict("anything")
