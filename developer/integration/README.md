# Integration branch `integration/all-features`

This branch combines the following feature branches of the fork
`the78mole/strictdoc` for use in other projects:

| Feature branch              | Upstream PR | Feature                          |
| --------------------------- | ----------- | -------------------------------- |
| `feature/static-editing`    | #3384       | `STATIC_EDITING`, `apply-changes` |
| `feature/html-single`       | #3490       | `--formats html-single`          |
| `feature/choice-statistics` | #3491       | `CHOICE_STATISTICS_SCREEN`       |

The branch also contains the tests for the combinations of the features,
which the upstream PRs leave out:

- `tests/end2end/html_single/03_quick_choice_buttons`
- `tests/end2end/html_single/04_navigate_and_edit`
- `tests/integration/features/html_single/07_static_editing_data`
- `tests/integration/features/choice_statistics/04_html_single`

The html-single exporter leaves out the `.edit.json` files of the static
editor. Only this branch contains this change.

The submission of a review as a GitHub issue (`SDOC-SRS-220`,
`SDOC-SRS-221`) also exists only on this branch. Move its commit to
`feature/static-editing` after upstream has merged PR #3384.

The branch is not for upstream. Do not open a pull request from it.

## Refresh the branch

The branch uses merge commits. To take over new commits of the feature
branches, merge them again:

```sh
git fetch origin
git checkout integration/all-features
git merge origin/feature/static-editing
git merge origin/feature/html-single
git merge origin/feature/choice-statistics
git push origin integration/all-features
```

If a feature branch was rebased, for example onto a new upstream `main`,
the merge can repeat old conflicts. In this case, build the branch again:

```sh
git checkout -B integration/all-features origin/main
git merge origin/feature/static-editing
git merge origin/feature/html-single
git merge origin/feature/choice-statistics
# Cherry-pick the commits that exist only on this branch. To list them:
#   git log --no-merges origin/integration/all-features \
#       --not origin/main <old heads of the feature branches>
git cherry-pick <commits>
# Keep the old history, so that the push needs no force. This merge does
# not change any file.
git merge -s ours origin/integration/all-features
git push origin integration/all-features
```

The merges usually conflict only in the documentation: the user guide,
the release notes and the L2 requirements. Keep the sections of all
feature branches.

After a refresh, run the tests:

```sh
invoke test-unit
invoke test-integration
invoke test-end2end --focus html_single --headless
```
