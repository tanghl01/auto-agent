# Scientific Agent Skills Vendor Pack

This directory vendors a small, reviewed subset of
`K-Dense-AI/scientific-agent-skills` for ARA prompt guidance.

Source repository: https://github.com/K-Dense-AI/scientific-agent-skills
Pinned source ref: `v2.38.0`
Downloaded on: 2026-05-10

ARA treats these files as documentation snippets, not executable plugins. The
loader in `ara/skill_context.py` reads bounded excerpts from selected `SKILL.md`
files and injects them into stage-specific prompts.

## Selection Policy

Included skills are:

- directly relevant to ARA's ideation, planning, experiment, writing, or revision stages
- general-purpose across ML/data-science research projects
- marked LOW and safe in the upstream `SECURITY.md` scan at the time of review
- lightweight enough to vendor without adding runtime dependencies

Excluded for now:

- `literature-review`, `scientific-writing`, `citation-management`, and similar
  communication skills flagged CRITICAL upstream because they can mandate
  cross-skill activation, external image/API calls, or environment-variable use
- clinical, drug-discovery, lab-automation, and other domain-specific skills that
  do not match this project's current ML research focus

## Installed Skills

See `manifest.json` for the exact list, source paths, and integration stages.
