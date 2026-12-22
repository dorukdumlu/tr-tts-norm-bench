"""python -m pytest tests"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "asr"))
from manifest import claim  # noqa: E402
from probe_period import ORDINAL  # noqa: E402
from score_asr import heard_right, items, ordinal  # noqa: E402
from score_tts import clean, lenient  # noqa: E402

AMOUNT = ["iki bin dört yüz elli lira yetmiş beş kuruş"]


@pytest.mark.parametrize("n, word", [(1, "birinci"), (2, "ikinci"), (3, "üçüncü"), (4, "dördüncü"), (6, "altıncı"),
                                     (9, "dokuzuncu"), (12, "on ikinci"), (20, "yirminci"), (40, "kırkıncı")])
def test_ordinal(n, word):
    assert ordinal(n) == word


@pytest.mark.parametrize("text, readings, ok", [
    ("Toplam iki bin dört yüz elli lira yetmiş beş kuruş.", AMOUNT, True),
    ("Toplam iki yüz kırk beş bin yetmiş beş lira.", AMOUNT, False),
    ("Kodunuz 0718.", ["sıfır yedi bir sekiz"], True),          # digits read one by one
    ("Kodunuz 0718.", ["sıfır yedi yüz on sekiz"], True),       # zeros, then a number
    ("Kodunuz 0719.", ["sıfır yedi bir sekiz"], False),
    ("Tutar 2450 lira.", ["iki bin dört yüz elli lira"], True),
    ("Tutar 2540 lira.", ["iki bin dört yüz elli lira"], False),
    ("Yaklaşık 1,5 dakika.", ["bir virgül beş dakika"], True),
    ("Ayın 5'inde.", ["ayın beşinde"], True),
    ("Binanın 12. katında.", ["on ikinci katında"], True),
    ("Binanın 12. katında.", ["on iki katında"], False),        # an ordinal never passes as the cardinal
    ("Üçüncü taksit.", ["üç taksit"], False),
    ("Üç taksit.", ["üçüncü taksit"], False),
])
def test_heard_right(text, readings, ok):
    assert heard_right(text, readings) is ok


def test_every_accepted_reading_scores_right():
    assert [k for k, it in items.items() for r in it["spoken"] if not heard_right(r, it["spoken"])] == []


def test_lenient_drops_virgul_only():
    readings = ["otuz dört virgül yetmiş beş"]
    assert lenient("otuz dört yetmiş beş", readings) and not heard_right("otuz dört yetmiş beş", readings)
    assert not lenient("otuz dört yetmiş altı", readings)


@pytest.mark.parametrize("text", ["yüz T L", "yüz T.L.", "yüz te le"])
def test_spelled_tl(text):
    assert heard_right(clean(text), ["yüz lira"])


@pytest.mark.parametrize("text, found", [
    ("Kalan borcunuz bin iki yüz ellinci.", True), ("Kalan borcunuz bin iki yüz elli.", False),
    ("üç bin dört yüz seksen iki.", False), ("dördüncü", True), ("Şube kodunuz üç yüz on ikinci.", True)])
def test_period_probe_ordinal(text, found):
    assert bool(ORDINAL.search(text)) is found


def test_claim(tmp_path):
    out = str(tmp_path / "voice")
    claim(out, {"voice": "a", "norm": None}, {"x": "bir"})
    (tmp_path / "voice" / "x.wav").write_bytes(b"")
    claim(out, {"voice": "a", "norm": None}, {"x": "bir"})  # an interrupted run goes on
    with pytest.raises(SystemExit, match="other norm"):
        claim(out, {"voice": "a", "norm": "on"}, {"x": "bir"})
    with pytest.raises(SystemExit, match="other inputs"):
        claim(out, {"voice": "a", "norm": None}, {"x": "iki"})
    kept = json.loads((tmp_path / "voice" / "manifest.json").read_text(encoding="utf-8"))
    assert kept["settings"] == {"voice": "a", "norm": None}  # a refused run does not touch the record
    (tmp_path / "voice" / "manifest.json").unlink()
    with pytest.raises(SystemExit, match="no manifest"):
        claim(out, {"voice": "a", "norm": None}, {"x": "bir"})
