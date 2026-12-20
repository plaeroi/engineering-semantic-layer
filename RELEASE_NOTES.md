# engineering-semantic-layer v0.8.0

Experimental preview for local use. Check physical dimensions, convert engineering quantities and transform coordinates with provenance.

## Try the release

Use Python 3.14 in an activated virtual environment with uv available. Start at the root of a fresh source checkout. The commands below target the core example. See the README for additional interfaces and platform requirements.

~~~shell
uv sync --dev
uv run python examples/quickstart_workflows.py
~~~

## Verification

185 Python and 3 SDK tests passed. Two Studio tests passed. These results come from local Windows verification. They exclude hosted CI for this release. No physical validation or security certification is claimed.

## Operating limits and security

Transforms depend on frame conventions. Euler representations can be singular. Treat local launcher scripts as trusted code. Follow the private reporting guidance in SECURITY.md. Remove credentials, local paths and proprietary inputs from reproductions.

## Further work

Expand interoperability examples for additional unit conventions.
