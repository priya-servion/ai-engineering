# Queue callback

_Sample training content written for the FDE capstone. Not official NICE documentation: check the CXone help center before using it on a project._

## When to offer a callback
Offer a callback when the estimated wait time for the skill is above an agreed threshold, for example
two minutes, instead of keeping the caller on hold. The customer keeps their place in the queue and is
called back when an agent becomes available.

## Collecting the number
Confirm the caller ID as callback number or let the caller enter another number. Validate the format
and repeat the number back before confirming the callback.

## Routing the callback
The callback is queued on the same skill as the original call, or on a dedicated callback skill if
callbacks should be reported separately. Decide what happens when the customer does not answer the
callback: how many retries, after how many minutes, and when the request is closed.

## Hours of operation
Only offer callbacks that can be completed before closing time. Near the end of the day the script
should stop offering callbacks or schedule them for the next business day.

## Reporting
Track offered, accepted, completed and failed callbacks per skill. Compare abandon rates before and
after introducing callbacks to show the effect.
