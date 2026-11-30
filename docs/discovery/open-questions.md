# Open questions and risks

Tracked during product discovery. Resolved items move to `GLOSSARY.md` or `docs/adr/`.

## Risks

- **Unvalidated problem.** The multi-cloud cost-visibility pain is a hypothesis; it is not yet confirmed by anyone who administers multi-client environments.
- **Thin real data.** The only available environment is a personal Azure study subscription, with few resources and low spend. History comparison and anomaly detection cannot be meaningfully exercised on it alone.
- **Free Trial lifetime.** The study subscription is a Free Trial with the spending limit on: it is time- and credit-limited and is disabled when either runs out unless the Operator upgrades it. Collection from M2 onwards needs it active, and the plan runs past February 2027 (D-02). Cost Management also excludes credits, and Free Trial historical data might not match the invoice. Check the expiry in the portal and decide on an upgrade before collection depends on it.

## Mitigations agreed

- Unvalidated problem → parallel, non-code validation conversations (see `product-brief.md`).
- Thin real data → synthetic dataset as a first-class project artifact.

## Blockers

- ~~**B-01 Azure offer type of the study subscription.**~~ **Resolved 2026-11-29 (Issue #5):** evidence collected manually by the Operator in the portal; identifiers deliberately not recorded.
  - Subscription: state Enabled; offer **Free Trial**, Offer ID **MS-AZR-0044P**, Quota ID `FreeTrial_2014-09-01`; spending limit On.
  - Billing account: type **Individual**, agreement **Microsoft Customer Agreement (MCA)**.
  - Association: the Operator confirmed the subscription is billed through that MCA billing account (listed under its billing profile / invoice section).
  - Support: Free Trial (MS-AZR-0044P, `FreeTrial_2014-09-01`) is a supported Cost Management offer; Azure for Students and Sponsorship, the unsupported cases, do not apply. See `research-cost-apis.md` → *Study subscription: actual offer and billing account*.
- **B-02 Collection spike outcome** (blocker for M2) — pending, Issue #11. The MCA evidence widens the candidate mechanisms (see *Pending decisions*); none is chosen yet.
- ~~**B-03 First OIDC token exchange.**~~ **Resolved 2026-11-30 (Issue #10).** The Operator's live runs, all manual dispatches, verified three things: the token exchange with no client secret, the immutable environment subject, and both AC-13 scenarios. Subject case sensitivity is documented by Microsoft and its experimental test is waived for v0.1.0 (errata on Issue #3; see *Open questions*). Azure identifiers are deliberately not recorded.
  - Runs:
    - **46472748997**, `oidc-proof.yml` on `main` (`83e6802`): positive proof. The job exchanged its GitHub OIDC token for an Azure token as the lab managed identity, selected the subscription and made one read-only Resource Manager call with its output discarded. The subject, logged with numeric IDs masked, was `repo:ReinaldoLuizSilva@***/CostOps@***:environment:collect`, which confirms `repo:<owner>@<owner_id>/CostOps@<repo_id>:environment:collect` (ADR-0006).
    - **46473305412**, `oidc-proof.yml` from `test/verify-oidc-protection`: AC-13 for a non-`main` branch. The job was rejected before a runner was assigned with *Branch "test/verify-oidc-protection" is not allowed to deploy to collect due to environment protection rules.* No step ran and no token was requested. It was dispatched by a repository administrator.
    - **46486791787**, temporary `oidc-negative-proof.yml` on `main` (`3a40cc2`): first attempt without the Environment, `RESULT=INCONCLUSIVE reason=identifiers-malformed`. The classifier stopped at its identifier format check before requesting any token, as designed. It is not evidence either way.
    - **46486897005**, `oidc-proof.yml` on `main`: intermediate positive control, success.
    - **46487446044**, temporary `oidc-negative-proof.yml` on `main`: retry and AC-13 without the `collect` Environment, `RESULT=PASS reason=subject-rejected code=AADSTS700213`. With valid identifiers, the job's `...:ref:refs/heads/main` subject was refused by Entra as a subject mismatch.
    - **46487904744**, `oidc-proof.yml` on `main`: final positive control after the negative proof and the secret cleanup, success.
  - Identifier audit (Operator): the logs of runs 46472748997, 46487446044 and 46487904744 were compared case-insensitively against the exact client, tenant and subscription IDs, and none is exposed. The earlier review of 46472748997 also found no GitHub numeric owner or repository ID and no Azure resource data; the only GUID in that log is the runner's Worker ID.
  - Temporary secrets: the repository-level `OIDC_NEG_CLIENT_ID` and `OIDC_NEG_TENANT_ID` (identifiers only) existed only for the negative proof. The Operator deleted them afterwards, and `gh secret list` reports no repository secrets. The `collect` Environment secrets are unchanged.
  - Static analysis (Operator, OIDC proof workflows, PR #42 review): actionlint v1.7.12 exit 0. zizmor v1.33.1 offline: no findings (6 suppressed). zizmor pedantic: 4 low (2 suppressed), no medium or high. Accepted: no `concurrency` limit on the manual proof workflows; the scheduled collection workflow (Issue #23) must have one.
  - The temporary negative-proof workflow, its classifier and its tests (PR #42) were removed once this evidence was recorded. `oidc-proof.yml` stays as a manual re-check.

## Open questions

- ~~Finality cutoff vs provider billing periods.~~ **Resolved (specification phase):** a provider-agnostic Re-collection Window of 45 days; see `product-brief.md`.
- **Cost basis when EffectiveCost is unavailable.** Raised under the MOSP assumption (MOSP data has no amortized cost); under the no-fabrication rule EffectiveCost may be null. The specification picks one Cost Basis per Client per Report: EffectiveCost only when populated on every Cost Record in scope, otherwise BilledCost for everything, stated in the Report. The study subscription is MCA, whose exports document an amortized dataset; whether EffectiveCost is actually populated is confirmed by the spike (Issue #11). The rule stays, since other Clients may still be MOSP.
- **ChargeCategory.** Raised under the MOSP assumption: the MOSP export has no charge type, so ChargeCategory stays null unless a provider-documented source or rule exists. Whether the MCA data available to the study subscription carries a charge type is confirmed by the spike (Issue #11).
- ~~OIDC subject case sensitivity.~~ **Resolved by specification decision (2026-11-30, errata on Issue #3):** Microsoft documents that federated identity credential matching is case-sensitive ([Microsoft identity platform: updates and breaking changes](https://learn.microsoft.com/en-us/entra/identity-platform/reference-breaking-changes)). It was not tested experimentally; no run presented a subject differing only in case, and the experimental test is waived for v0.1.0. Keep the federated credential's subject byte-identical to the token's.

## Pending decisions

- **Azure cost collection mechanism** (Issue #11, B-02) — decided by a ~1 h spike on the study subscription before M2. The earlier preference was written for a MOSP subscription (**Exports to Blob** if the actual-cost dataset is offered; fallback **Query API**). The subscription is billed through an MCA billing account (B-01), so the documented candidates are now: **Exports** (actual, amortized, and native **FOCUS** datasets), **Query API**, and the **Cost Details API** (EA/MCA only). Their actual availability depends on scope (subscription vs billing profile), permissions and what the portal really offers, so nothing is chosen yet. Rejected: legacy Consumption Usage Details API. Spike steps: (1) try creating an export in the portal and note available datasets/formats, including FOCUS; (2) run a Query API call grouped by `ResourceId` at Daily granularity; (3) check whether the Cost Details API is reachable at the scope and role CostOps would use; (4) compare totals with Cost Analysis. Write the ADR after the spike, with its results.
- **Native FOCUS export for the study subscription** (Issue #11) — documented for MCA bought through the Azure website, not for MOSP. If available, it bears on how much of the Azure→FOCUS mapping CostOps owns (ADR-0002); decide with the spike evidence.
- **Second provider order (M8)**: leaning **OCI before GCP** — OCI FOCUS cost reports are GA and file-based (like Azure exports) and the Operator knows OCI; GCP's FOCUS export is Preview and requires BigQuery with per-query cost. Decide at M8.

## Backlog candidates captured during discovery

- ~~**M1**: configure Claude Code deny rules (write-verb `az`, `terraform apply`/`destroy`, `git push` to `main`)~~ — done in Issue #8; see `docs/agents/boundaries.md` → *Technical enforcement*.
- **Post-v0.1.0**: active notification via a private webhook (first item).
- **Post-v0.1.0**: flag cost decreases as anomalies.
- **Post-v0.1.0**: idle-resource heuristic "Resource with zero cost for N days".
- **Post-v0.1.0**: automated `terraform plan` on pull requests.
- **When needed**: presentation-time currency conversion with dated FX rates.
- **When needed**: run Collection Runs inside Azure (Functions / Container Apps Job) and private networking.
- **When needed**: database read model for a dashboard or API.
