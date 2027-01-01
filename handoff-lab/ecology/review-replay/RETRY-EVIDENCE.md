# Two green retries, two different histories

Read-only observations on January 1, 2027. These are selected examples of data coverage, not estimates of failure rates, findings against a vendor or evidence of customer use. No private review data was collected.

| Selected workflow, same commit across attempts | Latest jobs | All jobs | First attempt |
| --- | ---: | ---: | --- |
| [Temporal Python SDK](https://github.com/temporalio/sdk-python/actions/runs/52820066235) | 17 | 34 | Two failed job records |
| [NVIDIA NeMo DataDesigner](https://github.com/NVIDIA-NeMo/DataDesigner/actions/runs/52758330196) | 49 | 49 | `action_required`, no jobs |

Both runs ended successfully on attempt 2. Neither latest job list has a failed job.

* **Temporal:** [cloud-test failed](https://github.com/temporalio/sdk-python/actions/runs/52820066235/job/163503254796) and [passed on retry](https://github.com/temporalio/sdk-python/actions/runs/52820066235/job/163594661743). [Required PR Checks](https://github.com/temporalio/sdk-python/actions/runs/52820066235/job/163519627160) is a downstream check, so two red rows do not establish two independent problems. Head: `3b578596a3f5881ccb95e7c1afdc2be77738df0c`.
* **DataDesigner:** the first attempt had zero job rows and an explicit [attempt record](https://api.github.com/repos/NVIDIA-NeMo/DataDesigner/actions/runs/52758330196/attempts/1). That is not a failed test. Head: `e5f8479956f6699560a230e71d4849bcfa7b38e3`.

## Check the distinction yourself

Read the [workflow jobs API](https://docs.github.com/en/rest/actions/workflow-jobs) for each run. Using the same repository, run ID, commit and final attempt, compare:

1. `GET /repos/{owner}/{repo}/actions/runs/{run_id}/jobs?filter=latest&per_page=100`
2. The same request with `filter=all`. Follow every page. Compare IDs, conclusions and attempt numbers, not just totals.
3. Check each [attempt](https://docs.github.com/en/rest/actions/workflow-runs) and its job list separately, including attempts with no jobs. Verify the run did not change during collection.

An incomplete page, expired history or changed run is not an empty history. Keep it unknown. Provider records may expire; [the regression fixtures](retry-boundaries.json) do not depend on these URLs.

## What the host still owes the next worker

GitHub already exposes attempt history. The missing information in this experiment is which failures the **owner** considers distinct, which were reviewed, what deadline applied when a ticket was acknowledged, and whether authority is current. A green run answers none of those questions on its own. The synthetic fixture varies those facts explicitly rather than inventing an owner's decision from a public log.
