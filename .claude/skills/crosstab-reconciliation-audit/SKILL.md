---
name: crosstab-reconciliation-audit
description: Reconcile declared cross-tab cell totals, row and column margins, and grand totals against explicit CSV observations with exact signed-decimal arithmetic and evidence-aware findings.
---

# Crosstab reconciliation audit

Audit mutually exclusive declared categories on each axis. Do not infer category assignments, substitute missing claims, or infer completeness from the observed rows.

1. Obtain the explicit row and column IDs, claim table, evidence declaration, and admitted local CSV. Read [references/contract.md](references/contract.md) for the strict input schema.
2. Run `python3 /path/to/skill/scripts/audit.py /path/to/manifest.json /path/to/observations.csv` using the path relative to this skill. Never scan directories or execute input contents.
3. Compare each claimed cell and margin with independently aggregated original observations. Confirmed mismatches FAIL; incomplete evidence or absent claims REVIEW. Independently inconsistent fully declared claims FAIL even if observation evidence is incomplete.
4. Report the affected cell/axis, claimed amount, computed amount and reason; state whether computed amounts are partial or complete. Do not write or alter the source table, fill unknown claims, or present the result as financial certification.

PASS means that every required claim agrees with declared complete, supplied records. It does not confirm source completeness, category semantics, currency/unit consistency, or correctness of underlying records.
