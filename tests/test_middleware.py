import pytest
from django.core.cache import cache
from django.http import HttpResponse

from markdown_middleware.middleware import MarkdownMiddleware, invalidate_cache

HTML_RESPONSE = "<html><head></head><body><h1>Hello</h1><p>World</p></body></html>"


def make_html_response(content=HTML_RESPONSE, status=200):
    return HttpResponse(content, content_type="text/html; charset=utf-8", status=status)


def make_middleware(response_factory=None):
    if response_factory is None:

        def response_factory(response):
            return make_html_response()

    return MarkdownMiddleware(response_factory)


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


class TestMarkdownMiddleware:
    def test_non_get_request_passes_through(self, rf):
        middleware = make_middleware()
        response = middleware(rf.post("/", HTTP_ACCEPT="text/markdown"))
        assert response["Content-Type"] == "text/html; charset=utf-8"

    def test_head_request_converted_like_get(self, rf):
        middleware = make_middleware()
        response = middleware(rf.head("/", HTTP_ACCEPT="text/markdown"))
        assert response.status_code == 200
        assert response["Content-Type"] == "text/markdown; charset=utf-8"
        assert "X-Markdown-Tokens" in response

    def test_head_and_get_responses_match(self, rf):
        middleware = make_middleware()
        get_response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        head_response = middleware(rf.head("/", HTTP_ACCEPT="text/markdown"))
        assert head_response["Content-Type"] == get_response["Content-Type"]
        assert head_response["Content-Length"] == get_response["Content-Length"]
        assert head_response["X-Markdown-Tokens"] == get_response["X-Markdown-Tokens"]

    def test_head_no_accept_header_passes_through(self, rf):
        middleware = make_middleware()
        response = middleware(rf.head("/"))
        assert response["Content-Type"] == "text/html; charset=utf-8"

    def test_head_anonymous_only_blocks_authenticated(self, rf):
        middleware = make_middleware()
        request = rf.head("/", HTTP_ACCEPT="text/markdown")
        request.user = type("User", (), {"is_authenticated": True})()
        response = middleware(request)
        assert response["Content-Type"] == "text/html; charset=utf-8"

    def test_head_request_uses_same_cache_entry_as_get(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_CACHE_TIMEOUT = 60
        call_count = 0

        def get_response(request):
            nonlocal call_count
            call_count += 1
            return make_html_response()

        middleware = MarkdownMiddleware(get_response)
        middleware(rf.get("/cached/", HTTP_ACCEPT="text/markdown"))
        middleware(rf.head("/cached/", HTTP_ACCEPT="text/markdown"))
        assert call_count == 1

    def test_vary_accept_set_when_converted(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        assert response["Vary"] == "Accept"

    def test_vary_accept_set_when_no_accept_header(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/"))
        assert response["Vary"] == "Accept"

    def test_vary_accept_set_when_unrelated_accept_header(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/", HTTP_ACCEPT="application/json"))
        assert response["Vary"] == "Accept"

    def test_vary_accept_set_when_authenticated_user_blocked(self, rf):
        middleware = make_middleware()
        request = rf.get("/", HTTP_ACCEPT="text/markdown")
        request.user = type("User", (), {"is_authenticated": True})()
        response = middleware(request)
        assert response["Vary"] == "Accept"

    def test_vary_accept_set_when_non_200_response(self, rf):
        middleware = MarkdownMiddleware(lambda r: HttpResponse("Not Found", status=404))
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        assert response["Vary"] == "Accept"

    def test_vary_accept_appended_to_existing_vary_header(self, rf):
        def get_response(request):
            response = make_html_response()
            response["Vary"] = "Cookie"
            return response

        middleware = MarkdownMiddleware(get_response)
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        assert response["Vary"] == "Cookie, Accept"

    def test_no_accept_header_passes_through(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/"))
        assert response["Content-Type"] == "text/html; charset=utf-8"
        assert response.content == HTML_RESPONSE.encode()

    def test_unrelated_accept_header_passes_through(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/", HTTP_ACCEPT="application/json"))
        assert response["Content-Type"] == "text/html; charset=utf-8"

    def test_non_200_response_passes_through(self, rf):
        middleware = MarkdownMiddleware(lambda r: HttpResponse("Not Found", status=404))
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        assert response.status_code == 404
        assert "X-Markdown-Tokens" not in response

    def test_non_html_content_type_passes_through(self, rf):
        middleware = MarkdownMiddleware(
            lambda r: HttpResponse('{"key": "value"}', content_type="application/json")
        )
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        assert response["Content-Type"] == "application/json"
        assert "X-Markdown-Tokens" not in response

    def test_html_converted_to_markdown(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        assert response.status_code == 200
        assert "text/markdown" in response["Content-Type"]
        content = response.content.decode("utf-8")
        assert "Hello" in content
        assert "World" in content

    def test_content_type_set_to_markdown(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        assert response["Content-Type"] == "text/markdown; charset=utf-8"

    def test_x_markdown_tokens_header_present(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        assert "X-Markdown-Tokens" in response
        assert int(response["X-Markdown-Tokens"]) >= 0

    def test_x_markdown_tokens_value_matches_content(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        markdown = response.content.decode("utf-8")
        expected = len(markdown) // 4
        assert int(response["X-Markdown-Tokens"]) == expected

    def test_content_length_updated(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        assert int(response["Content-Length"]) == len(response.content)

    def test_accept_header_with_multiple_types(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/", HTTP_ACCEPT="text/html, text/markdown, */*"))
        assert "text/markdown" in response["Content-Type"]

    def test_response_is_cached(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_CACHE_TIMEOUT = 60
        call_count = 0

        def get_response(request):
            nonlocal call_count
            call_count += 1
            return make_html_response()

        middleware = MarkdownMiddleware(get_response)
        middleware(rf.get("/cached/", HTTP_ACCEPT="text/markdown"))
        middleware(rf.get("/cached/", HTTP_ACCEPT="text/markdown"))
        assert call_count == 1

    def test_cached_response_returned(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_CACHE_TIMEOUT = 60
        middleware = make_middleware()
        first = middleware(rf.get("/cached/", HTTP_ACCEPT="text/markdown"))
        second = middleware(rf.get("/cached/", HTTP_ACCEPT="text/markdown"))
        assert first.content == second.content
        assert second["X-Markdown-Tokens"] == first["X-Markdown-Tokens"]

    def test_different_paths_cached_independently(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_CACHE_TIMEOUT = 60
        call_count = {"a": 0, "b": 0}

        def get_response(request):
            call_count[request.path.strip("/")] += 1
            return make_html_response(f"<p>{request.path}</p>")

        middleware = MarkdownMiddleware(get_response)
        middleware(rf.get("/a/", HTTP_ACCEPT="text/markdown"))
        middleware(rf.get("/b/", HTTP_ACCEPT="text/markdown"))
        middleware(rf.get("/a/", HTTP_ACCEPT="text/markdown"))
        assert call_count["a"] == 1
        assert call_count["b"] == 1

    def test_no_caching_without_setting(self, rf):
        call_count = 0

        def get_response(request):
            nonlocal call_count
            call_count += 1
            return make_html_response()

        middleware = MarkdownMiddleware(get_response)
        middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        assert call_count == 2

    def test_get_path_cache_key_is_deterministic(self, rf):
        middleware = make_middleware()
        assert middleware.get_path_cache_key(rf.get("/page/")) == middleware.get_path_cache_key(
            rf.get("/page/")
        )

    def test_get_path_cache_key_differs_by_path(self, rf):
        middleware = make_middleware()
        assert middleware.get_path_cache_key(rf.get("/a/")) != middleware.get_path_cache_key(
            rf.get("/b/")
        )

    def test_get_full_cache_key_always_returns_key(self, rf):
        middleware = make_middleware()
        assert middleware.get_full_cache_key(rf.get("/some/path/")) is not None

    def test_get_full_cache_key_differs_by_query_string(self, rf):
        middleware = make_middleware()
        key_foo = middleware.get_full_cache_key(rf.get("/page/", {"q": "foo"}))
        key_bar = middleware.get_full_cache_key(rf.get("/page/", {"q": "bar"}))
        assert key_foo != key_bar

    def test_get_full_cache_key_same_path_shares_token(self, rf):
        middleware = make_middleware()
        key_a = middleware.get_full_cache_key(rf.get("/page/"))
        key_b = middleware.get_full_cache_key(rf.get("/page/"))
        assert key_a == key_b

    def test_get_full_cache_key_changes_after_invalidation(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_CACHE_TIMEOUT = 60
        middleware = make_middleware()
        key_before = middleware.get_full_cache_key(rf.get("/page/"))
        invalidate_cache("/page/")
        key_after = middleware.get_full_cache_key(rf.get("/page/"))
        assert key_before != key_after

    def test_anonymous_only_default_allows_anonymous(self, rf):
        middleware = make_middleware()
        request = rf.get("/", HTTP_ACCEPT="text/markdown")
        request.user = type("User", (), {"is_authenticated": False})()
        response = middleware(request)
        assert "text/markdown" in response["Content-Type"]

    def test_anonymous_only_blocks_authenticated(self, rf):
        middleware = make_middleware()
        request = rf.get("/", HTTP_ACCEPT="text/markdown")
        request.user = type("User", (), {"is_authenticated": True})()
        response = middleware(request)
        assert response["Content-Type"] == "text/html; charset=utf-8"

    def test_anonymous_only_false_allows_authenticated(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_ANONYMOUS_ONLY = False
        middleware = make_middleware()
        request = rf.get("/", HTTP_ACCEPT="text/markdown")
        request.user = type("User", (), {"is_authenticated": True})()
        response = middleware(request)
        assert "text/markdown" in response["Content-Type"]

    def test_anonymous_only_false_allows_anonymous(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_ANONYMOUS_ONLY = False
        middleware = make_middleware()
        request = rf.get("/", HTTP_ACCEPT="text/markdown")
        request.user = type("User", (), {"is_authenticated": False})()
        response = middleware(request)
        assert "text/markdown" in response["Content-Type"]

    def test_invalidate_cache_removes_all_query_string_variants(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_CACHE_TIMEOUT = 60
        call_count = 0

        def get_response(request):
            nonlocal call_count
            call_count += 1
            return make_html_response()

        middleware = MarkdownMiddleware(get_response)
        middleware(rf.get("/page/", HTTP_ACCEPT="text/markdown"))
        middleware(rf.get("/page/", {"q": "one"}, HTTP_ACCEPT="text/markdown"))
        middleware(rf.get("/page/", {"q": "two"}, HTTP_ACCEPT="text/markdown"))
        assert call_count == 3

        invalidate_cache("/page/")

        middleware(rf.get("/page/", HTTP_ACCEPT="text/markdown"))
        middleware(rf.get("/page/", {"q": "one"}, HTTP_ACCEPT="text/markdown"))
        middleware(rf.get("/page/", {"q": "two"}, HTTP_ACCEPT="text/markdown"))
        assert call_count == 6

    def test_invalidate_cache_does_not_affect_other_paths(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_CACHE_TIMEOUT = 60
        call_count = {"a": 0, "b": 0}

        def get_response(request):
            key = request.path.strip("/")
            call_count[key] += 1
            return make_html_response(f"<p>{request.path}</p>")

        middleware = MarkdownMiddleware(get_response)
        middleware(rf.get("/a/", HTTP_ACCEPT="text/markdown"))
        middleware(rf.get("/b/", HTTP_ACCEPT="text/markdown"))

        invalidate_cache("/a/")

        middleware(rf.get("/a/", HTTP_ACCEPT="text/markdown"))
        middleware(rf.get("/b/", HTTP_ACCEPT="text/markdown"))
        assert call_count["a"] == 2
        assert call_count["b"] == 1

    def test_invalidate_cache_on_unknown_path_is_safe(self):
        # Should not raise even if the path was never cached
        invalidate_cache("/never/cached/")

    def test_convert_options_strip_inline_svg(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_CONVERT_OPTIONS = {"strip_tags": ["svg"]}
        html = (
            "<html><body>"
            "<p>Before</p>"
            '<svg xmlns="http://www.w3.org/2000/svg"><circle cx="50" cy="50" r="40"/></svg>'
            "<p>After</p>"
            "</body></html>"
        )
        middleware = MarkdownMiddleware(lambda r: make_html_response(html))
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        content = response.content.decode("utf-8")
        assert "Before" in content
        assert "After" in content
        assert "svg" not in content
        assert "circle" not in content
        assert "data:image/svg+xml" not in content

    def test_convert_options_exclude_inline_images_keeps_linked(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_CONVERT_OPTIONS = {
            "exclude_selectors": ['img[src^="data:"]']
        }
        html = (
            "<html><body>"
            '<img src="https://example.com/image.png" alt="linked"/>'
            '<img src="data:image/png;base64,abc123" alt="inline"/>'
            "</body></html>"
        )
        middleware = MarkdownMiddleware(lambda r: make_html_response(html))
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        content = response.content.decode("utf-8")
        assert "https://example.com/image.png" in content
        assert "data:image/png;base64" not in content

    def test_convert_options_default_preserves_existing_behaviour(self, rf):
        middleware = make_middleware()
        response = middleware(rf.get("/", HTTP_ACCEPT="text/markdown"))
        assert response.status_code == 200
        assert "text/markdown" in response["Content-Type"]

    def test_get_convert_options_defaults_to_setting(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_CONVERT_OPTIONS = {"strip_tags": ["svg"]}
        middleware = make_middleware()
        options = middleware.get_convert_options(rf.get("/"))
        assert options == {"strip_tags": ["svg"]}
        options["strip_tags"] = ["img"]
        assert settings.MARKDOWN_MIDDLEWARE_CONVERT_OPTIONS == {"strip_tags": ["svg"]}

    def test_get_convert_options_without_setting_is_empty(self, rf):
        middleware = make_middleware()
        assert middleware.get_convert_options(rf.get("/")) == {}

    def test_get_convert_options_override_per_request(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_CONVERT_OPTIONS = {"strip_tags": ["svg"]}
        settings.ALLOWED_HOSTS = ["strip-images.example.com", "other.example.com"]

        class PerHostMiddleware(MarkdownMiddleware):
            def get_convert_options(self, request):
                options = super().get_convert_options(request)
                if request.get_host() == "strip-images.example.com":
                    options["exclude_selectors"] = ["img"]
                return options

        html = (
            "<html><body>"
            '<img src="https://example.com/image.png" alt="linked"/>'
            '<svg xmlns="http://www.w3.org/2000/svg"><circle r="40"/></svg>'
            "</body></html>"
        )
        middleware = PerHostMiddleware(lambda r: make_html_response(html))

        response = middleware(
            rf.get("/", HTTP_ACCEPT="text/markdown", HTTP_HOST="strip-images.example.com")
        )
        content = response.content.decode("utf-8")
        assert "image.png" not in content
        assert "circle" not in content

        response = middleware(
            rf.get("/", HTTP_ACCEPT="text/markdown", HTTP_HOST="other.example.com")
        )
        content = response.content.decode("utf-8")
        assert "image.png" in content
        assert "circle" not in content

    def test_absolute_url_disabled_keeps_relative_links(self, rf):
        html = '<html><body><a href="/about/">About</a><img src="logo.png" alt="Logo"/></body></html>'
        middleware = MarkdownMiddleware(lambda r: make_html_response(html))
        response = middleware(rf.get("/blog/", HTTP_ACCEPT="text/markdown"))
        content = response.content.decode("utf-8")
        assert "](/about/)" in content
        assert "](logo.png)" in content

    def test_absolute_url_resolves_relative_links(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_ABSOLUTE_URL = True
        settings.ALLOWED_HOSTS = ["example.com"]
        html = '<html><body><a href="/about/">About</a><img src="logo.png" alt="Logo"/></body></html>'
        middleware = MarkdownMiddleware(lambda r: make_html_response(html))
        response = middleware(
            rf.get("/blog/", HTTP_ACCEPT="text/markdown", HTTP_HOST="example.com")
        )
        content = response.content.decode("utf-8")
        assert "](http://example.com/about/)" in content
        assert "](http://example.com/blog/logo.png)" in content

    def test_absolute_url_combined_with_convert_options(self, rf, settings):
        settings.MARKDOWN_MIDDLEWARE_ABSOLUTE_URL = True
        settings.MARKDOWN_MIDDLEWARE_CONVERT_OPTIONS = {"strip_tags": ["svg"]}
        middleware = make_middleware()
        options = middleware.get_convert_options(rf.get("/blog/?page=2"))
        assert options == {
            "strip_tags": ["svg"],
            "base_url": "http://testserver/blog/?page=2",
        }
        assert settings.MARKDOWN_MIDDLEWARE_CONVERT_OPTIONS == {"strip_tags": ["svg"]}
