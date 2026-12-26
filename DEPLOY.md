# Release runbook

Private review only. No account, infrastructure, billing, domain, publication or uptime has been arranged. Complete before 27 December 2026 at 23:59 IST if proceeding.

1. Review the source and Git history. The delivery ZIP includes a repository bundle. From the extracted folder, run `git clone twiggy.bundle ../twiggy-reviewed` and work in that clone. This preserves the original dates. Inspect `git log --stat` and `git status --ignored`. Keep .env, data, tokens, DBs, logs and temporary files out of commits. Use your own Git identity for personal changes. Update the AI log.
2. Only after deciding to publish, authenticate locally with GitHub CLI and verify the active account. From the reviewed clone run `gh repo create deeksha0306/twiggy-genie --public --source=. --remote=origin --push` only if the account and available name are correct. Verify visibility signed out. No repo URL is claimed here.
3. Prefer an existing always-on Linux server with Docker Compose, HTTPS and a backed-up persistent volume. Point an owned hostname at the server. Set PUBLIC_HOST in .env to that exact hostname without scheme. Run `docker compose up -d --build` and `docker compose ps`. The named volume must be writable by UID 10001. Keep one instance. Do not use down -v. Verify the user survives a restart. Keep port 8000 local. Configure an HTTPS reverse proxy preserving Host, Authorization and streaming. Example Caddyfile after replacing the domain:

```
food.example.org {
    reverse_proxy 127.0.0.1:8000 {
        flush_interval -1
    }
}
```

4. Alternatively, after cost approval, use a paid Render Docker web service with a persistent disk mounted at /var/data. Set PUBLIC_HOST to the assigned hostname, DB to /var/data/twiggy.db, health path /health and use the platform PORT. Confirm write access and HTTPS after deploy. [Render free limits](https://render.com/docs/free) include sleep after 15 minutes and loss of local SQLite on sleep or restart. Free Postgres expires after 30 days and would also require a code migration. [Persistent disks](https://render.com/docs/disks) require paid services and a single instance.
5. Enable appropriate edge request limits on signup, login, eval creation and chat. Keep the evaluator route reachable. Use disposable test data. From a different network run `python probe.py https://YOUR-HOST` and `python browser_test.py https://YOUR-HOST` with Playwright installed. The probe creates an eval user, connects to /mcp, lists tools and checks valid and invalid calls. Also check a missing bearer returns 401, sign up in incognito, reload a cart, place and cancel, and repeat after a restart. Replace pending links in ACCEPTANCE.md only after verifying.
6. Keep the instance, disk, DNS, TLS and billing active through at least 1 February 2027 IST. Monitor /health and periodic authenticated smoke checks, review storage, retain backups, avoid deployments during judging and verify recovery. No uptime guarantee. Docker, Windows, hosting and public network behavior were not tested in this environment.
