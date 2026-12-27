# Backend

- [API](api/README.md) handles HTTP and real-time connections.
- [Worker](worker/README.md) processes background jobs and delivers committed events.
- [Core modules](core/src/modules) own business rules and use cases across 17 domains.
- [Platform](core/src/platform) contains shared server infrastructure for storage, connections, and migrations.

Run `pnpm build:backend` from the repository root. Derive the scope of every sensitive operation from trusted server context, including requests from branch devices.
