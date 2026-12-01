# A company sign-in can change its Kiro profile from Settings > Kiro account without signing in again

Decided by: Joe Guo (maintainer, @iamwhatever)
Date: 2026-12-05
Supersedes: 2026-11-23-a-company-sign-in-with-several-kiro-profiles-asks-which-one-to-use.md (in part: "A picker in the Kiro Account modal after sign-in was not chosen", the "not chosen" part only)

## Decision

A stored company (IAM Identity Center) sign-in that lists two or more Kiro
profiles can change its profile from Settings > Kiro account without signing in
again, through a "Change Kiro profile" text button under the profile's Region
line; no change is offered for a profile an edition pins or on an LTS build,
and `kirocrew kas login` stays as it is.

## Why

- The profiles are listed with the stored sign-in's own token, and the pick is
  stored by the sign-in's existing poll and its own save step, which gains one
  store write that changes only the profile ARN; so there is one new list
  route, no write route, and no way to change the stored profile outside the
  sign-in's own save.
- This replaces the "not chosen" part of the entry this one supersedes, which
  turned a picker after sign-in down for needing a list route, a write route
  and a second way to change the stored profile outside the sign-in's own
  save; the rest of that entry is unchanged.

## Evidence

- https://github.com/kirodotdev/KiroCrew/pull/45403#issuecomment-7429843783 (the maintainer decision, restated on the pull request that adds this entry)
- https://github.com/kirodotdev/KiroCrew/issues/45348#issuecomment-7429505973 (its first statement, on the issue; the comment above corrects the control's label and names the one store write)
- https://github.com/kirodotdev/KiroCrew/issues/45348
- https://github.com/kirodotdev/KiroCrew/pull/45403 (the change this decision allows)
