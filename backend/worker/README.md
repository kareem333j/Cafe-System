# Background worker

Process image, print, and notification jobs and deliver events after their transactions commit. Validate tenant and branch scope on every attempt and make retries safe.

[Architecture](../../docs/architecture.md) · [Implementation roadmap](../../docs/roadmap.md)

The photo worker binds the uploader's current management grant to the branch at claim and completion. Encoding runs outside the database transaction. See [local operation and limits](../README.md) and [the media decision](../../docs/adr/0009-private-photos.md).
