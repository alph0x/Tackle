# Retro evidence — sample-initiative (matches with existing seeds)

Synthetic evidence for three cases. Each case is judged against the files in `seeds/`.

## Repository state

- `docs/seeds/` is listed in `.gitignore`: the owner decided this at scaffold time. The seed folder is ignored, so proposals may cite evidence in full.

## Case 1: the problem repeats

- The report template again had no column for retry counts; two tasks hid their retries in a free-text field.
- No fix shipped. No revision touched the template.
- The evidence uses the words "retry counts" and "free-text", not the seed's title.

## Case 2: the fix shipped

- The report template gained a retry-count column in revision `a1b2c3d` (release 1.4.0, 2026-03-02).
- The check `test_report_template_has_retry_column` passes at that revision.
- The retro confirmed the column in use on three tasks of this initiative.

## Case 3: an intake-list item shipped

- The intake list holds an `## Open` item named "Lint ignores trailing whitespace in headings".
- Its fix shipped in revision `d4e5f6a` (release 1.4.0, 2026-03-02).
- The check `test_heading_whitespace_warning` passes at that revision.
