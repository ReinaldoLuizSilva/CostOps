# Research: cost APIs, FOCUS and Azure constraints

Verified against official documentation on 2026-11-27; supported offers and export datasets re-checked on 2026-11-29. Re-check before relying on any limit or price.

## FinOps FOCUS

- Latest released spec: **v1.4** (v1.5 announced). https://focus.finops.org/focus-specification/
- **Azure**: Exports offer a "Cost and usage details (FOCUS)" dataset (CSV/Parquet, daily MTD or monthly), Microsoft dataset "FOCUS 1.2-preview". **Only EA, MCA and MPA; MOSP (pay-as-you-go/free account created on the website) is not supported**, nor management-group scope. https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-improved-exports
- **GCP**: native FOCUS export to BigQuery, **Preview**; requires Billing Export to BigQuery; queries are billed. https://docs.cloud.google.com/billing/docs/how-to/export-data-bigquery-focus-setup
- **OCI**: FOCUS CSV cost reports since 2024-06, every 6 h, retained 1 year, read from an Oracle-owned bucket via cross-tenancy policy; FOCUS version not stated. https://docs.oracle.com/en-us/iaas/Content/Billing/Concepts/costusagereportsoverview.htm
- Key columns: BillingAccountId, SubAccountId (Azure subscription / GCP project), ResourceId, ServiceName, ServiceCategory, ChargeCategory, BilledCost vs EffectiveCost (amortized), BillingCurrency, ChargePeriodStart/End (end exclusive). https://learn.microsoft.com/en-us/cloud-computing/finops/focus/what-is-focus

## Azure Cost Management

- **Supported offers**: Pay-as-you-go, Free Trial, Dev/Test, MSDN/Visual Studio, Azure Pass, EA, MCA. **Not supported: Azure for Students, Students Starter, Sponsorship, classic CSP.** Credits are not shown. https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/understand-cost-mgt-data
- **Cost Details API**: EA/MCA only; for other account types use Exports (or the legacy Consumption Usage Details API). https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/manage-automation
- **Query API**: Daily or Monthly granularity, up to 2 group-by dimensions; per-tenant quota 12 QPU/10 s, 60/min, 600/h (1 QPU ≈ 1 month queried). Data refreshes every ~4 h; Microsoft recommends calling at most once per day.
- **Latency**: pay-as-you-go up to **72 h**; month closes ~72 h after period end and can change until day 5; open-month figures are estimates. Retention 13 months in portal/exports. New subscriptions need up to 48 h before features work.
- **Cost**: Cost Management features are free; exports only incur destination storage.

## Built-in overlap (Azure-only)

- **Anomaly detection**: subscription scope only, daily, ~36 h after day end, needs 60 days of history; alerts by email.
- **Budgets** and **scheduled emails** on saved views exist.
- None of these ingest other clouds.

## Resource Graph and RBAC

- Resource Graph is free; per-user throttling (~15 queries / 5 s); 1,000 rows per page.
- **Reader** at subscription scope covers both Resource Graph and cost reads. Creating exports/budgets/alerts needs Cost Management Contributor; exports also need write on the storage account.

## CI identity and storage

- GitHub Actions → Azure via workload identity federation (app registration or user-assigned managed identity): no secrets, free.
- Blob LRS hot ≈ US$0.02–0.03/GB-month (eastus / brazilsouth, Retail Prices API); a few GB with daily writes is well under US$1/month.

## Study subscription: actual offer and billing account (verified 2026-11-29)

Evidence collected manually by the Operator in the portal (Issue #5, resolves B-01). Identifiers are deliberately not recorded.

| Item | Evidence |
|---|---|
| Subscription state | Enabled |
| Offer / Offer ID | Free Trial, MS-AZR-0044P |
| Quota ID | `FreeTrial_2014-09-01` |
| Spending limit | On |
| Billing account type | Individual |
| Agreement type | Microsoft Customer Agreement (MCA) |
| Subscription → billing account | Confirmed by the Operator: billed through that MCA billing account |

What the documentation says about this combination:

- **Supported.** Microsoft's supported-offers table lists `Free Trial | FreeTrial_2014-09-01 | MS-AZR-0044P` (data available from 2018-10-02), filed under the Pay-as-you-go category. Footnote: historical data for credit-based subscriptions might not match the invoice; costs exclude free and prepaid credits. https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/understand-cost-mgt-data
- **Offer ID alone does not identify the billing account.** The same table lists MCA subscriptions as "Microsoft Azure Plan" (MS-AZR-0017G) and notes that quota IDs are shared across MCA and classic offers. The MCA association therefore rests on the Operator's portal confirmation, not on the offer ID.
- **MCA widens the documented options**, compared with the MOSP assumption the earlier research was written for:
  - Exports: Cost and usage **actual**, **amortized** and **FOCUS** datasets are documented for "MCA that you bought through the Azure website" (FOCUS not at management-group scope). https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-improved-exports
  - **Cost Details API**: documented for EA/MCA only, so it becomes a candidate. https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/manage-automation
  - None of the docs mentions Free Trial specifically for exports or the Cost Details API. Availability at the scope CostOps would use (subscription or billing profile), the roles each scope needs, and what the portal actually offers remain to be confirmed by the spike (Issue #11, B-02). No mechanism was chosen at that point; the spike's outcome is under *Collection spike* below.

## Collection mechanism for MOSP pay-as-you-go (verified 2026-11-27)

> **Assumption superseded for the study subscription (2026-11-29).** This section was written assuming the study subscription was MOSP pay-as-you-go. It turned out to be a Free Trial billed through an MCA billing account (see above). The facts below stay valid for MOSP and are kept for any future MOSP Client; they no longer describe the study subscription.

- Microsoft recommends **Exports** for MOSP; the Cost Details API is not supported for it. https://learn.microsoft.com/en-us/azure/cost-management-billing/automate/get-usage-details-legacy-customer
- **Docs conflict**: the exports tutorial lists Actual/Amortized datasets only for EA/MCA/MPA; the only explicit MOSP statement is that FOCUS is unsupported. Must be confirmed manually in the portal. https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-improved-exports
- Export behaviour: daily month-to-date runs rewrite the month; a hidden run during days 1–5 refreshes the prior month; partitioned output with `manifest.json`; layout `Container/Dir/ExportName/[YYYYMMDD-YYYYMMDD]/[RunID]/`; "overwrite data" on by default.
- **MOSP export schema** (only version 2019-11-01) differs from EA/MCA: `UsageDateTime`, `InstanceId` (resource id), `PreTaxCost`, `Currency`, `MeterCategory`, `ServiceName`, `ResourceGroup`, `ResourceType`, `Tags` (no resource-group tags), no `ChargeType`. https://learn.microsoft.com/en-us/azure/cost-management-billing/dataset-schema/cost-usage-details-pay-as-you-go
- MOSP cost data excludes Marketplace and commitment purchases.
- **Query API**: up to 2 group-bys (Dimension or TagKey), Daily/Monthly, `nextLink` pagination; grouping by `ResourceId` at Daily granularity is only evidenced in Q&A, not reference docs; page size undocumented (~5,000 rows reported). https://learn.microsoft.com/en-us/rest/api/cost-management/query/usage
- **Consumption Usage Details API**: deprecated except for pay-as-you-go and Visual Studio; no retirement date.
- **Terraform**: `azurerm_subscription_cost_management_export` (CSV only, no identity/partition options). Creating exports needs Cost Management Contributor plus storage permissions; firewall-protected storage works via the export's system-assigned managed identity, but whether a Terraform-created export gets it is unverified.
- **Currency**: MS-AZR-0003P in Brazil bills in **BRL**. https://azure.microsoft.com/en-us/pricing/offers/ms-azr-0003p (pay-as-you-go offer; the study subscription's billing currency is unverified and is observed in the spike.)
- FinOps toolkit hubs (0.2+) do not support MOSP.

### To confirm manually (spike, Issue #11) — outcomes 2026-12-01

1. Which export datasets/formats the portal offers on the study subscription (actual, amortized, FOCUS). **FOCUS export created and run** at subscription scope (`FocusCost`, `1.2-preview`, CSV). Whether the portal also offered actual and amortized export datasets was not recorded.
2. Whether the Cost Details API is reachable, at which scope and with which role. **Reachable at subscription scope with the Operator's own sign-in** (actual and amortized reports generated). Not tested with the CostOps identity; not needed by the chosen mechanism.
3. Query API page size. **Not tested** (no multi-page response); not needed by the chosen mechanism.
4. Daily grouping by `ResourceId`. **Confirmed** (Query API, and per-row `ResourceId` in the FOCUS export).
5. Billing currency. **BRL**, the same across every dataset.

## Collection spike (2026-12-01, Issue #11)

The Operator ran every Azure operation by hand on the study subscription; no identifier or amount is recorded. The full evidence and the decision are in [ADR-0009](../adr/0009-azure-native-focus-exports-for-collection.md); the column mapping, observed structure and collection rules are in [`docs/mapping/azure-focus-export.md`](../mapping/azure-focus-export.md).

Summary of observations:

- **Query API** (`2025-03-01`): ActualCost and AmortizedCost at Daily granularity grouped by `ResourceId`; equal totals; three HTTP 429 responses. `ResourceId` + `ServiceName` was inconclusive because of throttling, and `ResourceId` + `ChargeType` was not executed.
- **Cost Details API** (`2025-03-01`): asynchronous reports (202, `Location`, `Retry-After` 20 s); 8 records, 67 columns each. The totals equalled the Query API's exactly, but the file hashes differed, so no row-level correspondence between actual and amortized data is assumed.
- **FOCUS export:** one-time, `1.2-preview`, manifest `2024-04-01`, one data part, 8 records, 105 columns. `BilledCost` equalled ActualCost and `EffectiveCost` equalled AmortizedCost exactly.
- **Cost Analysis:** showed an Actual Cost above zero and below BRL 0.01 for the same scope and dates. This is consistent within the portal's displayed precision, not an exact reconciliation.
- **Latency:** costs for 2026-11-30 were visible on 2026-12-01. No records for 2026-11-28 or 2026-11-29, which proves neither zero cost nor complete ingestion. One observation is not enough to change the 3-day Incomplete Day default.
- **Tooling:** the Windows `az.cmd` wrapper mishandled `&` in operation URLs; direct authenticated HTTP from PowerShell worked.

Documentation facts checked on 2026-12-01 for this decision:

- **Export schedules:** cost and usage exports (actual, amortized, FOCUS) run one-time, daily month-to-date, or monthly for last month or last billing month. Run times vary. During days 1–5 of a month, a second daily run refreshes the previous month; it is not shown in the run history, and an export created on days 1–5 does not produce the previous month. https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-improved-exports
- **Historical exports:** one calendar month per run; up to 13 months back in the portal ("Export selected dates"), up to 7 years through the REST API for cost and usage datasets. Exports API `timeframe` values include `MonthToDate`, `TheLastMonth` and `Custom`; a `Custom` period is at most one calendar month. https://learn.microsoft.com/en-us/rest/api/cost-management/exports/create-or-update?view=rest-cost-management-2025-03-01
- **Layout:** `Container/Directory/ExportName/[YYYYMMDD-YYYYMMDD]/[RunID]/` with `manifest.json`. Partitioning splits files by size (each under 1 GB uncompressed). With overwrite on, a month folder keeps only the latest run. Formats: CSV (none or gzip) or Parquet (none or snappy).
- **Identity and permissions:** a new export can get a system-assigned managed identity, to which Cost Management grants Storage Blob Data Contributor on the container. Creating it needs `roleAssignments/write` on the storage account; regular runs need no Owner rights.
- **Latency and month close:** MCA and EA data typically appears within 8–24 h, pay-as-you-go within up to 72 h. Export data is available within about 4 h of a run starting. A billing period is typically closed up to 72 h after it ends, and charges can change until the fifth day after it ends. https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/understand-cost-mgt-data
- **FOCUS dataset versions:** the schema index lists `1.2-preview` as the latest FOCUS dataset; no end-of-preview date is given. The 1.2-preview table has 105 columns, and the observed header differs from it (mapping document). https://learn.microsoft.com/en-us/azure/cost-management-billing/dataset-schema/schema-index
- **Terraform:** the `azurerm_subscription_cost_management_export` documentation lists export types `ActualCost`, `AmortizedCost` and `Usage` only, format `Csv` only, and no FOCUS, partitioning or identity settings. https://github.com/hashicorp/terraform-provider-azurerm/blob/main/website/docs/r/subscription_cost_management_export.html.markdown

## GitHub Actions OIDC, Environments and Terraform import (verified 2026-11-27)

- **Immutable OIDC subject.** Repositories created after 2026-07-15 issue `sub` claims with immutable IDs: `repo:<owner>@<owner_id>/<repo>@<repo_id>:...`. This repository already has `use_immutable_subject: true` (checked via `GET /repos/{owner}/{repo}/actions/oidc/customization/sub`). The Azure federated credential subject must therefore be `repo:<owner>@<owner_id>/CostOps@<repo_id>:environment:collect` (environment suffix on the immutable prefix confirmed on the first token exchange, see below). https://github.blog/changelog/2026-04-23-immutable-subject-claims-for-github-actions-oidc-tokens · https://learn.microsoft.com/en-us/entra/workload-id/workload-identities-github-immutable-subjects
- Jobs referencing an environment use the environment form of `sub` regardless of trigger (workflow_dispatch confirmed 2026-11-30; schedule inferred). https://docs.github.com/en/actions/reference/security/oidc
- **Environments on GitHub Free** are available for public repositories only (protection rules ignored if the repo becomes private): deployment branch policies, required reviewers, wait timers, environment secrets/variables. Environment names are case-insensitive. https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments
- **Azure federated credentials**: issuer `https://token.actions.githubusercontent.com`, audience `api://AzureADTokenExchange`; subject must match exactly, no wildcards; a wrong subject is accepted at creation and fails at token exchange (`AADSTS70021` also appears during propagation — retry); max 20 credentials per identity. Flexible credentials (claims matching expressions) are still Preview and unsupported by Terraform. https://learn.microsoft.com/en-us/entra/workload-id/workload-identity-federation-considerations
- **Scheduled workflows** run only on the default branch, may be delayed or dropped under load (avoid the top of the hour), and are auto-disabled after 60 days without repository activity on public repos. https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows
- **Concurrency groups**: one running + one pending per group; a newly queued run cancels the existing pending one (`queue: max` allows up to 100 pending). Overlap is prevented; an intermediate queued run may be silently cancelled. https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
- **Terraform import**: `import` blocks since Terraform 1.5 (`for_each` since 1.7). azurerm (v5.x) supports import for `azurerm_user_assigned_identity`, `azurerm_federated_identity_credential`, `azurerm_storage_account`, `azurerm_storage_container`, `azurerm_role_assignment`, `azurerm_consumption_budget_subscription`. https://developer.hashicorp.com/terraform/language/import
- Unverified: "allow administrators to bypass" default. The exact environment `sub`, the `ref` `sub` without an Environment, the branch-policy mismatch behaviour and Entra's refusal of a token without the Environment are confirmed below. Subject case sensitivity is documented by Microsoft but not tested.

## First OIDC token exchange (confirmed 2026-11-30, Issue #10)

Observed in the Operator's live runs of `.github/workflows/oidc-proof.yml` (`azure/login` v3.1.0, commit `83e6802`): run 46472748997 succeeded on `main`, and run 46473305412 was rejected from another branch. Azure identifiers are deliberately not recorded.

- **Subject.** `azure/login` logs the decoded claims. With the numeric IDs masked, the subject was `repo:ReinaldoLuizSilva@***/CostOps@***:environment:collect` for a `workflow_dispatch` job with `environment: collect`. The issuer was `https://token.actions.githubusercontent.com`, the audience `api://AzureADTokenExchange`, and `job_workflow_ref` was `ReinaldoLuizSilva/CostOps/.github/workflows/oidc-proof.yml@refs/heads/main`.
- **Branch-policy mismatch.** The job is rejected before a runner is assigned: run conclusion `failure`, no steps, and the annotations *Branch "<ref>" is not allowed to deploy to collect due to environment protection rules.* and *The deployment was rejected or didn't satisfy other protection rules.* This applied to a dispatch by a repository administrator.
- **Case sensitivity.** Microsoft documents that federated credential matching is case-sensitive (https://learn.microsoft.com/en-us/entra/identity-platform/reference-breaking-changes). Not tested: no run presented a subject differing only in case, and the experimental test is waived for v0.1.0 (errata on Issue #3).
- **Log exposure.** `azure/login` always logs the subject claim, and with immutable subjects that includes the owner and repository IDs. Workflows must mask `GITHUB_REPOSITORY_OWNER_ID` and `GITHUB_REPOSITORY_ID` before login. If login fails, it also forwards Microsoft Entra error text (AADSTS code, trace and correlation IDs) to the log.
- **Environment secrets, not variables.** The runner masks secret values in logs but prints variable values verbatim, so the client, tenant and subscription IDs are Environment `collect` secrets. Masking is exact-match, so the workflow also masks lower- and upper-case variants.
- **`AZURE_CORE_OUTPUT=none`.** `azure/login` then warns *Failed to parse Azure CLI version.* The warning is harmless for OIDC, because the parsed version is only used with `auth-type: IDENTITY`.
- **Token permission display.** The *Set up job* `GITHUB_TOKEN Permissions` block listed only `Metadata: read`; `id-token: write` is not shown there. The successful exchange is the evidence that the permission was granted.

## Token request without the Environment (confirmed 2026-11-30, Issue #10)

Observed in the Operator's run 46487446044 of a temporary workflow (PR #42, since removed): a `workflow_dispatch` job on `main` with no `environment:` and valid client and tenant IDs. Its classifier called the GitHub OIDC endpoint and the Entra token endpoint directly, with Python's `urllib`, and printed only a verdict. Azure identifiers are deliberately not recorded.

- **Subject without an Environment.** The token's subject is `repo:<owner>@<owner_id>/CostOps@<repo_id>:ref:refs/heads/main`. The classifier presented the token only after checking this exact form against the job context, together with the issuer `https://token.actions.githubusercontent.com` and the audience `api://AzureADTokenExchange`.
- **Entra refusal.** The client-credentials request with that token as `client_assertion` was answered with the single error code **AADSTS700213** (no matching federated identity record for the presented subject), and no token was issued. This code requires a resolved tenant and identity; wrong identifiers would have produced 700016, 90002 or 900023 instead. Knowing the client and tenant IDs is therefore not enough to obtain a token.
- **Fail-safe first attempt.** Run 46486791787 stopped at the classifier's identifier format check (`identifiers-malformed`) before any token request; the retry passed. A positive control with `oidc-proof.yml` succeeded before (46486897005) and after (46487904744) the proof.
- **`urllib` redirects.** `urllib.request.urlopen` follows 3xx on GET and copies every header except Content-Length/Content-Type to the target, including `Authorization`. Any CostOps code that sends tokens over HTTP must refuse or control redirects.
