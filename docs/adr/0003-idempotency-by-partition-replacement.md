# Idempotency by atomic partition replacement, with immutable Raw Extracts

Every Collection Run produces the **complete** set of Cost Records for each partition it covers, where a partition is (Client, Sub Account, charge month), and replaces the previous content of that partition atomically. Partitions whose records are Final are never rewritten. The provider data received in each run is kept unchanged as a Raw Extract for a limited retention period (order of 90 days, to be fixed later). We chose this over row-level upserts because Azure's pay-as-you-go cost data has no unique line identifier (several legitimate rows can share resource, day and meter), so a natural-key upsert would either merge real rows or leave stale ones; partition replacement is idempotent by construction and mirrors how Azure itself rewrites the whole month on each export run.

## Considered Options

- **Upsert by natural key**: rejected, no reliable key per line.
- **Append-only with a version per run**: rejected; every query must pick the latest run per partition and volume grows without bound. Raw Extracts already answer "what did we know on day X" more cheaply.

## Consequences

- A re-run on the same day, or a retry after failure, yields the same stored state.
- Normalization can be re-executed from Raw Extracts without calling the provider again, as long as they are within retention.
- The storage technology must support replacing one partition atomically.

## Amendments (2026-11-27, specification phase)

- **Validate before publish.** A partition is published only after its complete content has been built and validated (complete provider pagination, schema, partition membership of every row). Anything less leaves the previously published partition untouched.
- **Per-partition outcome.** Partitions that validate are published even when others in the same Collection Run fail; the run then ends with a failure status. One failing Sub Account does not freeze the others.
- **Never replace data with nothing.** Replacing a non-empty partition with an empty one is refused and treated as a failure for that partition.
- **No concurrent writers.** Scheduled runs are serialized by a workflow concurrency group, and every publish is conditional on the partition version read at the start of the run, so a concurrent writer (e.g. a local run) causes a failure instead of a silent overwrite. Blob versioning (ADR-0008) keeps previous versions.
- **Final partitions are rewritten only by an explicit Targeted Re-collection** requested by the Operator.

## Amendments (2026-12-01, M1, Issue #11)

Azure cost data comes from export files rather than paginated API responses ([ADR-0009](0009-azure-native-focus-exports-for-collection.md)). The rules below are detailed in [`docs/mapping/azure-focus-export.md`](../mapping/azure-focus-export.md).

- **Completeness is the export's integrity.** For exports, "complete provider pagination" means: the manifest is present and valid, every blob it lists exists, is retrieved completely and matches its byte and row counts, and the totals match. The manifest, not file-name sequences, says which parts exist. The manifest and blobs are read as one consistent snapshot. Each read is pinned to the version seen when reading started (ETag, blob version or equivalent), and the manifest is re-checked at the end. If the source changes during the read, nothing mixed or partial is published. Supported manifest and dataset versions are checked explicitly; unknown versions are refused. An invalid discovered manifest, or two equally recent sources, fails the partition instead of falling back silently to another source. Any failure leaves the published partition untouched and is recorded with its category; nothing is ever published from part of an export.
- **Never replace with an older or smaller source.** Every partition records its source identity (Client, Sub Account, source kind, directory, export name, month folder, `SourceRunId`; never `SourceRunId` alone), its `SourceAsOf` and its declared coverage. A valid source older than the published one never replaces it; the outcome is *unchanged*, with a reason (`older-source`) distinct from idempotent Reprocessing (`same-source`). A newer source whose declared coverage does not contain the published coverage is refused as a coverage-regression failure. A partial export therefore never replaces a fuller partition. Declared coverage uses the manifest's inclusive dates, normalized to a half-open interval.
- **Unchanged content is not rewritten.** When the selected source has the same source identity as the published partition, and its content and relevant metadata are equivalent, the outcome is *unchanged* and nothing is written. `CollectionRunId` on Cost Records names the run that published them; a later run that only reprocesses records the partition as unchanged in its own run result. This keeps re-runs idempotent without creating needless blob versions. The same source identity with different content, or with conflicting metadata, is an integrity failure, never a silent overwrite. A different source with the same `SourceAsOf` as the published one is refused as ambiguous. An *unchanged* outcome never alters the separate source-health (`stale-source`) evaluation.
- **Raw Extracts are kept per source run.** A Raw Extract is identified by the source identity and archived once, unchanged, from a consistent read. Reprocessing reuses it. A Raw Extract that has expired under the retention policy is not referred to; the source must be read again, or the run fails.
