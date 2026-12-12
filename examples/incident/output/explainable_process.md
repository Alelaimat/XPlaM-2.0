# IT incident resolution — explained

## Log Ticket
*Initiation*

Log Ticket is done to register the incident so that it can be handled.

More:
- **When (conditions):** Log Ticket has no special preconditions; it starts the process.
- **What next (future):** Log Ticket is done because Detect Issue needs a logged ticket.

## Detect Issue
*Execution core*

Detect Issue is done because a ticket has been logged for the request (this held in 100% of the 1000 times it ran).

More:
- **Why (goal):** Detect Issue is done to identify the symptoms of the problem.
- **What next (future):** Detect Issue is done because Verify Issue needs observed symptoms.

## Verify Issue
*Decision point*

Verify Issue is done because the symptoms have been observed (this held in 100% of the 1000 times it ran). It matters for what comes next: either Escalate Ticket or Isolate Cause needs a confirmed issue.

More:
- **Why (goal):** Verify Issue is done to confirm that the problem really exists.

## Escalate Ticket
*Decision point*

Escalate Ticket is done because the issue has been confirmed as real and no known fix is available (this held in 100% of the 388 times it ran). It matters for what comes next: either Forward Ticket or Create Record needs an escalated ticket.

More:
- **Why (goal):** Escalate Ticket is done to get higher-level support.

## Isolate Cause
*Execution core*

Isolate Cause is done because Apply Fix needs an identified root cause. It can start because the issue has been confirmed as real and a known fix exists for it (this held in 100% of the 612 times it ran).

More:
- **Why (goal):** Isolate Cause is done to find out what causes the problem.

## Apply Fix
*Execution core*

Apply Fix is done because the root cause has been identified and a known fix exists for it (this held in 97% of the 612 times it ran).

More:
- **Why (goal):** Apply Fix is done to resolve the issue.
- **What next (future):** Apply Fix is done because Close Ticket needs a resolved, delegated or documented issue.

## Forward Ticket
*Execution core*

Forward Ticket is done because the ticket has been escalated and senior staff are available to take it (this held in 100% of the 203 times it ran).

More:
- **Why (goal):** Forward Ticket is done to hand the problem to someone who can solve it.
- **What next (future):** Forward Ticket is done because Close Ticket needs a resolved, delegated or documented issue.

## Create Record
*Execution core*

Create Record is done because the ticket has been escalated and no senior staff are available (this held in 100% of the 185 times it ran).

More:
- **Why (goal):** Create Record is done to document a problem nobody can solve right now.
- **What next (future):** Create Record is done because Link Record needs a problem record.

## Link Record
*Execution core*

Link Record is done because a problem record has been created (this held in 100% of the 185 times it ran).

More:
- **Why (goal):** Link Record is done to connect the new problem to existing knowledge so it can be reused.
- **What next (future):** Link Record is done because Close Ticket needs a resolved, delegated or documented issue.

## Close Ticket
*Closure*

Close Ticket is done because the issue has been resolved, delegated or documented (this held in 100% of the 1000 times it ran). Its purpose is to end the incident lifecycle.

More:
- **What next (future):** Close Ticket is the last step; the process ends here.

# Case walkthroughs

## Case C0001

1. Log Ticket was done to register the incident so that it can be handled.
2. Detect Issue was done because a ticket had been logged for the request.
3. Verify Issue was done because the symptoms had been observed. It mattered for what came next: Isolate Cause needed a confirmed issue.
4. Isolate Cause was done because Apply Fix needed an identified root cause. It could start because the issue had been confirmed as real and a known fix existed for it.
5. Apply Fix was done because the root cause had been identified and a known fix existed for it.
6. Close Ticket was done because the issue had been resolved, delegated or documented. Its purpose was to end the incident lifecycle.

## Case C0007

1. Log Ticket was done to register the incident so that it can be handled.
2. Detect Issue was done because a ticket had been logged for the request.
3. Verify Issue was done because the symptoms had been observed. It mattered for what came next: Escalate Ticket needed a confirmed issue.
4. Escalate Ticket was done because the issue had been confirmed as real and no known fix was available. It mattered for what came next: Create Record needed an escalated ticket.
5. Create Record was done because the ticket had been escalated and no senior staff were available.
6. Link Record was done because a problem record had been created.
7. Close Ticket was done because the issue had been resolved, delegated or documented. Its purpose was to end the incident lifecycle.

## Case C0088

1. Log Ticket was done to register the incident so that it can be handled.
2. Detect Issue was done because a ticket had been logged for the request.
3. Verify Issue was done because the symptoms had been observed. Next, the case moved on to Apply Fix.
4. Apply Fix was done because a known fix existed for it.
   - ⚠ Apply Fix was done although the root cause had not been identified yet.
   - ⚠ Apply Fix came right after Verify Issue, which the process model does not allow.
5. Isolate Cause was done because the issue had been confirmed as real and a known fix existed for it. Next, the case moved on to Close Ticket.
   - ⚠ Isolate Cause came right after Apply Fix, which the process model does not allow.
6. Close Ticket was done because the issue had been resolved, delegated or documented. Its purpose was to end the incident lifecycle.
   - ⚠ Close Ticket came right after Isolate Cause, which the process model does not allow.
