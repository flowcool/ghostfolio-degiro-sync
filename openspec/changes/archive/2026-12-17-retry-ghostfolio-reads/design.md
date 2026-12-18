## Context

The adapter validates the Ghostfolio origin and binds the HTTP transport used by the shared core.

## Decisions

Retry at the adapter's send boundary after it validates the request. Use the same retry schedule for the anonymous token exchange. Process every HTTP response under the existing rules. Keep the shared core and the financial write paths unchanged.

## Rollback

Revert the source commit or redeploy the previous image.
