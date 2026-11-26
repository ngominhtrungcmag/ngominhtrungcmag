# Profile automation

The profile uses checked-in SVG images, official GitHub API data, and local Devicon assets. No external statistics image service is required.

## Refresh
- Open **Actions → Refresh GitHub profile → Run workflow**.
- The workflow also runs every 12 hours (17 minutes past 00:00 and 12:00 UTC).
- It uses the repository-scoped `GITHUB_TOKEN` and writes only README.md and assets/generated/.
- No PAT is required. If GitHub GraphQL or a release request fails, the affected content is retained and the run reports a warning/failure.
- Statistics count non-fork public repositories owned by the profile user, stars on those repositories, followers, and the GitHub-visible contribution calendar. No private repository details are published.

## Configure blog posts
1. Find your published personal site's RSS or Atom feed URL (HTTPS).
2. In **Settings → Secrets and variables → Actions → Variables**, create a repository variable named `BLOG_FEED_URL` with that URL.
3. Run **Refresh GitHub profile** manually, or wait for the next scheduled run.

The feed should be public. The first five unique entries in feed order are used. If the feed is unavailable or invalid, the last successful list remains. No blog URL is guessed.

## Local check

```sh
python3 scripts/update_profile.py --self-test
```

For a local live refresh, set a suitably scoped GitHub token in `GH_TOKEN` and optionally `BLOG_FEED_URL`, then run `python3 scripts/update_profile.py`. Never commit credentials.

## Icons
The local icons in `assets/icons` are sourced from [Devicon](https://github.com/devicons/devicon), under the accompanying MIT license; technology logos may be subject to trademark rights.
