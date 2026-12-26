# Git and deployment identity

The canonical GitHub account for this repository is `fanboysfc-cmyk`.

Repository-local Git identity must use the account's GitHub noreply address:

```text
304024950+fanboysfc-cmyk@users.noreply.github.com
```

This prevents Vercel and GitHub from rejecting deployment commits because the commit email does not match an account-owned email.

Do not use the Copilot noreply address as the repository commit identity.
