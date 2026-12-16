# Installation

## Core evaluator

Python 3.9+ suffices for the archive checks. Run the evaluator from the repository root with 64-bit CPython and Node.js 22. The default CodeBLEU-R audit was tested on Debian 13 with Python 3.10.22 and 3.13.5. Keep the pinned dependencies and set `PYTHONHASHSEED=0`.

```bash
python3 -m venv .venv
. .venv/bin/activate
python3 --version
python3 -m pip install -r evaluators/requirements.txt
npm ci --prefix corpus/tools
PYTHONHASHSEED=0 python3 scripts/audit_codebleu_r.py
```

The Python requirements pin tree-sitter versions used by the released
evaluator schema. `corpus/tools` supplies esbuild for JSX validation and execution instrumentation.

On Debian, install the build tools and Python development headers for your interpreter if pip needs to compile tree-sitter. An npm warning about skipped install scripts can be checked by running the local esbuild binary with its version flag. The required version is 0.24.2.

## Windows PowerShell

Use a Python environment with the pinned requirements installed. The evaluator uses the native Windows esbuild executable. Run from the repository root.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r evaluators/requirements.txt
npm ci --prefix corpus/tools
$env:PYTHONHASHSEED = "0"
.\.venv\Scripts\python.exe scripts/audit_codebleu_r.py
.\.venv\Scripts\python.exe scripts/reproduce_syntax.py --jobs 3
```

## Optional components

```bash
npm ci --prefix obfuscators/tools
npm ci --prefix baselines/static_tools
python3 scripts/setup_sample.py --execute
```

Install only the components needed for a run. The sample setup command installs
dependencies inside ignored `node_modules` directories.

Model and shipped-agent baselines have separate product requirements. Their
example configurations name environment variables; they do not contain
credentials. Review a command in preview mode before adding `--execute`.

JSIMPLIFIER is not vendored. Obtain and license-review it separately, install
its dependencies, then set:

```bash
export ADB_JSIMPLIFIER=/absolute/path/to/JSIMPLIFIER
```

The 93-subject paired benchmark and released results are part of the Git
checkout. Project-specific dependency trees and full execution sandboxes are
separate; see `DATA_RELEASE.md`.
