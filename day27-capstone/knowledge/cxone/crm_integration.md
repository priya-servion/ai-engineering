# CRM integration

_Sample training content written for the FDE capstone. Not official NICE documentation: check the CXone help center before using it on a project._

## Agent integrations
CXone offers agent integrations for common CRMs such as Salesforce, ServiceNow and Microsoft Dynamics.
The agent works inside the CRM, and the integration shows contact controls and screen pops there.
Check which CRM edition and version the customer uses and whether the integration supports it.

## Screen pop
When a contact arrives, look up the customer in the CRM by phone number, email or an account number
collected in the IVR, and open the matching record. If there are several matches, show a search result;
if there is none, open a new record form.

## Activity logging
Log every contact as an activity in the CRM with the channel, time, duration, skill and the disposition
chosen by the agent. Agree which fields are mandatory with the CRM owner.

## Data lookups from scripts
Studio scripts can call the CRM API to identify the caller before routing, for example to route VIP
customers to a priority skill. Use a service account with the smallest set of permissions, store the
credentials securely, and handle timeouts with a fallback route.

## Testing the integration
Test screen pop with known, unknown and duplicate customers, activity logging for every channel, and
behaviour when the CRM is slow or unavailable.
