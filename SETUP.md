# Setup manual

## What you get
| Section | Made by | Includes private and org work |
|---|---|---|
| Activity graph (90 days) | scripts/generate.py | Yes, as daily counts |
| Languages | scripts/generate.py | Yes, repos with your commits on the default branch |
| Stats card | github-readme-stats-action | Yes, subject to what the card counts |
| 3D graph | github-profile-3d-contrib | Yes, as counts |
| Coding time | waka-readme | Whatever your editor sends to WakaTime |

## Before you start
The images are public. They show totals and language names from private and
organization repos. Check that your university, lab or employer allows this, and
that their policy permits a personal access token with access to their code.

## 1. Profile repository
Create a PUBLIC repo named `abror-mamataliev` (or open the existing one).
Copy in these files, keeping the folders:

    README.md
    scripts/generate.py
    .github/workflows/profile.yml

If you added `.github/workflows/profile-3d.yml` earlier, delete it.
If you already have a README, merge the two.

## 2. GitHub token
1. GitHub > Settings > Developer settings > Personal access tokens > Tokens (classic).
2. Generate a new token. Scopes: `repo`, `read:user`, `read:org`. Set an expiry (e.g. 90 days).
3. For orgs using SAML single sign-on: on the token list, choose **Configure SSO** and authorize each org.
   Some orgs block classic tokens or need owner approval; their data will then be missing.
4. In the profile repo: Settings > Secrets and variables > Actions > New repository secret.
   Name `ACTIVITY_TOKEN`, value = the token.

Note: `repo` grants read AND write access to your private repos. Never commit the
token, do not add other collaborators to the profile repo, and revoke it if exposed.
The workflow pins third-party actions to specific commits; review before updating them.

## 3. WakaTime
1. Sign up at https://wakatime.com and install the plugin in your editors
   (VS Code, JetBrains, terminal and so on).
2. Copy your API key from https://wakatime.com/api-key
3. Add it as a repository secret named `WAKATIME_API_KEY`.
Only time tracked after installing the plugin appears.

## 4. Contribution settings
On your profile page, above the contribution calendar, open **Contribution settings**
and enable **Private contributions**.
Commits count only if their author email is added to your GitHub account.

## 5. Run
1. Settings > Actions > General > Workflow permissions: select **Read and write**.
2. Actions > Update profile > Run workflow.
3. Open your profile. GitHub may cache images for a few minutes.

It then runs daily.

## Customizing
In `scripts/generate.py`: `ACTIVITY_DAYS`, `TOP_LANGUAGES`, `EXCLUDE`, colors.

## Troubleshooting
| Problem | Fix |
|---|---|
| HTTP 401 | Token expired or secret name is wrong |
| `warning: ... FORBIDDEN` in logs | An org has not authorized the token |
| Private work missing | Check scopes, SSO authorization and commit email |
| Stats card step fails | Often a rate limit; rerun later |
| WakaTime section empty | Check the key, the README markers, and that time has been tracked |
| Broken images before first run | Normal; files are created by the workflow |
| Scheduled runs stop | GitHub can disable schedules in inactive repos; re-enable in Actions |
