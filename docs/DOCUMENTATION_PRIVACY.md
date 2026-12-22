# Kanami documentation privacy

English · [Русский](ru/DOCUMENTATION_PRIVACY.md)

Public materials describe the product and verifiable usage scenarios. Use
clearly synthetic values and placeholders in configuration examples. Preserve
the scenario and result in operational reports in a form that removes
instance-specific details.

Before publishing, review every new commit, pull request description, and
artifact's contents. Exclude real credentials, tokens and keys, environment
file values, private network addresses and hostnames, personal paths, Discord
IDs, private logs, dumps, and settings of specific instances. Public reports
must also omit directions for finding sensitive material in earlier revisions.
Share details only through a private channel approved by the owner.

Removing information from a current file leaves previously published copies
in Git history, forks, caches, and artifacts. If you find such material, raise
it with the owner for a separate assessment. Rewriting history or deleting
refs requires explicit authorization.

A push to Forgejo may publish the entire newly reachable history on GitHub. Keep private branches and the detailed findings register local.

This policy implements REQ-PRIV-01 and REQ-GIT-08 in the
[requirements registry](REQUIREMENTS.md).
