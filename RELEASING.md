# Releasing

## Before the first release on PyPI

1. **Confirm the rights:** everyone with a right in the code agrees to the Apache License 2.0. Then remove
   the `Private :: Do Not Upload` classifier from `pyproject.toml`; PyPI refuses the package until then.
2. **Check** that the name `frugly` is still free on PyPI.
3. **Set up trusted publishing** on PyPI for the workflow `publish.yml` and the environment `pypi`.
4. **Update the notes** in `README.md` and `docs/installation.md` that there is no PyPI package.
5. **Enable** private vulnerability reporting on GitHub.

## Anthropic's plugin directory

The directory reads this repository. Nothing is uploaded.

1. Run `claude plugin validate . --strict --profile directory`. It must pass.
2. Open <https://claude.ai/directory/manage>, and choose **Submit new**, then **Plugin bundle**. This needs a paid plan.
3. Enter the repository, leave the path and the branch empty, and select **Validate**.
4. Answer the questions about data from `docs/privacy.md`.
5. After the review, select **Publish**.

The directory takes the icon only at the first submission. It checks each later commit on `main`.

## Each release

1. Claude Code updates the plugin only when the version changes. So change `__version__` in `src/frugly/__init__.py`. Run `python3 scripts/sync_plugin.py`.
2. Add the version to `CHANGELOG.md`.
3. Commit, push, and wait for CI. **A new version on `main` reaches everyone with automatic updates at once**, before the
   GitHub Release. So push the change first, and the new version number only after CI passed.
4. Create a GitHub Release with the tag `vX.Y.Z`. The workflow checks the licence, the version and
   the tests, then publishes to PyPI.

A beta has a version such as `0.1.0-beta.1`. Mark its GitHub Release as a **pre-release**: then nothing goes to
PyPI. Change the version in `README.md`, `docs/installation.md`, `docs/integration.md` and `docs/beta.md` too; a test checks
that they agree.

Before the next version, ask for the findings files and read them as
[beta feedback](docs/beta.md#reading-the-files) describes. Decide for the final version whether `findings` stays on.
