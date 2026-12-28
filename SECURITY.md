# Security

Found a security problem in the website, the helper or the build? Open an issue that only says you found one, without the details, and we will agree on a private way to send them.

How it is protected today:

- The website has no login, no cookies and no trackers. Its content rules only allow its own files and the three addresses it needs.
- The helper's GitHub token is stored only in Cloudflare, can only open issues in this repository, and has an end date.
- The build job that runs downloaded packages has no right to change the repository. A second, small job saves the result.
- Actions and voice packs are pinned to exact versions and checked.
