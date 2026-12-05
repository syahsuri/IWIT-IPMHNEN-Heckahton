from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.models.enums import SiteStatus
from app.services import site_check_service as sc
from app.services.url_normalizer import base_domain, url_relation

JUDOL_PAGE = """<!doctype html><html><head><title>SLOT GACOR Hari Ini - Link Alternatif Maxwin</title>
<meta name="description" content="Situs slot online deposit pulsa bonus new member 100%">
<script>var x = 1;</script><style>.a{}</style></head>
<body><h1>Daftar Slot Gacor</h1><p>RTP live, scatter, jackpot maxwin setiap hari.</p>
<a href="https://mirror-slot.net/daftar">Link alternatif</a>
<a href="/login">Login</a><a href="https://www.facebook.com/x">fb</a></body></html>"""


def make_client(routes: dict[str, httpx.Response | Exception]):
    def handler(request: httpx.Request) -> httpx.Response:
        key = str(request.url)
        outcome = routes.get(key)
        if outcome is None:
            raise httpx.ConnectError(f"no route for {key}", request=request)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


@pytest.fixture(autouse=True)
def public_dns(monkeypatch):
    monkeypatch.setattr(sc, "_resolve", lambda host: ["93.184.216.34"])


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(data_dir=tmp_path)


def html(body: str, status: int = 200, **headers) -> httpx.Response:
    return httpx.Response(status, headers={"content-type": "text/html; charset=utf-8", **headers}, text=body)


def test_live_gambling_page_is_parsed(settings):
    client = make_client({"https://slotgacor.id": html(JUDOL_PAGE)})
    snap = sc.check_site("slotgacor.id", settings, client)
    assert snap.status is SiteStatus.LIVE
    assert snap.http_status == 200
    assert snap.title == "SLOT GACOR Hari Ini - Link Alternatif Maxwin"
    assert "deposit pulsa" in snap.description
    assert "Daftar Slot Gacor" in snap.text_excerpt
    assert "var x" not in snap.text_excerpt  # scripts are not visible text
    assert snap.likely_category == "Judi Online"
    assert {"slot", "gacor", "maxwin"} <= set(snap.keyword_hits["Judi Online"])
    assert snap.outbound_domains == ["mirror-slot.net", "facebook.com"]  # platforms are filtered later, by discovery


def test_outbound_domains_skip_own_domain_and_keep_order(settings):
    page = '<a href="https://a.net">a</a><a href="https://sub.own.id/x">own</a><a href="//b.org/p">b</a><a href="mailto:x@y.z">m</a>'
    client = make_client({"https://own.id": html(page)})
    snap = sc.check_site("own.id", settings, client)
    assert snap.outbound_domains == ["a.net", "b.org"]


def test_redirect_to_other_domain_is_reported(settings):
    client = make_client(
        {
            "https://oldslot.id": httpx.Response(302, headers={"location": "https://newslot99.com/"}),
            "https://newslot99.com/": html(JUDOL_PAGE),
        }
    )
    snap = sc.check_site("oldslot.id", settings, client)
    assert snap.status is SiteStatus.REDIRECTED
    assert snap.final_url == "https://newslot99.com/"
    assert snap.redirect_chain == ["https://oldslot.id", "https://newslot99.com/"]
    assert "newslot99.com" in snap.note


def test_redirect_within_same_domain_stays_live(settings):
    client = make_client(
        {
            "https://toko.id": httpx.Response(301, headers={"location": "https://www.toko.id/home"}),
            "https://www.toko.id/home": html("<title>Toko</title>"),
        }
    )
    assert sc.check_site("toko.id", settings, client).status is SiteStatus.LIVE


def test_meta_refresh_is_followed_once(settings):
    client = make_client(
        {
            "https://hop.id": html('<meta http-equiv="refresh" content="0;url=https://landing-slot.com/">'),
            "https://landing-slot.com/": html(JUDOL_PAGE),
        }
    )
    snap = sc.check_site("hop.id", settings, client)
    assert snap.final_url == "https://landing-slot.com/"
    assert snap.status is SiteStatus.REDIRECTED


def test_isp_block_page_is_detected(settings):
    client = make_client(
        {
            "https://blocked.id": httpx.Response(302, headers={"location": "http://internetpositif.id/blocked"}),
            "http://internetpositif.id/blocked": html("<title>Internet Positif</title>Situs ini diblokir"),
        }
    )
    snap = sc.check_site("blocked.id", settings, client)
    assert snap.status is SiteStatus.BLOCKED


def test_parked_and_challenge_and_errors(settings):
    client = make_client(
        {
            "https://parked.id": html("<h1>This domain is for sale!</h1> Buy this domain"),
            "https://cf.id": html("<title>Just a moment...</title>", status=403, server="cloudflare"),
            "https://gone.id": html("Not found", status=404),
            "https://broken.id": html("oops", status=502),
        }
    )
    assert sc.check_site("parked.id", settings, client).status is SiteStatus.PARKED
    assert sc.check_site("cf.id", settings, client).status is SiteStatus.PROTECTED
    assert sc.check_site("gone.id", settings, client).status is SiteStatus.ERROR
    assert sc.check_site("broken.id", settings, client).status is SiteStatus.DOWN


def test_https_failure_falls_back_to_http(settings):
    client = make_client({"http://plain.id": html("<title>Plain</title>")})
    snap = sc.check_site("plain.id", settings, client)
    assert snap.status is SiteStatus.LIVE
    assert snap.requested_url == "http://plain.id"


def test_unreachable_site_is_down_with_reason(settings):
    snap = sc.check_site("nothing.id", settings, make_client({}))
    assert snap.status is SiteStatus.DOWN
    assert "ConnectError" in snap.error


def test_private_address_is_never_requested(settings, monkeypatch):
    monkeypatch.setattr(sc, "_resolve", lambda host: ["192.168.1.10"])
    calls = []
    client = httpx.Client(transport=httpx.MockTransport(lambda r: calls.append(r) or html("x")))
    snap = sc.check_site("intranet.id", settings, client)
    assert snap.status is SiteStatus.DOWN
    assert "non-public" in snap.error
    assert calls == []


def test_redirect_to_private_address_is_not_followed(settings, monkeypatch):
    monkeypatch.setattr(sc, "_resolve", lambda host: ["10.0.0.5"] if host == "evil-internal.id" else ["93.184.216.34"])
    client = make_client({"https://out.id": httpx.Response(302, headers={"location": "https://evil-internal.id/admin"})})
    snap = sc.check_site("out.id", settings, client)
    assert snap.status is SiteStatus.DOWN
    assert "non-public" in snap.error


def test_redirect_to_other_port_is_not_followed(settings):
    client = make_client({"https://p.id": httpx.Response(302, headers={"location": "https://p.id:8443/"})})
    snap = sc.check_site("p.id", settings, client)
    assert snap.status is SiteStatus.DOWN
    assert "port" in snap.error


def test_response_size_is_capped(settings):
    big = "<p>" + "a" * (sc.MAX_BYTES * 2) + "</p>"
    client = make_client({"https://big.id": html(big)})
    snap = sc.check_site("big.id", settings, client)
    assert snap.bytes_read <= sc.MAX_BYTES
    assert len(snap.text_excerpt) <= sc.EXCERPT_CHARS


def test_snapshot_round_trips_and_renders_text(settings):
    client = make_client({"https://slotgacor.id": html(JUDOL_PAGE)})
    snap = sc.check_site("slotgacor.id", settings, client)
    again = sc.SiteSnapshot.from_json(snap.to_json())
    assert again == snap
    text = snap.as_text()
    assert "Result:         Live" in text and "Keyword hits:" in text


def test_keyword_matching_uses_word_boundaries():
    assert sc.keyword_hits("tempat penginapan slotted")  == {}
    assert sc.keyword_hits("Main SLOT dan togel")["Judi Online"] == ["slot", "togel"]


def test_one_indicator_is_not_a_category():
    assert sc.keyword_hits("Login") == {}  # a login link is not phishing
    assert sc.keyword_hits("Login untuk klaim hadiah")["Phishing/Penipuan"] == ["klaim hadiah", "login", "hadiah"]


def test_body_signals_ignore_title_and_host_names(settings):
    page = html(
        "<title>Slot Gacor Maxwin</title><body>Selamat datang di slot-gacor-maxwin.com "
        "dan https://togel-rtp.net/daftar - toko sepatu</body>"
    )
    snap = sc.check_site("slot-gacor-maxwin.com", settings, make_client({"https://slot-gacor-maxwin.com": page}))
    assert snap.keyword_hits["Judi Online"]  # the title still shows in the overview
    assert snap.body_hits == {} and sc.signal_words(snap) == []
    snap = sc.check_site("slotgacor.id", settings, make_client({"https://slotgacor.id": html(JUDOL_PAGE)}))
    assert len(sc.signal_words(snap)) >= 5 and sc.signal_words(snap, "Unknown") == sc.signal_words(snap, "Judi Online")


@pytest.mark.parametrize(
    "body",
    [
        "This domain has expired. Renew it now.",
        "The domain is managed by Example Registrar",
        "Срок регистрации домена example.ru истёк",
        "Parked Domain name on Hostinger DNS system",
        "Future home of something quite cool.",
    ],
)
def test_expired_and_registrar_parking_pages_are_parked(settings, body):
    snap = sc.check_site("old.id", settings, make_client({"https://old.id": html(f"<body>{body}</body>")}))
    assert snap.status is SiteStatus.PARKED


def test_host_name_stripping_is_linear_on_huge_tokens():
    import time

    started = time.perf_counter()
    sc.strip_hostnames("a-" * 700_000 + "x" * 1_000_000)
    assert time.perf_counter() - started < 5


def test_base_domain_and_relations():
    assert base_domain("blog.tokobudi.id") == "tokobudi.id"
    assert base_domain("toko.co.id") == "toko.co.id"
    assert base_domain("x.toko.co.id") == "toko.co.id"
    assert base_domain("slot.blogspot.com") == "slot.blogspot.com"
    assert url_relation("a.id/x", "a.id/y") == "path_variant"
    assert url_relation("a.id", "a.id/promo") == "path_variant"
    assert url_relation("m.a.id", "a.id") == "subdomain_variant"
    assert url_relation("a.blogspot.com", "b.blogspot.com") is None
    assert url_relation("a.id", "b.id") is None
