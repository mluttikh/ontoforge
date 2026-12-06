# Install

termloom needs **Python 3.11 or newer** and **Git**, on Windows, macOS or Linux. For the GitHub steps you
also want the [GitHub CLI](https://cli.github.com/) (`gh`), used once by `termloom setup-github`.

Installing termloom also installs [mini-racer](https://github.com/bpcreech/PyMiniRacer), about 20 MB:
the JavaScript engine of Chrome, which runs termloom's checks. The editor in your browser and
`termloom validate` share one implementation of the checks, so they always agree. mini-racer has builds
for 64-bit Windows, macOS and Linux on Intel and ARM processors. On any other system termloom runs its
checks with [Node.js](https://nodejs.org) 20 or newer instead; install that too.

termloom isn't on PyPI yet; install it from GitHub.

=== "uv (recommended)"

    ```bash
    uv tool install "termloom @ git+https://github.com/mluttikh/termloom"
    ```

    [uv](https://docs.astral.sh/uv/) installs termloom in its own environment and puts the `termloom`
    command on your path. Update with `uv tool upgrade termloom`.

=== "pipx"

    ```bash
    pipx install "git+https://github.com/mluttikh/termloom"
    ```

=== "pip"

    ```bash
    python -m venv .venv && source .venv/bin/activate     # on Windows: .venv\Scripts\activate
    pip install "termloom @ git+https://github.com/mluttikh/termloom"
    ```

Check that it works:

```bash
termloom --version
```

## In a company

If your computer can't install from GitHub or the internet, ask for termloom to be added to your
company's package index (Artifactory, Nexus and the like), then install it from there with
`pip install termloom` as usual. The workflows on GitHub use the same index: see
[Company variables](../reference/variables.md).

## For development

```bash
git clone https://github.com/mluttikh/termloom && cd termloom
uv sync && uv run pytest
```

See [Contributing](../contributing/index.md).
