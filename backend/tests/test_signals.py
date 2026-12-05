"""T1.5: passive signal extractors on fixture HTML; public lookups through mocked transports only."""

from __future__ import annotations

import base64

import httpx
import pytest

from app.config import Settings
from app.services import discovery_service, raw_archive, signals_service as sig, site_check_service as sc
from app.services.mmh3_pure import favicon_hash, murmur3_32

SHA = "a" * 64
SRC = f"raw:{SHA}"

PAGE = """<!doctype html><html><head><title>MAXWIN88 Link Alternatif</title>
<meta name="generator" content="WordPress 6.4.2">
<link rel="icon" href="/static/fav.png">
<script async src="https://www.googletagmanager.com/gtag/js?id=G-ABC123XYZ9"></script>
<script>gtag('config', 'G-ABC123XYZ9'); (function(w,d,s,l,i){})(window,document,'script','dataLayer','GTM-K9J8H7');</script>
<script>fbq('init', '1234567890123'); ttq.load('CABCDEFGHIJ1234567');</script>
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-1234567890123456"></script>
<script src="/wp-content/themes/slot/app.js"></script><script src="https://cdn.slotassets.net/x.js"></script>
</head><body>
<h2>Link Alternatif MAXWIN88</h2>
<a href="https://maxwin88a.com/">Mirror 1</a> <a href="https://maxwin88b.net/">Mirror 2</a>
<a href="https://wa.me/6281234567890">WA</a> <a href="https://t.me/maxwin88cs">Telegram</a>
<a href="/syarat-ketentuan">Syarat</a> <a href="https://facebook.com/x">fb</a>
<a href="https://daftar.example-aff.com/?ref=AGEN77" rel="sponsored nofollow">Daftar</a>
<table><tr><td>BCA</td><td>1234567890</td><td>a.n. Budi Santoso</td></tr></table>
<p>Deposit DANA 0812-3456-7890 a.n. Siti Aminah</p>
<p>Scan QRIS NMID: ID1020304050607</p>
<p>Virtual Account: 3901 081234567890</p>
<p>Licensed by PAGCOR. Certified RNG. 18+</p>
<a href="https://play.google.com/store/apps/details?id=com.maxwin.slot88">Play</a>
<a href="/download/maxwin88.apk">APK</a>
</body></html>"""

HEADERS = {"server": "cloudflare", "cf-ray": "8abc-SIN", "set-cookie": "laravel_session=x; XSRF-TOKEN=y"}


def page() -> dict:
    return sig.extract_page(PAGE, HEADERS, "https://maxwin88.com/", SHA, ["https://old-maxwin.com", "https://maxwin88.com/"])


def _kinds(items: list[dict]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for item in items:
        out.setdefault(item["kind"], []).append(item["value"])
    return out


def _assert_quotes_verbatim(items: list[dict]) -> None:
    for item in items:
        if item["quote"]:
            assert PAGE[item["offset"] : item["offset"] + len(item["quote"])] == item["quote"], item


def test_trackers_and_ads():
    p = page()
    trackers = _kinds(p["trackers"])
    assert trackers["ga4"] == ["G-ABC123XYZ9"]
    assert trackers["gtm"] == ["GTM-K9J8H7"]
    assert trackers["adsense"] == ["ca-pub-1234567890123456"]
    assert trackers["meta_pixel"] == ["1234567890123"]
    assert trackers["tiktok_pixel"] == ["CABCDEFGHIJ1234567"]
    assert trackers["affiliate_param"] == ["ref=AGEN77"]
    assert trackers["sponsored_link"] == ["rel=sponsored"]
    assert {a["kind"] for a in p["ads"]} == {"google_adsense"}
    _assert_quotes_verbatim(p["trackers"] + p["ads"])
    assert all(t["source"] == SRC for t in p["trackers"])


def test_payments_with_owner_names_and_va_phone_warning():
    p = page()
    payments = {item["kind"]: item for item in p["payments"]}
    assert payments["bank_account"]["value"] == "BCA 1234567890 a.n. Budi Santoso"
    assert payments["ewallet"]["extra"] == {"wallet": "DANA", "number": "081234567890", "owner": "Siti Aminah"}
    assert payments["qris_nmid"]["value"] == "ID1020304050607"
    assert payments["virtual_account"]["value"] == "3901081234567890"
    assert "phone number" in payments["virtual_account"]["note"]
    assert len(p["warnings"]) == 1 and "3901" in p["warnings"][0]
    _assert_quotes_verbatim(p["payments"])


def test_va_without_phone_has_no_warning():
    payments, warnings = sig.extract_payments("Transfer ke Virtual Account 8808 1234 5678 9012", SRC)
    assert payments[0].kind == "virtual_account" and payments[0].value == "8808123456789012"
    assert warnings == [] and payments[0].note == ""


def test_legal_contacts_apps_link_alt_fingerprint():
    p = page()
    assert {s["value"] for s in p["legal"]} >= {"PAGCOR", "Certified RNG", "18+", "licence claim"}
    contacts = _kinds(p["contacts"])
    assert contacts["whatsapp"] == ["6281234567890"] and contacts["telegram"] == ["maxwin88cs"]
    assert "terms" in contacts
    apps = _kinds(p["apps"])
    assert apps["play_store"] == ["com.maxwin.slot88"]
    assert apps["apk_link"] == ["https://maxwin88.com/download/maxwin88.apk"]
    alt = p["link_alt"]
    assert alt["detected"] and alt["wording"]
    assert {"maxwin88a.com", "maxwin88b.net"} <= set(alt["mirror_domains"])
    assert "facebook.com" not in alt["mirror_domains"]  # platforms are not mirrors
    fp = p["fingerprint"]
    assert fp["cdn"] == ["Cloudflare"] and fp["generator"] == "WordPress 6.4.2"
    assert {"WordPress", "Laravel"} <= set(fp["frameworks"])
    assert "cdn.slotassets.net" in fp["script_hosts"]
    assert p["icon_hrefs"] == ["/static/fav.png"]
    _assert_quotes_verbatim(p["legal"] + p["contacts"] + p["apps"])


def test_link_alt_needs_two_mirror_domains():
    one = sig.extract_link_alt("Link alternatif", [("https://a-mirror.com/", "")], "https://site.com/", SRC)
    assert one["wording"] and not one["detected"]
    two = sig.extract_link_alt("no wording", [("https://a.com/", ""), ("https://b.com/", "")], "https://site.com/", SRC)
    assert not two["detected"]


def test_item_hints_are_only_hints():
    codes = {h["code"] for h in sig.item_hints(page(), {"favicon": {"mmh3": 123}})}
    assert {"EVID_FINGERPRINT", "LINK_ALT", "ADS_NETWORK", "ADS_AUDIT", "ADS_STORE", "LEGAL_CLAIM", "PAY_BANK",
            "PAY_EWALLET", "PAY_QRIS", "KLASTER_SIG1"} <= codes
    assert "PAY_VA" not in codes  # the VA looks like prefix + phone: never hinted
    assert not any(c.startswith("DEEP_") for c in codes)


def test_mmh3_matches_reference_vectors():
    assert murmur3_32("foo") == -156908512
    assert murmur3_32("hello") == 613153351
    assert murmur3_32("") == 0
    assert murmur3_32("The quick brown fox jumps over the lazy dog", signed=False) == 0x2E4FF723
    icon = bytes(range(256)) * 3
    assert favicon_hash(icon) == murmur3_32(base64.encodebytes(icon))


# ------------------------------------------------------------- lookups (mocked)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(data_dir=tmp_path)


def test_public_lookups_with_mocked_services(settings, monkeypatch):
    monkeypatch.setattr(sc, "_resolve", lambda host: ["93.184.216.34"])
    icon = b"\x89PNG\r\n\x1a\nfake-icon-bytes"
    requested: list[str] = []

    def site(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        if request.url.path == "/static/fav.png":
            return httpx.Response(200, headers={"content-type": "image/png"}, content=icon)
        return httpx.Response(200, headers={"content-type": "text/html", **HEADERS}, text=PAGE)

    def public(request: httpx.Request) -> httpx.Response:
        if request.url.host == "dns.google":
            rtype = request.url.params["type"]
            answers = {"A": [{"data": "104.21.1.1"}], "NS": [{"data": "ada.ns.cloudflare.com."}, {"data": "bob.ns.cloudflare.com."}]}
            return httpx.Response(200, json={"Status": 0, "Answer": answers.get(rtype, [])})
        if request.url.host == "rdap.org":
            return httpx.Response(200, json={
                "status": ["client transfer prohibited"],
                "events": [{"eventAction": "registration", "eventDate": "2026-11-01T00:00:00Z"}],
                "nameservers": [{"ldhName": "ADA.NS.CLOUDFLARE.COM"}],
                "entities": [{"roles": ["registrar"], "vcardArray": ["vcard", [["fn", {}, "text", "Example Registrar"]]],
                              "publicIds": [{"type": "IANA Registrar ID", "identifier": "9999"}],
                              "entities": [{"roles": ["abuse"], "vcardArray": ["vcard", [["email", {}, "text", "abuse@registrar.example"]]]}]}],
            })
        raise AssertionError(f"unexpected {request.url}")

    def crt(request: httpx.Request) -> httpx.Response:
        assert request.url.params["q"] == "maxwin88.com"
        return httpx.Response(200, json=[
            {"id": 1, "name_value": "maxwin88.com\n*.maxwin88.com\nmaxwin88a.com", "issuer_name": "C=US, O=Let's Encrypt"},
            {"id": 2, "name_value": "maxwin88.com\nslot-other.net"},
        ])

    monkeypatch.setattr(sc, "http_client", lambda s: httpx.Client(transport=httpx.MockTransport(site), follow_redirects=False))
    monkeypatch.setattr(sig, "doh_client", lambda s: httpx.Client(transport=httpx.MockTransport(public)))
    monkeypatch.setattr(discovery_service, "ct_client", lambda s: httpx.Client(transport=httpx.MockTransport(crt)))

    snap = sc.check_site("maxwin88.com", settings, sc.http_client(settings))
    data = sig.collect(settings, "c1", "www.maxwin88.com", snap)
    assert data["seed_domain"] == "maxwin88.com" and data["errors"] == {}
    assert data["favicon"]["url"] == "https://maxwin88.com/static/fav.png"
    assert data["favicon"]["mmh3"] == favicon_hash(icon) and data["favicon"]["shodan_query"].startswith("http.favicon.hash:")
    assert data["dns"]["A"] == ["104.21.1.1"] and data["dns"]["NS"] == ["ada.ns.cloudflare.com", "bob.ns.cloudflare.com"]
    assert data["rdap"]["registrar"] == "Example Registrar" and data["rdap"]["abuse_email"] == "abuse@registrar.example"
    assert data["rdap"]["events"]["registration"] == "2026-11-01T00:00:00Z"
    assert data["certs"]["co_domains"] == {"maxwin88a.com": ["1"], "slot-other.net": ["2"]}
    assert sig.load(settings, "c1")["page"]["raw_sha256"] == snap.raw_sha256
    # the site itself was contacted only for the front page and the icon it references
    assert requested == ["https://maxwin88.com", "https://maxwin88.com/static/fav.png"]
    # every page quote passes the organizers' quote test against the archive
    for item in data["page"]["payments"] + data["page"]["trackers"]:
        assert raw_archive.check_quote(settings, snap.raw_sha256, item["quote"]).ok


def test_lookup_failures_are_reported_not_raised(settings, monkeypatch):
    monkeypatch.setattr(sc, "_resolve", lambda host: ["93.184.216.34"])
    monkeypatch.setattr(sc, "http_client", lambda s: httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, headers={"content-type": "text/html"}, text="<p>slot gacor</p>")), follow_redirects=False))

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    monkeypatch.setattr(sig, "doh_client", lambda s: httpx.Client(transport=httpx.MockTransport(down)))
    snap = sc.check_site("slot.id", settings, sc.http_client(settings))
    data = sig.collect(settings, "c2", "slot.id", snap, favicon=False, certs=False)
    assert set(data["errors"]) == {"dns", "rdap"} and "favicon" not in data


def test_collect_needs_an_archived_check(settings):
    from app.services.errors import BusinessRuleError

    with pytest.raises(BusinessRuleError):
        sig.collect(settings, "c3", "slot.id", None)


def test_signals_api(client, monkeypatch):
    monkeypatch.setattr(sc, "_resolve", lambda host: ["93.184.216.34"])
    monkeypatch.setattr(sc, "http_client", lambda s: httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE)), follow_redirects=False))
    candidate = client.post("/api/candidates", json={"original_url": "maxwin88.com", "category": "Judi Online"}).json()
    assert client.get(f"/api/candidates/{candidate['id']}/signals").status_code == 404
    assert client.post(f"/api/candidates/{candidate['id']}/signals", json={}).status_code in (400, 409, 422)
    client.post(f"/api/candidates/{candidate['id']}/site-check")
    body = {"favicon": False, "dns": False, "rdap": False, "certs": False}
    data = client.post(f"/api/candidates/{candidate['id']}/signals", json=body).json()
    assert {h["code"] for h in data["item_hints"]} >= {"LINK_ALT", "PAY_BANK"}
    assert client.get(f"/api/candidates/{candidate['id']}/signals").json()["page"]["link_alt"]["detected"] is True
