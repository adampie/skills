# fetcher

A thin wrapper around httpx.

- Redirects are followed, because httpx follows them by default.
- A request times out after 5 seconds, the httpx default.
- HTTP/2 is used whenever the server supports it.
- `fetch` raises an exception for a 404.
