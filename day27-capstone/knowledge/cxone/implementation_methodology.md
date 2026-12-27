# Implementation methodology

_Sample training content written for the FDE capstone. Not official NICE documentation: check the CXone help center before using it on a project._

## Discovery
Run discovery workshops per area: channels and volumes, routing, IVR, integrations, workforce
management, quality, reporting, security. Collect current call flows, volumes per hour, agent numbers,
team structure, and the systems to integrate.

## Solution design
Write a solution design document: points of contact, scripts, skills and routing, integrations,
WEM and quality setup, reports, security and compliance. List open questions and decisions with owners.
The customer signs off the design before the build starts.

## Build and configuration
Configure in a test environment first: skills, teams, users, hours of operation, scripts, integrations,
dashboards. Track every configuration item in a checklist with its owner and status.

## Testing
Test per area with test cases from the design, then run user acceptance testing with the customer's
agents and supervisors. Include failure cases: closed hours, overflow, integration timeouts.

## Training and go-live
Train agents, supervisors and administrators before go-live. Plan the cut-over of phone numbers, a
rollback plan, and extra support during the first weeks (hypercare).

## Hypercare
During hypercare, watch service levels, error logs and agent feedback daily, and fix routing or script
issues quickly. Hand over to support with documentation of the final configuration.
