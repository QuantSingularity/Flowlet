import logging

from src.security.log_masking import MaskingFilter, mask


def test_masks_personal_data_and_secrets():
    out = mask(
        "user=jane.doe@example.com Authorization: Bearer eyJabc.def.ghi key fl_live_abcdef123456 "
        "card 4111 1111 1111 1234 iban DE89370400440532013000 password=hunter2"
    )
    assert "jane.doe" not in out and "j***@example.com" in out
    assert "eyJabc" not in out and "Bearer [REDACTED]" in out
    assert "fl_live_[REDACTED]" in out
    assert "[CARD ****1234]" in out and "4111" not in out
    assert "DE8937" not in out
    assert "hunter2" not in out


def test_leaves_ids_and_amounts_alone():
    text = "payment pay_3f9c2b amount 2500.00 EUR wallet wal_abc risk 60"
    assert mask(text) == text


def test_filter_rewrites_records():
    rec = logging.LogRecord(
        "x",
        logging.INFO,
        __file__,
        1,
        "Created user email=%s",
        ("a.b@example.org",),
        None,
    )
    MaskingFilter().filter(rec)
    assert rec.getMessage() == "Created user email=a***@example.org"
