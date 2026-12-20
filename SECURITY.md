# Security policy

## The supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | yes |

## How to report a vulnerability

Open a **private** security advisory of this repository (the tab
*Security* of the repository). The report goes to the maintainer of the
agent.

Please do **not** open a public issue for a vulnerability.

## What the repository guarantees

- the credential of the agent is always read from a **file**: it is never
  an argument, never an environment variable and never a log line;
- the TLS is always verified: the verification is never disabled;
- the RBAC of the chart is read-only (`get`, `list` and `watch`): there is
  no rule on `secrets`, on `nodes/proxy` and on `pods/exec`;
- the image runs as a non-root user, without a shell, with a read-only
  rootfs;
- every action of the CI is pinned by commit SHA, and the workflows use no
  secret besides the `GITHUB_TOKEN`;
- the `gitleaks` runs over the whole history of the repository before any
  push;
- the release is signed with **cosign keyless** and the signature is
  verified in the same job.

## How to verify a published image

``bash
cosign verify ghcr.io/efcunha/cloudpilot-cluster-agent@<digest> \
  --certificate-identity-regexp "^https://github.com/efcunha/cloudpilot-cluster-agent/" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
``
