# Chief of Staff: the configuration contract

Moved here word for word from SKILL.md's "Configuration contract" in 2.6.0, to keep SKILL.md under the 8,000-byte
limit when the forward inventory and execution time were added. SKILL.md keeps the section's heading, where the
config lives and a pointer; binding rule 1 (no preferences, no work) stays in SKILL.md.

This skill is generic and publishable; the config is neither. If the config is
missing, STOP and say so — chief-of-staff work without the principal's
preferences is guessing, and guessing with someone's calendar is how trust is
lost. Never hardcode a preference this skill says belongs in config.

Create the file by copying `preferences.example.json` and replacing its
synthetic defaults. The shipped
example contains no people, organizations, or account details.
