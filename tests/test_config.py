import pytest

from fxr.config import Instrument, load_config, load_instruments


def test_risk_limits_match_spec():
    r = load_config("risk_limits")
    assert r["risk_per_trade_pct"] == 1.0
    assert r["max_total_open_risk_pct"] == 3.0
    assert r["max_single_currency_risk_pct"] == 2.0
    assert r["max_daily_loss_pct"] == 3.0
    assert r["one_position_per_instrument"] is True
    assert r["kill_switch_file"] == "KILL"


def test_entry_sessions():
    assert load_config("trading")["allowed_entry_sessions"] == ["london", "newyork"]


def test_usdjpy_pip_is_0_01():
    inst = load_instruments()["USDJPY"]
    assert isinstance(inst, Instrument)
    assert inst.pip_size == 0.01
    assert inst.base == "USD"
    assert inst.quote == "JPY"


def test_costs_marked_placeholder():
    assert load_config("costs")["source"] == "placeholder"


def test_account_currency_and_instruments():
    assert load_config("account")["currency"] == "GBP"
    insts = load_instruments()
    assert set(insts) == {"EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD"}
    for s, i in insts.items():
        assert i.lot_step == 1000 and i.min_units == 1000
        assert i.pip_size == (0.01 if i.quote == "JPY" else 0.0001)


def test_missing_config_raises():
    with pytest.raises(FileNotFoundError):
        load_config("nope")
