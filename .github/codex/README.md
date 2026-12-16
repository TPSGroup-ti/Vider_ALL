# Brilla Codex workflow setup

The workflow `.github/workflows/brilla-codex-task.yml` runs the official OpenAI Codex GitHub Action in a disposable GitHub-hosted runner.

## One-time setup

1. Create an OpenAI API key in the OpenAI Platform.
2. In this repository, open **Settings → Secrets and variables → Actions**.
3. Add a repository secret named `OPENAI_API_KEY`.
4. Keep the key only in GitHub Secrets. Never commit it or paste it into a workflow input.
5. Merge this setup PR after reviewing it.

## Run a task

1. Open **Actions → Brilla Codex Task**.
2. Select the development branch (do not select `main` for experimental work).
3. Choose **Run workflow** and enter a specific coding task.
4. When the run finishes, download the `brilla-codex-output-<run-id>` artifact.
5. Review `codex-result.md` and `codex.patch`. Apply changes only after reviewing the diff and tests.

## Boundaries

- Codex runs with the workspace permission profile and the action's Linux privilege reduction.
- The workflow has read-only GitHub repository permissions; it cannot push, merge, or deploy.
- Changes are returned as an artifact and are not automatically committed.
- The API key is supplied only to the official Codex Action through GitHub Secrets.
- Codex API usage may incur separate API charges; ChatGPT plan access does not itself provide an API key or API credits.
