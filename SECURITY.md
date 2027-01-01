# Security

Please report a security problem privately, through **Security > Report a vulnerability** on this repository, not in a public issue.

Never commit real keys or passwords. Copy `.env.example` to `.env`, which git ignores, and run `gitleaks detect --source .` before you push.
