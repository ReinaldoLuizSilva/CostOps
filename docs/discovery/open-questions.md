# Open questions and risks

Tracked during product discovery. Resolved items move to `GLOSSARY.md` or `docs/adr/`.

## Risks

- **Unvalidated problem.** The multi-cloud cost-visibility pain is a hypothesis; it is not yet confirmed by anyone who administers multi-client environments.
- **Thin real data.** The only available environment is a personal Azure study subscription, with few resources and low spend. History comparison and anomaly detection cannot be meaningfully exercised on it alone.
- **Free Trial lifetime.** The study subscription is a Free Trial with the spending limit on: it is time- and credit-limited and is disabled when either runs out unless the Operator upgrades it. Collection from M2 onwards needs it active, and the plan runs past February 2027 (D-02). Cost Management also excludes credits, and Free Trial historical data might not match the invoice. Check the expiry in the portal and decide on an upgrade before collection depends on it. The Free Trial credits expire on **2026-12-29**; the Operator reviews the subscription on **2026-12-22**, and no automatic upgrade to pay-as-you-go is made. The January observation of the previous-month export refresh (see *Open questions*) depends on the subscription being available then.

## Mitigations agreed

- Unvalidated problem → parallel, non-code validation conversations (see `product-brief.md`).
- Thin real data → synthetic dataset as a first-class project artifact.

## Blockers

- ~~**B-01 Azure offer type of the study subscription.**~~ **Resolved 2026-11-29 (Issue #5):** evidence collected manually by the Operator in the portal; identifiers deliberately not recorded.
  - Subscription: state Enabled; offer **Free Trial**, Offer ID **MS-AZR-0044P**, Quota ID `FreeTrial_2014-09-01`; spending limit On.
  - Billing account: type **Individual**, agreement **Microsoft Customer Agreement (MCA)**.
  - Association: the Operator confirmed the subscription is billed through that MCA billing account (listed under its billing profile / invoice section).
  - Support: Free Trial (MS-AZR-0044P, `FreeTrial_2014-09-01`) is a supported Cost Management offer; Azure for Students and Sponsorship, the unsupported cases, do not apply. See `research-cost-apis.md` → *Study subscription: actual offer and billing account*.
- ~~**B-02 Collection spike outcome** (blocker for M2).~~ **Resolved 2026-12-01 (Issue #11).** The spike (Operator, by hand) chose Azure's native FOCUS export (`FocusCost`, dataset version `1.2-preview`) as the collection mechanism: [ADR-0009](../adr/0009-azure-native-focus-exports-for-collection.md), with the column mapping and collection rules in [`docs/mapping/azure-focus-export.md`](../mapping/azure-focus-export.md) and the evidence in `research-cost-apis.md` → *Collection spike*.
  - Resolution conditions, both met:
    1. ADR-0009 merged in PR #44, commit `94b1ba1`.
    2. Specification errata E-01 to E-15 published on Issue #3: https://github.com/ReinaldoLuizSilva/CostOps/issues/3#issuecomment-7319865963
  - Confirmed: `ResourceId` at Daily granularity (Query API and FOCUS export); charge category and amortized cost available; billing currency BRL; Cost Details API reachable with the Operator's own sign-in.
  - Not tested, and not needed by the chosen mechanism: Query API pagination and page size, which the specification's B-02 lists.
  - Resolving B-02 does not validate the remaining experimental limitations. They stay open below (*Open questions*) and in the acceptance criteria of the issues that own them:
    - the previous-month refresh on days 1–5 (#24);
    - scheduled-run metadata and `endDate` semantics (#22);
    - multi-part exports and consistent retrieval (#14);
    - the read of `exports` through the CostOps OIDC identity (#24).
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
- ~~Cost basis when EffectiveCost is unavailable.~~ **Answered 2026-12-01 (Issue #11):** the FOCUS export populated `EffectiveCost` on every observed row (8/8), and its total equalled AmortizedCost exactly. The rule is unchanged: one Cost Basis per Client per Report, EffectiveCost only when populated on every Cost Record in scope, otherwise BilledCost for everything, stated in the Report (BR-15). It stays because other Clients may still be MOSP-billed.
- ~~ChargeCategory.~~ **Answered 2026-12-01 (Issue #11):** the FOCUS export supplies `ChargeCategory` (populated 8/8), so it is Required for Azure MCA. Observed value: `Usage` only. Microsoft documents `Usage`, `Purchase`, `Tax` and `Adjustment`, plus refunds as `ChargeClass` `Correction` (not observed; `ChargeClass` was empty). For MOSP-billed Clients the earlier answer stands: no charge type, so null.
- ~~OIDC subject case sensitivity.~~ **Resolved by specification decision (2026-11-30, errata on Issue #3):** Microsoft documents that federated identity credential matching is case-sensitive ([Microsoft identity platform: updates and breaking changes](https://learn.microsoft.com/en-us/entra/identity-platform/reference-breaking-changes)). It was not tested experimentally; no run presented a subject differing only in case, and the experimental test is waived for v0.1.0. Keep the federated credential's subject byte-identical to the token's.
- **Previous-month export refresh on days 1–5** (Issue #11; result in Issue #24). Documented by Microsoft, not yet observed in the CostOps environment. Observation window: 1–5 January 2027, only if the subscription is available and the Operator authorizes a daily scheduled export, in its dedicated directory, created before 31 December 2026. Protocol and plan B (a manual Targeted Re-collection of the previous month from day 6) are in `docs/mapping/azure-focus-export.md`. Outcome to record: **Observed**, **Not observed** or **Inconclusive**; Inconclusive does not by itself block M4.
- **Scheduled export metadata.** The spike export was one-time (`Custom`, `OnDemand`). The `timeFrame`, `executionType` and coverage a scheduled month-to-date run writes are not observed; record them, sanitized, at the first scheduled run (Issues #22, #24).
- ~~`endDate` semantics.~~ **Answered for one-time exports (2026-12-01, Issue #11):**
  - In the spike's `Custom`/`OnDemand` export, the requested range 2026-11-28 to 2026-11-30 gave `startDate` `2026-11-28T00:00:00Z` and `endDate` `2026-11-30T00:00:00Z`, and every row was dated 2026-11-30. The manifest dates are therefore inclusive.
  - CostOps normalizes them to a half-open interval, `[start of startDate, start of the day after endDate)`.
  - The API reference does not state this unambiguously.
  - **Still open:** whether scheduled month-to-date runs use the same convention, to be confirmed in Issue #22.
- **Several data parts per export.** Not observed. Unverified: header repeated in every part, BOM in every part, part-name sequence, final line break in every part. Issue #14 supports several parts with synthetic variants that name these assumptions; it is not experimentally validated.
- **Data-plane read through the CostOps OIDC identity.** Storage Blob Data Reader on `exports` is configured in the lab, but no read through that identity has been made yet (Issue #24).
- **FOCUS 1.2-preview lifecycle and schema drift.** The observed header differs from Microsoft's documented 1.2-preview column list (mapping document). No end-of-preview date was found. A dataset version change is refused until the mapping and schema version are updated.
- **CSV quoting and empty fields.** Some data fields are quoted; whether all are, and how empty fields are written, was not established. Parsers use a CSV library.
- **Decimal precision in storage.** Observed up to 11 fractional digits in `BilledCost`/`EffectiveCost` (25 in columns outside the contract). The Parquet/DuckDB decimal precision and scale must hold them exactly (BR-11); validated in Issue #12.
- ~~Complete days without records.~~ **Decided 2026-12-01 (Issue #11): BR-17 is kept, qualified.**
  - A Complete day without records counts as zero **by analytical convention**, only inside valid declared coverage with every completeness rule satisfied.
  - That zero is not a provider confirmation that there were no charges.
  - Collection Gaps are never zero, and Incomplete days stay excluded.
  - `DaysWithRecords` preserves the difference between "no records" and an observed cost; there is no new day status. See `docs/mapping/azure-focus-export.md` → *Days without records*.
- **Meaningful tags.** The `Tags` column was a valid JSON object in the sample; whether the study subscription's tags carry useful information is not established.

## Pending decisions

- ~~Azure cost collection mechanism~~ (Issue #11, B-02) — **decided 2026-12-01:** native FOCUS export, read-only for the CI identity; Cost Details API as the documented alternative; Query API for diagnosis and reconciliation only; legacy Consumption Usage Details API rejected. See [ADR-0009](../adr/0009-azure-native-focus-exports-for-collection.md).
  - *Historical context, before the spike (2026-11-29):*
    - The earlier preference, written for a MOSP subscription, was Exports to Blob, with the Query API as fallback.
    - Once the subscription was found to be MCA-billed (B-01), the candidates were Exports (actual, amortized and FOCUS datasets), the Query API and the Cost Details API.
    - The planned spike steps were: try an export in the portal, a Query API call grouped by `ResourceId` at Daily granularity, the Cost Details API at CostOps' scope and role, and a comparison with Cost Analysis.
- ~~Native FOCUS export for the study subscription~~ (Issue #11) — **available and chosen.** CostOps reads Microsoft's FOCUS columns instead of owning the legacy-to-FOCUS mapping (ADR-0002 amendment of 2026-12-01).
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
