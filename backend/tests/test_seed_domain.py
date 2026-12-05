"""T1.3: seed domain = lowercase eTLD+1 from the bundled Public Suffix List (handbook 2.1)."""

from __future__ import annotations

import pytest

from app.services import psl
from app.services.url_normalizer import InvalidURLError, base_domain, same_seed, seed_domain


def test_bundled_list_is_available_offline():
    assert psl.available()
    assert psl.PSL_FILE.name == "public_suffix_list.dat"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://WWW.SlotGacor.id/daftar?ref=1#top", "slotgacor.id"),
        ("Toko.CO.ID", "toko.co.id"),
        ("a.b.toko.co.id", "toko.co.id"),
        ("situs.my.id", "situs.my.id"),
        ("promo.situs.my.id", "situs.my.id"),
        ("http://slot-gacor--camar4444.pages.dev/", "slot-gacor--camar4444.pages.dev"),
        ("amp.slot-gacor--camar4444.pages.dev", "slot-gacor--camar4444.pages.dev"),
        ("x.slot.blogspot.com", "slot.blogspot.com"),
        ("slotgacor.id:8443/path", "slotgacor.id"),
        ("https://slotgacor.id:443", "slotgacor.id"),
        ("m.slot88.com.br", "slot88.com.br"),
        ("mañana.com", "xn--maana-pta.com"),
        ("www.MAÑANA.com/x", "xn--maana-pta.com"),
        ("xn--maana-pta.com", "xn--maana-pta.com"),
        ("sub.example.unknowntld", "example.unknowntld"),
        ("slotgacor.id.", "slotgacor.id"),
    ],
)
def test_seed_domain(raw, expected):
    assert seed_domain(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "http://127.0.0.1/", "localhost", "user:pw@slot.id", "bad_host!", "http:///x"])
def test_seed_domain_rejects(raw):
    with pytest.raises(InvalidURLError):
        seed_domain(raw)


def test_wildcard_and_exception_rules():
    # PSL: "*.ck" and "!www.ck"
    assert psl.public_suffix("foo.bar.ck") == "bar.ck"
    assert psl.registrable_domain("a.foo.bar.ck") == "foo.bar.ck"
    assert psl.public_suffix("www.ck") == "ck"
    assert psl.registrable_domain("www.ck") == "www.ck"


def test_subdomains_of_one_seed_are_grouped():
    assert same_seed("m.slotgacor.id", "https://admin.slotgacor.id/x")
    assert not same_seed("a.pages.dev", "b.pages.dev")  # different owners
    assert not same_seed("slot.id", "http://127.0.0.1")
    assert base_domain("a.toko.co.id") == "toko.co.id"


def test_normalize_api_returns_the_seed_domain(client):
    body = client.post("/api/urls/normalize", json={"url": "https://promo.Toko.co.id/daftar"}).json()
    assert body["normalized"] == "promo.toko.co.id/daftar" and body["seed_domain"] == "toko.co.id"
    assert client.post("/api/urls/normalize", json={"url": "ftp://x.id"}).json()["seed_domain"] is None
