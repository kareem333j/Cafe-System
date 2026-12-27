# Notifications

The worker sends status updates through a test provider.

## Acceptance criteria

Retry delivery without sending duplicate messages or logging personal information.

Use synthetic data scoped to the authorized tenant and branch. Test that callers without the required permission are denied.

[Layer boundaries](../../../../../docs/architecture.md) · [Implementation roadmap](../../../../../docs/roadmap.md)

This module runs in the background and has no dedicated screen.
