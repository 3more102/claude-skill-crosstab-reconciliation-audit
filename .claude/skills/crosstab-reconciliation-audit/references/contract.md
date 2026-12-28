# Manifest and observation contract, version 1

The manifest is a UTF-8 JSON object with exactly:

- `schema_version`: integer 1.
- `rows`, `columns`: nonempty ordered lists of distinct category IDs within each axis, 1–128 items each. Same text on different axes is permitted. The caller declares categories mutually exclusive within each axis; the audit cannot validate real-world category definitions.
- `evidence`: one of `complete`, `incomplete`, `unknown`. Complete is an assertion about the supplied export, not an independent verification.
- `claims`: an object containing exactly `cells`, `row_totals`, `column_totals`, `grand_total`. Cell claims contain exactly row, column, value; row totals exactly row, value; column totals exactly column, value. Each claim key can occur at most once and must name declared categories. Claim arrays can omit entries or use null values, both REVIEW. Grand total is a decimal string or null. All claims must cover the entire declared grid (including zero cells) for PASS.

The CSV is UTF-8 with exact header `row,column,value` in that order and exactly three fields per record. Each data record names one declared row and one declared column; repeated records contribute separately. The caller is responsible for observation-level uniqueness; this schema does not contain record IDs and cannot distinguish duplicated data from legitimate equal values. Unknown categories and malformed rows FAIL. Maximum 50,000 records; header-only is valid if declared complete.

Identifiers: ASCII letter/digit first, then letters/digits/dots/underscores/hyphens, 1–64 characters. Values are exact decimal strings (CSV fields or JSON strings), with optional minus sign, integer part, optional 1–6 fractional digits; no plus sign, exponent, leading integer zeros, whitespace, separators or missing CSV value. Per observation absolute ≤10^12; claim absolute ≤5×10^16, permitting maximum possible aggregate. Negative zero is normalized to zero on output. No floats or nonfinite numbers. JSON duplicate keys and unexpected keys rejected. Exact integer millionths are summed without rounding.

Both files explicitly selected and each ≤2 MiB, must be regular POSIX files, no symlink final component, FIFO, directory, or changed identity/metadata across lstat/open/read/final path. Parent paths must be trusted. This is not a filesystem sandbox or proof against adversarial writers. No discovery, network, modifications or data source queries.

## Verdict

- Complete evidence: empty category combinations are exactly zero; compare all available claimed cells, row totals, column totals and grand total to original observations.
- Incomplete/unknown: observed sums are only partial and not sufficient to conclude a claim mismatch (signed additions could change it). All comparisons REVIEW. A missing claim is REVIEW in either case.
- Independently check fully declared sets of cell claims against associated margins, fully declared cells against grand total, and fully declared row and column margins against grand total and each other (even if grand total is absent). Contradictions FAIL irrespective of evidence. Do not infer missing claims.
- A valid complete audit passes only when every claim is present, every observed total matches, and every fully declared sum is consistent. Global FAIL outranks REVIEW. Invalid input is FAIL with INVALID_INPUT.
- Exit 0 PASS, 1 REVIEW, 2 FAIL. Results list one entry per required claim; findings contain independent claim arithmetic contradictions or input errors. The observed value field is partial or total according to top-level evidence.

No claim certifies a ledger, taxonomy, accounting, data provenance, units or monetary conversions. Supply observations in the same pre-established unit.
