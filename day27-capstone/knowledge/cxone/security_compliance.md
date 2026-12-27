# Security and compliance

_Sample training content written for the FDE capstone. Not official NICE documentation: check the CXone help center before using it on a project._

## Single sign-on and roles
Users sign in with the customer's identity provider through single sign-on. Create roles with only the
permissions a group needs (agent, supervisor, administrator) and review admin access regularly.

## Payment card data
Agents must not hear or see full card numbers in a PCI scope. Pause call and screen recording while card
details are taken, or let the customer enter the card number on the keypad in a secure IVR flow so the
agent never hears it.

## Personal data
Agree what personal data is stored in recordings, transcripts and reports, where it is stored, and how
long it is kept. Configure retention per data type and make sure deletion requests can be handled.

## Integrations and credentials
Integrations use dedicated service accounts with minimal permissions. Store API credentials in a secure
place, rotate them, and never put them in scripts in plain text.

## Audit
Keep an audit trail of configuration changes and administrator actions, and review it after go-live.
