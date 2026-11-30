"""Unit tests for the organizer's URL normalization rules and URL validation."""

import pytest

from app.services.url_normalizer import (
    MAX_URL_LENGTH,
    InvalidURLError,
    normalize_url,
    validate_url,
)


class TestOrganizerExamples:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("https://www.TokoBudi.id/", "tokobudi.id"),
            ("http://TOKOBUDI.id/?utm=ig#promo", "tokobudi.id"),
            ("tokobudi.id/produk", "tokobudi.id/produk"),
            ("tokobudi.id/Produk", "tokobudi.id/Produk"),
            ("blog.tokobudi.id", "blog.tokobudi.id"),
        ],
    )
    def test_matches_official_examples(self, raw, expected):
        assert normalize_url(raw).normalized == expected


class TestNormalizationRules:
    @pytest.mark.parametrize(
        "raw",
        ["http://tokobudi.id", "https://tokobudi.id", "HTTPS://tokobudi.id", "tokobudi.id", "//tokobudi.id"],
    )
    def test_scheme_is_ignored(self, raw):
        assert normalize_url(raw).normalized == "tokobudi.id"

    def test_www_prefix_removed_regardless_of_case(self):
        assert normalize_url("WWW.TokoBudi.ID").normalized == "tokobudi.id"

    @pytest.mark.parametrize(
        "raw", ["www2.tokobudi.id", "wwwtokobudi.id", "blog.www.tokobudi.id"]
    )
    def test_only_leading_www_label_is_removed(self, raw):
        assert normalize_url(raw).normalized == raw

    def test_host_lowercased_but_path_case_preserved(self):
        result = normalize_url("https://Toko.ID/Kategori/SepatuPria")
        assert result.normalized == "toko.id/Kategori/SepatuPria"

    def test_query_removed_path_kept(self):
        assert normalize_url("tokobudi.id/produk?id=1&ref=ig").normalized == "tokobudi.id/produk"

    def test_fragment_removed(self):
        assert normalize_url("tokobudi.id/produk#ulasan").normalized == "tokobudi.id/produk"

    def test_question_mark_inside_fragment_is_still_fragment(self):
        assert normalize_url("tokobudi.id/a#b?c").normalized == "tokobudi.id/a"

    def test_query_directly_after_host(self):
        assert normalize_url("http://tokobudi.id?x=1").normalized == "tokobudi.id"

    def test_trailing_slash_removed_from_path(self):
        assert normalize_url("tokobudi.id/produk/").normalized == "tokobudi.id/produk"

    def test_repeated_trailing_slashes_removed(self):
        assert normalize_url("tokobudi.id/produk//").normalized == "tokobudi.id/produk"

    def test_inner_path_is_not_rewritten(self):
        raw = "tokobudi.id//a/./b/../c"
        assert normalize_url(raw).normalized == raw

    def test_percent_encoding_preserved(self):
        raw = "tokobudi.id/a%20b/%7Euser"
        assert normalize_url(raw).normalized == raw

    def test_surrounding_whitespace_trimmed(self):
        assert normalize_url("  https://tokobudi.id/x \n").normalized == "tokobudi.id/x"

    def test_url_inside_query_does_not_confuse_scheme_detection(self):
        assert normalize_url("tokobudi.id/go?u=https://lain.id").normalized == "tokobudi.id/go"

    def test_punycode_host_accepted(self):
        assert normalize_url("https://xn--tok-xla.id").normalized == "xn--tok-xla.id"

    def test_result_exposes_parts(self):
        raw = "https://www.TokoBudi.id/Produk?x=1"
        result = normalize_url(raw)
        assert result.original == raw
        assert result.host == "tokobudi.id"
        assert result.path == "/Produk"
        assert result.normalized == "tokobudi.id/Produk"

    @pytest.mark.parametrize(
        "raw",
        ["https://www.TokoBudi.id/", "http://TOKOBUDI.id/Produk/?a=1#x", "blog.tokobudi.id/a/B/"],
    )
    def test_normalization_is_idempotent(self, raw):
        once = normalize_url(raw).normalized
        assert normalize_url(once).normalized == once


class TestValidation:
    @pytest.mark.parametrize(
        ("raw", "code"),
        [
            ("", "empty"),
            ("   ", "empty"),
            ("ftp://tokobudi.id", "unsupported_scheme"),
            ("file:///etc/passwd", "unsupported_scheme"),
            ("javascript:alert(1)", "unsupported_scheme"),
            ("mailto:admin@tokobudi.id", "unsupported_scheme"),
            ("http:tokobudi.id", "invalid_url"),
            ("https://tokobudi.id:8080/", "port_not_allowed"),
            ("https://tokobudi.id:443/", "port_not_allowed"),
            ("tokobudi.id:8080/produk", "port_not_allowed"),
            ("https://user:pass@tokobudi.id/", "credentials_not_allowed"),
            ("https://user@tokobudi.id/", "credentials_not_allowed"),
            ("http://192.168.1.10/", "ip_address_not_allowed"),
            ("8.8.8.8", "ip_address_not_allowed"),
            ("http://[2001:db8::1]/", "ip_address_not_allowed"),
            ("http://127.1/", "ip_address_not_allowed"),
            ("http://localhost/", "localhost_not_allowed"),
            ("localhost", "localhost_not_allowed"),
            ("http://admin.localhost/", "localhost_not_allowed"),
            ("https://", "missing_host"),
            ("https:///produk", "missing_host"),
            ("tokobudi", "invalid_host"),
            ("https://-tokobudi.id", "invalid_host"),
            ("https://toko..id", "invalid_host"),
            ("https://tokobudi.id.", "invalid_host"),
            ("https://tokö.id", "invalid_host"),
            ("https://tokobudi.123", "invalid_host"),
            ("toko budi.id", "invalid_characters"),
            ("https://tokobudi.id/a b", "invalid_characters"),
            ("https://tokobudi.id\\produk", "invalid_characters"),
        ],
    )
    def test_rejects_invalid_urls_with_specific_code(self, raw, code):
        with pytest.raises(InvalidURLError) as exc_info:
            normalize_url(raw)
        assert exc_info.value.code == code
        assert exc_info.value.message

    def test_max_length_is_300(self):
        assert MAX_URL_LENGTH == 300

    def test_url_of_exactly_max_length_is_accepted(self):
        base = "https://tokobudi.id/"
        url = base + "a" * (MAX_URL_LENGTH - len(base))
        assert len(url) == MAX_URL_LENGTH
        assert normalize_url(url).normalized.startswith("tokobudi.id/aaa")

    def test_url_longer_than_max_length_is_rejected(self):
        base = "https://tokobudi.id/"
        url = base + "a" * (MAX_URL_LENGTH - len(base) + 1)
        with pytest.raises(InvalidURLError) as exc_info:
            normalize_url(url)
        assert exc_info.value.code == "too_long"

    def test_length_is_measured_after_trimming_whitespace(self):
        base = "https://tokobudi.id/"
        url = "   " + base + "a" * (MAX_URL_LENGTH - len(base)) + "   "
        assert normalize_url(url).normalized.startswith("tokobudi.id/")

    def test_invalid_url_error_is_a_value_error(self):
        assert issubclass(InvalidURLError, ValueError)

    def test_validate_url_reports_failure_without_raising(self):
        result = validate_url("https://tokobudi.id:8080")
        assert result.valid is False
        assert result.error_code == "port_not_allowed"
        assert result.error_message
        assert result.normalized is None
        assert result.original == "https://tokobudi.id:8080"

    def test_validate_url_reports_success(self):
        result = validate_url("https://www.TokoBudi.id/")
        assert result.valid is True
        assert result.normalized == "tokobudi.id"
        assert result.domain == "tokobudi.id"
        assert result.error_code is None
