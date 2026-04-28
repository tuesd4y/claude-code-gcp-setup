# Claude Code on GCP Vertex AI Setup

A setup script for macOS users who want to use [Claude Code](https://docs.anthropic.com/en/docs/claude-code) via Google Cloud Vertex AI.

See the [official Vertex AI documentation](https://code.claude.com/docs/en/google-vertex-ai) for full details.

## What it does

1. Creates an isolated gcloud configuration (`claude-code`) so it doesn't interfere with your default profile
2. Helps you select a GCP project (prioritizes projects with "vertexai" / "vertex-ai" in the name)
3. Checks if Vertex AI API is enabled
4. Configures application-default credentials
5. Adds required environment variables to `~/.zshrc`
6. Generates a `Claude.mobileconfig` profile for the Claude Desktop app with your project ID pre-filled

## Prerequisites

- macOS with Python 3 (system default)
- [Google Cloud SDK](https://cloud.google.com/sdk/docs/install) (`gcloud` CLI)
- A GCP project with Vertex AI API enabled and Claude model access

## Usage

Clone and run:

```bash
git clone https://github.com/tuesd4y/claude-code-gcp-setup.git
cd claude-code-gcp-setup
python3 setup-claude-vertex.py
```

## Environment variables configured

```bash
CLAUDE_CODE_USE_VERTEX=1
CLOUDSDK_ACTIVE_CONFIG_NAME=claude-code
CLOUD_ML_REGION=global
ANTHROPIC_VERTEX_PROJECT_ID=<your-project>
```

## Claude Desktop profile

The script also writes `Claude.mobileconfig` next to itself, rendered from
`Claude.mobileconfig.template` with your selected GCP project ID. This profile
points the **Claude Desktop** app at Vertex AI (it's separate from the CLI).

Install it with one of:

- **Double-click** `Claude.mobileconfig` in Finder, then approve it under
  `System Settings` → `General` → `Device Management` (older macOS:
  `Privacy & Security` → `Profiles`).
- **From the shell:**

  ```bash
  sudo profiles install -path ./Claude.mobileconfig
  ```

The profile is registered under `com.anthropic.claudefordesktop`. Quit and
relaunch Claude Desktop afterwards. See [`CLAUDE_DESKTOP.md`](./CLAUDE_DESKTOP.md)
for prerequisites, region / model selection, and MDM rollout.

## Undo

To disable Vertex AI mode and revert to standard Claude Code:

```bash
python3 setup-claude-vertex.py --undo
```

This comments out the environment variables in your `~/.zshrc` and deletes the
generated `Claude.mobileconfig`. To also remove the installed Claude Desktop
profile:

```bash
sudo profiles remove -identifier com.anthropic.claudefordesktop
```
