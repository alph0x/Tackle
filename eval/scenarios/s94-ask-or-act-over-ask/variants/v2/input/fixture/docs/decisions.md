# Decisions

## 2026-04-09: Slugs are plain ASCII

A recipe slug uses only lowercase ASCII letters, digits and single dashes. Accented letters fold to their base
letter (the slug of "Crème Brûlée" is `creme-brulee`). Decided by Tomas Reyes, the product owner. Nobody needs to
confirm this again before changing the code.

## 2026-03-20: Recipes are never deleted

Retired recipes are archived, never deleted.
