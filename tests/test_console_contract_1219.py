"""Response shapes changed by the 2026-12-19 Console audit (docs + SDK contract)."""

from fotohub.models import UsageResponse


def test_usage_response_parses_the_real_payload_and_keeps_unknown_cost_as_none():
    payload = {
        "subscription": None,
        "keys": [],
        "period": {"from": "2026-11-19T00:00:00Z", "to": "2026-12-19T00:00:00Z", "complete": False},
        "totals": {
            "totalRequests": 3, "totalTokens": 0, "requestTokens": 0, "responseTokens": 0,
            "unmeasuredTokenEvents": 3, "currency": [], "costUsd": None, "costUsdEvents": 0,
            "credits": 0.0, "creditEvents": 0, "unknownCostEvents": 3,
        },
        "daily": [{"date": "2026-12-18", "requests": 3, "totalTokens": 0,
                   "costByCurrency": {}, "costUsd": None, "credits": 0.0, "unknownCostEvents": 3}],
        "topEndpoints": [], "topModels": [], "latestEvents": [],
    }
    usage = UsageResponse.model_validate(payload)
    assert usage.totals.costUsd is None
    assert usage.totals.unknownCostEvents == 3
    assert usage.period is not None and usage.period.complete is False
    assert usage.period.from_ == "2026-11-19T00:00:00Z"
    assert usage.daily[0].costUsd is None
    assert usage.daily[0].costByCurrency == {}  # extra fields survive


def test_usage_response_defaults_do_not_invent_a_zero_cost():
    assert UsageResponse().totals.costUsd is None
