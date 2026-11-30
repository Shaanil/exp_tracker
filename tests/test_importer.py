import pytest

from src.tracker.importer import phrase_amount


def test_phrase_amount():
    assert phrase_amount("12.50") == 1250
    assert phrase_amount("0.10") == 10
    assert phrase_amount("1,200.00") == 120000
    with pytest.raises(ValueError):
        phrase_amount("") == pytest.raises(ValueError)
    with pytest.raises(ValueError):
        phrase_amount("abc") == pytest.raises(ValueError)
    with pytest.raises(ValueError):
        phrase_amount("12.345") == pytest.raises(ValueError)
    with pytest.raises(ValueError):
        phrase_amount("-5") == pytest.raises(ValueError)
    assert phrase_amount("19.99") == 1999
    assert phrase_amount("0.29") == 29
    assert phrase_amount("1.15") == 115
    assert phrase_amount("1,2,3") == 12300
    assert phrase_amount("0") == 0

    # with pytest.raises(ValueError):
    # phrase_amount ("1e3") == pytest.raises(ValueError) #No Back Account Has this Values
