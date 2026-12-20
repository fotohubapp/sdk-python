"""1.14.2: `output` sends a generation to one of your S3-compatible buckets, and `delivery` comes back.

HTTP is mocked at the transport; nothing here reaches a server. The request shape mirrors
api-server's `output_routing._sanitise_request_output` (`bucket` = bucket id or alias,
`prefix` = path template) and the response shape mirrors `api_delivery.deliver`'s `delivery`.
"""

from __future__ import annotations

import asyncio
import time

import pytest

import fotohub
from fotohub import Delivery, OutputTarget

OUT = {"bucket": "acme", "prefix": "renders/{model}/{YYYY}-{MM}/{job_id}.{ext}"}
JID = "5b0c9a52-5d1e-4f3e-9f3a-70d0c0a1e0b1"
DELIVERY = {
    "kind": "console_bucket",
    "routed_by": "request",
    "destination_id": None,
    "bucket": "fh-cust-9a1f7c30-acme-prod",
    "region": "eu-central-1",
    "keys": [f"renders/seedream-5-0-260128/2026-12/{JID}.png"],
    "status": "pending",
}


@pytest.fixture()
def fast(monkeypatch):
    real = asyncio.sleep

    async def instant(_d, *a, **k):
        await real(0)

    monkeypatch.setattr(time, "sleep", lambda _d: None)
    monkeypatch.setattr(asyncio, "sleep", instant)


# (method name, positional args, extra kwargs, queued answers, path of the POST)
CASES = [
    ("generate_image", ("a red fox",), {}, [(200, {"images": ["u"]})], "/v1/ai/generate/image"),
    ("generate_ida_q", ("a red fox",), {},
     [(202, {"job_id": JID}), (200, {"status": "completed", "images": ["u"]})], "/v1/ai/generate/image"),
    ("generate_ida_q2", ("a red fox",), {"job_id": JID},
     [(202, {"job_id": JID}), (200, {"status": "completed", "images": ["u"]})], "/v1/ai/generate/image"),
    ("edit_image", ("https://x.test/a.png", "make it blue"), {}, [(200, {"images": ["u"]})],
     "/v1/ai/edit/image"),
    ("generate_video", ("a red fox",), {}, [(200, {"video_url": "u", "status": "completed"})],
     "/v1/ai/generate/video"),
    ("generate_seedance", ("a red fox",), {},
     [(202, {"job_id": JID}), (200, {"status": "completed", "video_url": "u"})], "/v1/ai/generate/video"),
    ("generate_music", ("calm piano",), {}, [(200, {"audio_url": "u"})], "/v1/ai/generate/music"),
    ("generate_sfx", ("door slam",), {}, [(200, {"audio_url": "u"})], "/v1/ai/generate/sfx"),
    ("generate_speech", ("Dzień dobry",), {}, [(200, {"audio_url": "u"})], "/v1/ai/generate/speech"),
    ("tryon", ("https://x.test/p.png",), {"garment_image_url": "https://x.test/g.png"},
     [(202, {"job_id": JID, "status": "processing"})], "/v1/ai/tryon"),
]


def _post_body(rec, path):
    for i, r in enumerate(rec.requests):
        if r.method == "POST" and r.url.path == path:
            return rec.body(i)
    raise AssertionError(f"no POST {path}")


@pytest.mark.parametrize("name,args,kwargs,answers,path", CASES, ids=[c[0] for c in CASES])
def test_output_is_sent_as_the_body_field(client, rec, fast, name, args, kwargs, answers, path):
    rec.queue(*answers)
    getattr(client, name)(*args, output=OUT, **kwargs)
    assert _post_body(rec, path)["output"] == OUT


@pytest.mark.parametrize("name,args,kwargs,answers,path", CASES, ids=[c[0] for c in CASES])
def test_no_output_means_no_field(client, rec, fast, name, args, kwargs, answers, path):
    rec.queue(*answers)
    getattr(client, name)(*args, **kwargs)
    assert "output" not in _post_body(rec, path)


@pytest.mark.parametrize("name,args,kwargs,answers,path", CASES, ids=[c[0] for c in CASES])
def test_async_client_sends_output_too(aclient, rec, fast, name, args, kwargs, answers, path):
    rec.queue(*answers)
    asyncio.run(getattr(aclient, name)(*args, output=OUT, **kwargs))
    assert _post_body(rec, path)["output"] == OUT


def test_a_bare_string_is_the_bucket(client, rec):
    rec.queue((200, {"images": ["u"]}))
    client.generate_image("a red fox", output="9a1f7c30-4b2e-4d81-9f65-c2e08d7a1b34")
    assert rec.body()["output"] == {"bucket": "9a1f7c30-4b2e-4d81-9f65-c2e08d7a1b34"}


def test_unset_optionals_are_not_sent_and_unknown_keys_pass_through(client, rec):
    rec.queue((200, {"images": ["u"]}))
    client.generate_image("a red fox", output={"bucket": " acme ", "prefix": None, "future": 1})
    assert rec.body()["output"] == {"bucket": "acme", "future": 1}


@pytest.mark.parametrize("bad", [{}, {"bucket": ""}, {"bucket": "   "}, {"prefix": "a/"}, {"bucket": 7},
                                 {"bucket": "acme", "prefix": 3}, "", 42])
def test_an_output_without_a_bucket_is_refused_before_any_request(client, rec, bad):
    # The API ignores an `output` it cannot use and stores the file in FOTOhub storage,
    # so a typo would otherwise cost a paid generation that never reaches the bucket.
    with pytest.raises(ValueError):
        client.generate_image("a red fox", output=bad)
    assert rec.requests == []


def test_delivery_block_is_returned_untouched_by_a_synchronous_route(client, rec):
    rec.queue((200, {"images": ["u"], "delivery": DELIVERY}))
    out = client.generate_image("a red fox", output=OUT)
    assert out["delivery"] == DELIVERY


def test_ida_q_result_carries_the_delivery_from_the_completing_poll(client, rec, fast):
    rec.queue((202, {"job_id": JID}), (200, {"status": "completed", "images": ["u"], "delivery": DELIVERY}))
    assert client.generate_ida_q("a red fox", output=OUT)["delivery"] == DELIVERY


def test_ida_q2_result_carries_the_delivery_from_the_completing_poll(client, rec, fast):
    rec.queue((202, {"job_id": JID}), (200, {"status": "completed", "images": ["u"], "delivery": DELIVERY}))
    assert client.generate_ida_q2("a red fox", job_id=JID, output=OUT)["delivery"] == DELIVERY


def test_ida_q_results_without_delivery_have_no_delivery_key(client, rec, fast):
    rec.queue((202, {"job_id": JID}), (200, {"status": "completed", "images": ["u"]}))
    assert "delivery" not in client.generate_ida_q("a red fox")


def test_video_poll_returns_a_failed_delivery_as_data_not_an_exception(client, rec, fast):
    failed = {**DELIVERY, "status": "failed", "error_code": "bucket_quota_exceeded",
              "refunded": True}
    rec.queue((200, {"job_id": JID, "status": "processing"}),
              (200, {"status": "completed", "video_url": "u", "delivery": failed}))
    out = client.generate_video("a red fox", model="wan-2-6", output=OUT)
    # The generation itself succeeded and the file is still at `video_url`.
    assert out["video_url"] == "u"
    assert out["delivery"]["status"] == "failed"
    assert out["delivery"]["error_code"] == "bucket_quota_exceeded"


def test_types_are_exported():
    target: OutputTarget = {"bucket": "acme", "prefix": "renders/{job_id}.{ext}"}
    d: Delivery = dict(DELIVERY)  # type: ignore[assignment]
    assert target["bucket"] == "acme" and d["status"] == "pending"
    assert "OutputTarget" in fotohub.__all__ and "Delivery" in fotohub.__all__


# ── contract-final shape (KONTRAKT 2026-12-20 §4): delivery id, attempts, GET /v1/deliveries/{id} ──

DID = "0b6f2d1e-7c1a-4e55-9d0c-3a8f1b2c4d5e"
RECORD = {**DELIVERY, "id": DID, "job_id": JID, "status": "failed", "error_code": "bucket_quota_exceeded",
          "error": "The bucket quota is full.", "refunded": True, "attempts": 1,
          "created_at": "2026-12-20T10:00:00Z", "updated_at": "2026-12-20T10:00:03Z",
          "result_urls": ["https://s1.fotohub.app/storage/v1/object/sign/api-generations/x.png?token=t"]}


def test_get_delivery_reads_the_final_status_and_unwraps_it(client, rec):
    rec.queue((200, {"delivery": RECORD}))
    d = client.get_delivery(DID)
    assert rec.last.method == "GET" and rec.last.url.path == f"/v1/deliveries/{DID}"
    assert d["status"] == "failed" and d["refunded"] is True and d["result_urls"]


def test_async_get_delivery(aclient, rec):
    rec.queue((200, {"delivery": RECORD}))
    d = asyncio.run(aclient.get_delivery(DID))
    assert rec.last.url.path == f"/v1/deliveries/{DID}" and d["id"] == DID


@pytest.mark.parametrize("bad", ["", "  ", "../keys"])
def test_get_delivery_refuses_a_bad_id_before_any_request(client, rec, bad):
    with pytest.raises(ValueError):
        client.get_delivery(bad)
    assert rec.requests == []


def test_delivery_record_type_is_exported():
    from fotohub import DeliveryRecord

    r: DeliveryRecord = dict(RECORD)  # type: ignore[assignment]
    assert r["attempts"] == 1 and "DeliveryRecord" in fotohub.__all__
