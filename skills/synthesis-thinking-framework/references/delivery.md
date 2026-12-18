# Plan and verify a software delivery

Use this when the request spans a backlog, several changes or a release. For one
isolated edit, check its consumers directly. Stay within the user's scope and
stop at any review point they reserved. This method grants no authority and
starts no unattended work.

## Find the shortest safe path to the user's result

Start from the whole authorized backlog before choosing the next patch. Compare
it with direct requests, coordination messages and replies, open changes,
published versions and evidence from the systems people actually use. Respect
project and account boundaries. Name any source you could not check and the
period covered. After a checkpoint, read the changes since that boundary and
reconcile outstanding work against current evidence.

Keep one row per promised result in the project's existing list. Link repeat
reports, superseded patches and the people expecting a reply. Preserve separate
acceptance criteria when several reports share a cause. Keep work owned
elsewhere with that owner. A request discovered during reconciliation still
needs authority. Do not silently revive parked work.

For each open result, name what would close it, the person or system that can
show that, the missing step and the real dependency. A feature already installed
might need one observation in the reporting account. Arrange that check early.
Group observations on the same device or with the same operator when allowed.
Record each result separately. A failed observation can identify a code change.

## Choose the release before paying its fixed costs

1. Protect urgent repairs, deadlines and approved or already testing revisions.
   Resolve active harm first, then prerequisites that open the most work.
   Choose the rest by shared rollout and how much can reach acceptance.
   Ignore arrival order unless the user requires it.
2. Look across the list for changes that can use the same source, integration
   surface, release gates, rollout and recovery path. Compare one combined cut
   with separate cuts. Count repeated builds, suites, approvals, installs and
   operator visits. Weigh those savings against delayed delivery, failure
   impact and how easily a faulty part can be isolated. Record the concrete
   reason for a split. No target number of changes determines a release.
3. Include every compatible item that can meet the same check and delivery
   window. Name the cut point, affected consumers, integration owner, shared
   checks, checks unique to each outcome, required permissions and next
   independent action. Use the existing plan or pull request. Keep each change
   reviewable. Never combine grants or mix private evidence into public work.
4. At the cut, integrate and test the combined behavior, including interactions
   and failures. Ship ready work when its gates pass. Move a separable late
   change to the next candidate. If the cause also affects the rest, fix the
   shared failure before shipping. A frozen tree changes only with new checks
   and whatever fresh approval the change requires.

## Make scarce capacity count

Start with one candidate across all eligible features. Small commits can be
reviewed independently and integrated before the first hosted push. Split
only for a specific cost or boundary, such as harm from waiting, incompatible
permissions, a required deployment sequence or a change that would strand the
rest if rolled back. Different owners, labels or dates alone justify no split.
Keep the change reviewable by linking each outcome to its test and recovery
step. Do not pad a release or delay a critical fix to meet a quota.

For each proposed split count another full set of required gates, scarce
machine jobs, installations and operator visits. For example, if both a pull
request and its merge require 18 Mac jobs, a second release costs another 36
initial Mac jobs. Queue time is a delivery cost even when no test is running.
Use local checks for implementation iterations. Batch the corrections from a
failed gate into one revision. Retry only affected jobs when permitted.

Plan one or two new full candidates per project day. A third needs a concrete
reason the work cannot share a cut or wait. Stop scheduling fresh builds
after three and continue independent work. Surface an emergency that requires
an exception. Record first submissions by immutable source tree. Track each
required gate, retry and cancellation separately, including capacity lost
before checkout. Check the live provider before treating a record as current.

## Spend verification effort where it changes a decision

Run affected consumer checks as each part changes. Exercise shared paths
together on the candidate. Run every required suite at each gate, including
per-change gates where required. Reuse a result only for the same relevant
code, dependencies, configuration, platform, inputs and acceptance criterion
where the gate allows. A branch check cannot substitute for a required check
on the merged tree. A missing, skipped or inconclusive result stays visible.

While CI, an operator or a provider is pending, advance another authorized
result in a separate claimed area. Check long jobs on meaningful events or at
an interval justified by the expected duration and timeout. Inspect failures
before retrying. Reconcile uncertain writes at their destination. A poll,
a new helper or a second review needs a specific decision it can change.

## Close the loop

Read back where the outcome was requested. Distinguish built, tested, authorized,
published, installed and observed wherever those stages apply. Close each row
only on its promised evidence. Tell the originating party the result when
authorized. At a checkpoint, reconcile opening count plus new and reopened
requests minus verified closures and explicit withdrawals. Explain any change
in counting. Keep waits in the total. Report the oldest blocked result, what
would unblock it and progress across all ready groups. Compare verified
closures with arrivals and reopenings over the same interval. A flat list
can hide substantial work and still predict no finish. Report the constraint
and act on it. If delivery is scarce, combine more work before the next full
build. If evidence is scarce, arrange a shared field visit and close each
verified result without queuing another release. A release count alone says
nothing about the remaining work.

## Example

A release awaits hosted tests. Two separately reported import defects use the
same parser. An operator can already check an earlier fix on a device, and
a permissions migration needs an owner's decision. Keep the tested tree fixed.
Build the parser changes together, run both reproductions and check that a
retry after a partial import creates no duplicate. Arrange the device check
under its own authority. Separate the migration because a failed rollback
could revoke access. If the device check passes, close that request without
another release.
