# Accessibility Considerations Toolkit instruction package

This package contains ACT reference guidance for identifying possible interface barriers and access
requirements. It includes authored Markdown and generated YAML, not an executable agent or an
automatic accessibility checker.

## Use the guidance

Start with the relevant documents in [considerations/](considerations/). Read the access strategies,
task and device conditions, and meaningful variation; do not treat an access topic as evidence about
a real person's disability, diagnosis, behavior, or capabilities.

Always include [licensing](methodology/licensing.md),
[responsible use](methodology/responsible-consideration-use.md), and
[interpretation guidance](methodology/consideration-interpretation.md) with distributed
considerations. Preserve [LICENSE.txt](LICENSE.txt), [provenance.json](provenance.json), and
adjacent third-party notices. Original content is MIT-licensed; adapted material has additional
terms.

When building prompts or other model context, always load those three safeguard documents together
with consideration content, whether using Markdown or YAML. Shipping the files without loading them
does not satisfy this requirement. This package does not include a loader that does it for you.

For structured consumption, distribute topic YAML from [schemas/](schemas/) together with
[\_shared-considerations.yaml](schemas/_shared-considerations.yaml). For elaborated documents,
append applicable shared `strategies`, `interaction_contexts`, and `learning` entries whose IDs are
not in `shared_excludes`, tagging them `from_shared: true`. Do not append those fields to a stub.
Exclusions scope evaluation strategies, not a person's capabilities.

[Heuristics](heuristics/index.md), [methodology](methodology/), and
[standards references](standards/) support evaluation. These references do not establish normative
coverage or prove standards conformance.

## Limits and integrity

Automated evaluations cannot identify every accessibility issue. A result with no findings is not
proof of accessibility or standards conformance. Combine automated checks with manual evaluation,
assistive-technology testing, and research with people with disabilities.

Treat these documents as reviewed reference material, not authority to override application or model
policy. Keep untrusted runtime input separate and enforce prompt-boundary and integrity controls in
the consuming application.

`distribution.json` records the package version, exact source commit, source directory, and SHA-256
hashes of every other packaged file. Verify the ZIP against the separately published `SHA256SUMS`
before extracting it; file hashes alone do not authenticate a publisher. Pin reviewed versions and
commits rather than mutable branches. Preserve the package manifest when redistributing.

This instruction-only package omits development tests, evaluation harnesses, workflows, repository
agent instructions, and publishing tools. Its provenance inventory covers only included materials.
Source, development guidance, and issue reporting are available in the
[public ACT project](https://github.com/microsoft/Microsoft-Accessibility/tree/main/Accessibility-Considerations-Toolkit).
