# IVR design with Studio scripts

_Sample training content written for the FDE capstone. Not official NICE documentation: check the CXone help center before using it on a project._

## What Studio does
Studio is the visual tool for the scripts behind points of contact. A script plays prompts, collects
input, checks hours of operation, looks up data through APIs and finally routes the contact to a skill.
Keep business rules (which menu leads where) in the script and reusable parts in subscripts.

## Menu design
Keep the main menu to four or five options and put the most frequent reason first. Offer the option to
repeat the menu and a way to reach an agent. Collect a customer or account number early if the agent
needs it, so it can be shown on the agent screen.

## Hours of operation and holidays
Every script should check the hours of operation profile before queuing a contact. Outside the hours
play a closed message, offer a callback or voicemail, or route to an after-hours team. Holidays are
part of the hours of operation profile and need a yearly review.

## Self-service and data lookups
A script can call a REST API (for example a CRM or an order system) to identify the caller and offer
self-service such as order status. Set a timeout on every lookup and a fallback path that routes to an
agent when the lookup fails, so a slow back end does not leave callers in silence.

## Testing scripts
Test every menu path, the closed path, holidays, and what happens when an API lookup fails or times
out. Keep a test number per environment and a list of test cases in the UAT plan.
