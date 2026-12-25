Changelog
=========

Unreleased
----------

* Add ``MarkdownMiddleware.get_convert_options(request)`` hook, so subclasses
  can vary the conversion options per request (e.g. per site). The default
  returns a copy of ``MARKDOWN_MIDDLEWARE_CONVERT_OPTIONS``.
* Add ``MARKDOWN_MIDDLEWARE_ABSOLUTE_URL`` setting (default ``False``) to
  resolve relative links and image sources against the request's absolute URL.
* Require ``html-to-markdown>=4.1.1``.


0.3.1 - 2026-09-04
------------------

* Fix ``HEAD`` requests bypassing Markdown conversion, so they no longer
  return a different ``Content-Type`` than the equivalent ``GET`` request.
* Add ``Vary: Accept`` to responses handled by the middleware, since the
  chosen representation depends on the ``Accept`` request header.


0.3.0 - 2026-08-06
------------------

* Fix issue with conversion options in html-to-markdown library.


0.2.0 - 2026-05-07
------------------

* Added ``MARKDOWN_MIDDLEWARE_CONVERT_OPTIONS`` setting to pass conversion options
  directly to ``html-to-markdown``'s ``ConversionOptions``. This allows fine-grained
  control over the HTML-to-Markdown conversion.


0.1.0 - 2026-05-06
------------------

* Initial release of ``django-markdown-middleware``
