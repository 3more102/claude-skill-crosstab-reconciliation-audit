# Claude Code: crosstab reconciliation audit

An offline exact signed-decimal reconciliation for a declared two-dimensional table, each margin and the grand total. Reports missing evidence separately from contradictions.

```sh
git clone https://github.com/3more102/claude-skill-crosstab-reconciliation-audit.git
cd claude-skill-crosstab-reconciliation-audit
python3 -m unittest discover -s tests -v
python3 .claude/skills/crosstab-reconciliation-audit/scripts/audit.py examples/pass.json examples/observations.csv
```

Start Claude Code in this checkout and invoke `/crosstab-reconciliation-audit` with explicit input paths. For installation into another trusted project's local skill folder, run from this checkout after replacing the destination:

```sh
dest=/path/to/your/project/.claude/skills/crosstab-reconciliation-audit
mkdir -p "$(dirname "$dest")" &&
if mkdir "$dest"; then
  cp -R .claude/skills/crosstab-reconciliation-audit/. "$dest/"
else
  echo "Refusing to overwrite an existing skill" >&2
fi
```

Python 3.9+ on POSIX with nofollow/nonblock support; no third-party dependencies. See [contract](.claude/skills/crosstab-reconciliation-audit/references/contract.md) for exact schema, interpretation and limits. Synthetic examples and actual CLI subprocess tests included. No real data, financial certification, or live Claude Code execution tested. See [official Claude Code skill documentation](https://code.claude.com/docs/en/skills).

No license grant or third-party code included.
