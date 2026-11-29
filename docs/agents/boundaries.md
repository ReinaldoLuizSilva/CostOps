# AI agent boundaries

Rules for any AI agent working in this repository. The Operator wants to understand and practise the Azure configuration, not only delegate it, and the repository is public.

## Agents may

- Write code, tests, documentation and Terraform, always on a branch and through a pull request.
- Generate and evolve the Synthetic Dataset.
- Run local tooling: tests, linters, `terraform fmt`, `terraform validate`, and `terraform plan` only when the Operator asks.
- Research documentation and perform reviews.

## Agents must never

- Run `terraform apply` / `terraform destroy`, or any `az` (or other cloud CLI) command that creates, changes or deletes resources, role assignments or permissions.
- Merge, push to `main`, or force-push.
- Read real data: Raw Extracts, Cost Records or Reports from a real subscription, or Terraform state. Contract fixtures reach an agent only after the Operator has anonymized them.
- Receive, print or handle secrets.

## Hands-on first, then code

For every Azure configuration that is a learning objective, the Operator performs it manually first (portal or CLI); only then does an agent help codify it in Terraform. This applies to: the collection spike, the storage account and its security settings, the managed identity with OIDC federation, role assignments, the budget, and the lifecycle policy.

## Technical enforcement

Written rules are backed by two layers. The Operator merges every pull request after reading the diff.

**GitHub (server-side, authoritative).** Ruleset `protect-main` on the default branch, with no bypass actors: pull request required, conversation resolution required, required status checks `Python (Ruff, pytest)` and `Terraform (fmt, validate)` with the strict policy, force pushes and deletion blocked. Secret scanning and push protection are on. Environment `collect` deploys only from `main`, admin bypass off.

**Claude Code (client-side, best effort).** `.claude/settings.json` holds project permission rules, which no local settings file can loosen:

- **deny**: every `az`/`azd` command and Az PowerShell write cmdlets, ARM REST calls via `curl`; `terraform apply`, `destroy`, `import`, `state`, `taint`, `untaint`, `force-unlock`, `show`, `output`, `console`; `git push` to `main`, `HEAD` or with no refspec, and force or mirror pushes; `gh pr merge` and the merge API; `gh auth token`, `gh secret`, `gh repo edit`/`delete`; reads of `.env*`, Terraform state, variables, plans and `.terraform/`, local `data/` and `reports/`, Parquet, keys, and the Azure, SSH and GitHub CLI credential folders; edits to the Claude Code settings files themselves.
- **ask**: `terraform plan` (run only when the Operator asks).
- **allow**: pytest, Ruff, `terraform fmt`, `terraform validate`.

Limits of the Claude Code layer: rules match command text, so they do not stop the same program run another way (`bash -c "…"`, `env …`, a script, an absolute path to the binary, a git alias, `git -C <dir> push`), and Read rules do not cover commands that read files without naming them (`grep -r`) or subprocesses. It reduces accidents; it is not a security boundary. GitHub's ruleset is what actually rejects pushes and merges to `main`, and Azure RBAC is what limits cloud access. Changing these rules is an Operator action.
