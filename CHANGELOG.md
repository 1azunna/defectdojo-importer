# Defectdojo-Importer Changelog

## Unreleased

### Breaking Changes
- TLS certificate verification is now **enabled by default** (`--insecure` / `-i` previously had inverted logic that disabled verification by default and enabled it when `--insecure` was passed). Users connecting to servers with self-signed or internal-CA certificates must trust the CA certificate or pass `-i` / `--insecure`.

### Fixes
- Propagate upload/reimport errors from scan and language imports instead of swallowing exceptions, and exit with a non-zero status code and concise one-line error message (tracebacks shown only with `-v` / `--verbose`).
- Map HTTP `401`, `403`, and `413` errors to descriptive messages including truncated server error bodies, and log `X-Deprecated` / `X-End-Of-Life-Date` warnings once per endpoint.
- Parse and log import/reimport summary metadata (`test_id`, `engagement_id`, `product_id`, and `statistics`) on success.
- Log a warning when `-i` / `--insecure` disables TLS certificate verification.
