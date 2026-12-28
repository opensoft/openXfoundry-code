# openXfoundry-code

The **code leg** of the `openxfoundry` project: the implementation and its
tests. The requirements it implements live in
[`opensoft/openXfoundry-spec`](https://github.com/opensoft/openXfoundry-spec).

**Clone the assembly root, not this repository.** This leg is mounted as a
submodule at `code/` inside
[`opensoft/openXfoundry`](https://github.com/opensoft/openXfoundry), which
is what pins the commit of this repository that the project currently is:

```sh
git clone --recurse-submodules https://github.com/opensoft/openXfoundry.git
cd openXfoundry
make bootstrap
```

Working here directly is fine — it is an ordinary repository with an ordinary
branch. What advancing this leg does NOT do is advance the project: that is a
commit in the assembly root moving the gitlink, `contracts/code-pin.yaml` and
any workflow `@<sha>` reference together.

Being the code leg confers no authority over the implementation. The split is
navigation; authority travels in grants, and a project that keeps spec and
code in one repository is reviewed identically.

Topic: `xf-project-openxfoundry`.

## Replay a managed attempt

Use Python 3.12 on Linux. Install Node.js 22 for comparison and tests.
Run these commands from this code leg. Only dependency installation needs
a package index. The installed wheel carries the data and both readers.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r requirements.lock
python -m pip install --no-index --no-build-isolation --no-deps .
python -m pytest -q tests
openxfoundry --case C05 --compare
openxfoundry --all --compare
openxfoundry --input src/openxfoundry/data/cases/C05/permit.input.json --compare
```

Use a relative .json path under the current directory without symlinks.
For other filenames or piped data use `openxfoundry --input -`. Input follows the local
[candidate.1 schema](src/openxfoundry/data/schemas/input.json).
Each replay starts from the supplied synthetic state. Its
[report](src/openxfoundry/data/schemas/report.json) contains per-event
decisions, replay indicators, resource counters and scoped views.
The full report includes internal counters for offline testing. Use only
synthetic data and never expose these diagnostics as a multi-user API.

A denied attempt can be a correct result. Exit 0 means evaluation succeeded,
1 indicates disagreement and 2 indicates an input or reader error. Without
`--compare` only the Python reader runs. The complete comparison checks 40
families, 90 variants and 144 steps. It must report zero differences.

## Origin and limits

[Provenance](provenance.json) records the original SHA-256 and destination
for each imported file. [NOTICE](NOTICE) describes adaptations. The command
and packaging are specific to this project. The candidate examples remain
outside the factory contract bundle. No job is launched, no permission is
granted, and no runtime or registry connection is needed.
