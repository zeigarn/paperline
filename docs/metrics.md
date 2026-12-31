# What the numbers mean

The overview shows only numbers that come from the execution history. Each definition below has a
test in [`backend/tests/api/test_metrics.py`](../backend/tests/api/test_metrics.py).

A period of 7 days means today and the six days before it. Days begin at midnight in the time zone
of the reader. A run belongs to the day on which it was **started**, even if it finished later.

| Number | Definition |
| --- | --- |
| Running, waiting for a person | Runs in this state at this moment. The period has no influence |
| Runs per day | Runs by the day of their start and by their present state. A run that is still open today can move to another colour tomorrow |
| Processing time | The time that workers spent on a run: the sum of all attempts of all its steps, including failed attempts. Only runs that succeeded |
| Waiting time | The time from asking a person until the decision. One value for each decision |
| Median, 95th percentile | Half of the values are below the median, 95 of 100 are below the 95th percentile |
| Finished steps | A step counts once per run, however often it was tried. Approvals are not included |
| Retried steps | Steps that needed more than one attempt |
| Duration of a step | The time of the attempt that succeeded, without the pauses between attempts |

## Why there is no average

One run that waited three days for a decision would make the average of a hundred fast runs
meaningless. The median does not have this problem, and the 95th percentile shows the slow end.

For the same reason, processing and waiting are never added up. The first can be improved with
faster hardware, the second cannot.

## What is not shown

The system does not know how long the same work takes by hand, so it does not show saved hours or
saved money.
