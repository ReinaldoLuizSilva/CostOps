# CI uses a user-assigned managed identity federated to a GitHub Environment, with read-only cost access and container-scoped data writes

The scheduled workflow authenticates to Azure as a **user-assigned managed identity** with a federated credential whose subject is restricted to one GitHub Environment (`repo:<owner>@<owner_id>/CostOps@<repo_id>:environment:collect`, see Amendments), so forks and pull requests cannot obtain a token. The identity holds **Reader** on the subscription (cost data and Resource Graph inventory) and **Storage Blob Data Contributor** on the CostOps data container only (plus Storage Blob Data Reader on the exports container if exports are used). It has no permission to create resources or assign roles. Shared key access is disabled on the storage account, so only Entra ID authentication works and no connection strings or account keys exist. Infrastructure and role assignments are provisioned by the Operator locally with their own identity; local development also uses the Operator's own sign-in.

## Considered Options

- **App registration with a client secret**: rejected; a long-lived secret to store and rotate.
- **App registration with a federated credential**: viable, but managing app registrations needs Entra ID directory permissions outside subscription RBAC; a managed identity is an ordinary Azure resource governed by subscription RBAC and Terraform.
- **Cost Management Reader instead of Reader**: narrower, but it does not cover Resource Graph, which the Inventory Snapshot needs.

## Amendments (2026-11-27, specification phase)

- **Immutable OIDC subject.** This repository issues GitHub OIDC tokens with immutable owner/repository IDs (repositories created after 2026-07-15). The federated credential subject is therefore `repo:<owner>@<owner_id>/CostOps@<repo_id>:environment:collect`, not the legacy `repo:<owner>/CostOps:environment:collect`. Azure accepts any subject at creation and only fails at token exchange, so the exact subject is confirmed on the first token exchange in M1 (done 2026-11-30, see below). See `docs/discovery/research-cost-apis.md`.
- **One container per kind of data.** Azure Storage RBAC cannot scope by prefix without ABAC conditions, so data is split into containers and the CI identity's data-plane roles are granted per container:

| Container | Holds | CI identity | Operator |
|---|---|---|---|
| `config` | Client Registry | Storage Blob Data Reader | Storage Blob Data Contributor |
| `raw` | Raw Extracts (lifecycle-expired) | Storage Blob Data Contributor | Storage Blob Data Contributor |
| `cost-records` | Cost Record partitions | Storage Blob Data Contributor | Storage Blob Data Contributor |
| `inventory` | Inventory Snapshots | Storage Blob Data Contributor | Storage Blob Data Contributor |
| `reports` | Reports | Storage Blob Data Contributor | Storage Blob Data Contributor |
| `exports` (only if Exports are chosen) | Provider export files | Storage Blob Data Reader | Storage Blob Data Contributor |

## Amendments (2026-11-30, M1, Issue #10)

- **Subject confirmed.** The first token exchange, a manually dispatched job on `main` in Environment `collect`, presented the subject `repo:<owner>@<owner_id>/CostOps@<repo_id>:environment:collect`, and Azure accepted it for the managed identity with no client secret. The legacy `repo:<owner>/CostOps:...` form is not used. Microsoft documents that federated credential matching is case-sensitive. It was not tested experimentally, and the test is waived for v0.1.0 (errata on Issue #3), so the credential's subject is kept byte-identical to the token's.
- **Identity IDs are Environment secrets.** The client, tenant and subscription IDs are stored as secrets of Environment `collect`, not as variables as the specification first said. They are not credentials, but the runner masks secret values in public logs and prints variables verbatim, and ADR-0005 forbids identifiers in logs. Workflows read them only through the `secrets` context.
- **Branch restriction enforced by the Environment.** A dispatch from a branch other than `main` is rejected by the `collect` deployment branch policy before a runner is assigned, so no token is requested. This held for a repository administrator's dispatch.
- **No token without the Environment.** A job on `main` without `environment: collect` presents the subject `repo:<owner>@<owner_id>/CostOps@<repo_id>:ref:refs/heads/main`. Microsoft Entra refuses it with AADSTS700213 even when the client and tenant IDs are valid (run 46487446044), so knowing the identifiers is not enough. AC-13 is verified for both of its scenarios.

## Amendments (2026-12-01, M1, Issue #11)

- **The `exports` container is in use.** Exports were chosen ([ADR-0009](0009-azure-native-focus-exports-for-collection.md)), so the table's last row applies: the CI identity holds Storage Blob Data Reader on `exports` and nothing more there. It never creates, changes or runs Cost Management exports. A Targeted Re-collection that needs newer provider data starts with a one-time export created by the Operator.
- **The export has its own identity.** The export writes with a system-assigned managed identity that holds Storage Blob Data Contributor on the `exports` container only. Cost Management assigns that role when the export is created by someone with `roleAssignments/write` on the storage account. Creating or changing the export also needs Cost Management Contributor (or Contributor) on the subscription. These are Operator permissions at provisioning time, not run-time permissions.
- **Not yet tested:** an actual read of `exports` through the CostOps OIDC identity. The role is configured in the lab; the read is validated in Issue #24.
