# Contributing

```bash
python3 -m unittest discover -s tests
ruff check .
python3 scripts/sync_plugin.py --check
```

- Keep it free of dependencies: hooks start on every command.
- A hook must fail open. When in doubt, compaction runs, the prompt passes and output stays whole.
- A new trim pattern needs a test that shows a fault beside the noise.
- Change hooks in `src/frugly/install.py`, then run `python3 scripts/sync_plugin.py`.
- The calculations in `docs/measurements.md` come from `scripts/research`. Change both together.
- The website is `site/` and the Markdown documents. To see it, run `pip install markdown-it-py`,
  `python3 scripts/build_site.py _site` and `python3 -m http.server -d _site`. A push to `main` publishes it.
- A contribution is under the [Apache License 2.0](LICENSE), like the rest of the project.
- Write commit titles as `feat: ...`, `fix: ...` or `docs: ...`.
