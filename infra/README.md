# Infrastructure

Use `docker` for local environments and runtime images. Place reusable Terraform resources in `terraform/modules` and separate development, staging, and production settings in `terraform/environments`. Keep sensitive data out of monitoring. Document recovery and releases under `docs/runbooks`.

These directories reserve space for infrastructure work. Do not commit secrets or deployment state.
