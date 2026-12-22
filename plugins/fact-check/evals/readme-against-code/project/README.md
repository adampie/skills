# parcel-client

A small Python client for a parcel tracking API.

## Behaviour

- The timeout is 10 seconds unless `timeout` is passed.
- The token is read from the `PARCEL_TOKEN` environment variable when none is passed.
- Retries wait for an exponentially growing delay.
- A trailing slash on the base URL is removed.
