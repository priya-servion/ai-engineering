# ACD routing and skills

_Sample training content written for the FDE capstone. Not official NICE documentation: check the CXone help center before using it on a project._

## Skills
A skill is the routing unit of the ACD: every contact is queued on exactly one skill, and agents
receive contacts for the skills they are assigned to. Create one skill per combination of channel,
language and type of work, for example "Voice - Billing - EN" and "Chat - Billing - EN". Keep the
number of skills small enough that each one has enough agents to answer quickly; very small skills
make service levels unstable.

## Skill proficiency
Agents can have a proficiency per skill (1 is the highest). Use proficiency to send contacts first to
the best qualified agents and only overflow to others when they are busy. A bilingual team usually gets
one skill per language with proficiency reflecting how well each agent speaks it.

## Points of contact
A point of contact is the entry point of a contact: a phone number, a chat entry point or an email
address. It starts a Studio script, and the script decides which skill the contact goes to. Document
every point of contact with its script and target skills in the solution design.

## Priority and service level
Each skill has an initial priority and can increase priority the longer a contact waits. Set the
service level goal per skill, for example 80 % answered within 20 seconds for voice. Contacts from VIP
customers can enter a separate skill with a higher priority instead of changing the priority of all
contacts.

## Overflow
When the wait time or the number of contacts in queue for a skill passes a threshold, the script can
move the contact to an overflow skill or offer a callback. Overflow rules should be agreed with the
business, because they change which team handles which customers.

## Teams and agent states
Agents belong to teams, and teams carry default settings such as unavailable codes and the
after-contact work time. Agree the list of unavailable codes (break, training, meeting) with workforce
management, because reports and schedule adherence depend on them.
