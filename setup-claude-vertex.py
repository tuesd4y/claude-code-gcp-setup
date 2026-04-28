#!/usr/bin/env python3
"""
Setup script for Claude Code with GCP Vertex AI.

This script configures your macOS environment to use Claude Code via Google Cloud
Vertex AI. It creates a dedicated gcloud configuration to avoid interfering with
your default profile.

Usage:
    python3 setup-claude-vertex.py          # Configure Vertex AI
    python3 setup-claude-vertex.py --undo   # Revert to standard Claude Code
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path


GCLOUD_CONFIG_NAME = "claude-code"
ZSHRC_PATH = Path.home() / ".zshrc"
CLAUDE_SETTINGS_PATH = Path.home() / ".claude" / "settings.json"
SETUP_COMMENT = "# claude-code-vertex-setup"

SCRIPT_DIR = Path(__file__).resolve().parent
MOBILECONFIG_TEMPLATE_PATH = SCRIPT_DIR / "Claude.mobileconfig.template"
MOBILECONFIG_OUTPUT_PATH = SCRIPT_DIR / "Claude.mobileconfig"

ENV_VARS = {
    "CLAUDE_CODE_USE_VERTEX": "1",
    "CLOUDSDK_ACTIVE_CONFIG_NAME": GCLOUD_CONFIG_NAME,
    "CLOUD_ML_REGION": "global",
}


def run_cmd(cmd, capture=True, env=None):
    """Run a shell command and return the result."""
    merged_env = {**os.environ, **(env or {})}
    result = subprocess.run(
        cmd,
        shell=True,
        capture_output=capture,
        text=True,
        env=merged_env,
    )
    return result


def print_header(text):
    """Print a section header."""
    print(f"\n{'=' * 60}")
    print(f"  {text}")
    print(f"{'=' * 60}\n")


def print_step(text):
    """Print a step indicator."""
    print(f"-> {text}")


def print_warn(text):
    """Print a warning message."""
    print(f"   [!] {text}")


def print_ok(text):
    """Print a success message."""
    print(f"   [OK] {text}")


def prompt_yes_no(question, default=True):
    """Prompt user for yes/no answer."""
    suffix = " [Y/n]: " if default else " [y/N]: "
    while True:
        response = input(question + suffix).strip().lower()
        if not response:
            return default
        if response in ("y", "yes"):
            return True
        if response in ("n", "no"):
            return False
        print("Please enter 'y' or 'n'.")


def check_claude_settings():
    """Check for and remove apiKeyHelper from Claude settings if present."""
    if not CLAUDE_SETTINGS_PATH.exists():
        return True

    print_step("Checking Claude settings for conflicting configuration...")

    try:
        settings = json.loads(CLAUDE_SETTINGS_PATH.read_text())
    except (json.JSONDecodeError, IOError) as e:
        print_warn(f"Could not read {CLAUDE_SETTINGS_PATH}: {e}")
        return True

    if "apiKeyHelper" not in settings:
        print_ok("No conflicting apiKeyHelper found.")
        return True

    helper_value = settings["apiKeyHelper"]
    print(f"\n   Found apiKeyHelper in Claude settings:")
    print(f"   {helper_value}")
    print()
    print("   This conflicts with Vertex AI authentication and must be removed.")

    if not prompt_yes_no("   Remove apiKeyHelper from settings?"):
        print_warn("Cannot proceed with apiKeyHelper configured.")
        return False

    del settings["apiKeyHelper"]
    CLAUDE_SETTINGS_PATH.write_text(json.dumps(settings, indent=2) + "\n")
    print_ok("Removed apiKeyHelper from Claude settings.")
    return True


def check_gcloud_installed():
    """Check if gcloud CLI is installed."""
    print_step("Checking for gcloud CLI...")
    result = run_cmd("which gcloud")
    if result.returncode != 0:
        print_warn("gcloud CLI is not installed.")
        print("\nPlease install the Google Cloud SDK:")
        print("  brew install --cask google-cloud-sdk")
        print("\nOr visit: https://cloud.google.com/sdk/docs/install")
        return False
    print_ok(f"Found gcloud at {result.stdout.strip()}")
    return True


def is_vertexai_project(project_id):
    """Check if a project name suggests Vertex AI usage (matches 'vertexai' or 'vertex-ai')."""
    normalized = project_id.lower().replace("-", "")
    return "vertexai" in normalized


def get_gcloud_projects():
    """Get list of accessible GCP projects, prioritizing vertexai matches."""
    print_step("Fetching your GCP projects...")
    result = run_cmd("gcloud projects list --format='value(projectId)'")
    if result.returncode != 0:
        print_warn("Failed to list projects. You may need to run: gcloud auth login")
        return ([], [])
    projects = [p.strip() for p in result.stdout.strip().split("\n") if p.strip()]

    # Sort: vertexai matches first, then alphabetically
    vertexai_projects = sorted([p for p in projects if is_vertexai_project(p)])
    other_projects = sorted([p for p in projects if not is_vertexai_project(p)])

    return vertexai_projects, other_projects


MAX_PROJECTS_SHOWN = 20


def select_project(project_tuple):
    """Let user select a project, prioritizing ones with 'vertexai' in the name."""
    if not project_tuple or project_tuple == ([], []):
        print_warn("No projects found. Please enter a project ID manually.")
        project_id = input("Enter GCP project ID: ").strip()
        return project_id if project_id else None

    vertexai_projects, other_projects = project_tuple
    total_count = len(vertexai_projects) + len(other_projects)

    # Build display list: all vertexai projects, then fill remaining slots with others
    display_projects = list(vertexai_projects)
    remaining_slots = MAX_PROJECTS_SHOWN - len(display_projects)
    if remaining_slots > 0:
        display_projects.extend(other_projects[:remaining_slots])

    print(f"\nFound {total_count} project(s).")
    if total_count > MAX_PROJECTS_SHOWN:
        print(f"  (Showing top {MAX_PROJECTS_SHOWN}; projects with 'vertexai' prioritized)\n")
    elif vertexai_projects:
        print("  (Projects with 'vertexai' in name are listed first)\n")
    else:
        print()

    for i, project in enumerate(display_projects, 1):
        marker = " *" if is_vertexai_project(project) else ""
        print(f"  [{i}] {project}{marker}")

    print(f"\n  [0] Enter a different project ID")

    while True:
        try:
            choice = input("\nSelect a project number: ").strip()
            if not choice:
                if vertexai_projects:
                    # Default to first vertexai project
                    return display_projects[0]
                continue

            choice_num = int(choice)
            if choice_num == 0:
                project_id = input("Enter GCP project ID: ").strip()
                return project_id if project_id else None
            if 1 <= choice_num <= len(display_projects):
                return display_projects[choice_num - 1]
            print(f"Please enter a number between 0 and {len(display_projects)}.")
        except ValueError:
            print("Please enter a valid number.")


def check_vertex_api(project_id):
    """Check if Vertex AI API is enabled on the project."""
    print_step(f"Checking Vertex AI API status for {project_id}...")
    result = run_cmd(
        f"gcloud services list --project={project_id} --filter='NAME:aiplatform.googleapis.com' --format='value(NAME)'"
    )
    if result.returncode != 0 or not result.stdout.strip():
        print_warn("Vertex AI API does not appear to be enabled.")
        print(f"\n   To enable it, run:")
        print(f"   gcloud services enable aiplatform.googleapis.com --project={project_id}")
        print()
        if not prompt_yes_no("Continue anyway?"):
            return False
    else:
        print_ok("Vertex AI API is enabled.")
    return True


def config_exists(config_name):
    """Check if a gcloud configuration exists."""
    result = run_cmd("gcloud config configurations list --format='value(name)'")
    if result.returncode != 0:
        return False
    configs = result.stdout.strip().split("\n")
    return config_name in configs


def setup_gcloud_config(project_id):
    """Create and configure the gcloud configuration."""
    print_step(f"Setting up gcloud configuration '{GCLOUD_CONFIG_NAME}'...")

    if config_exists(GCLOUD_CONFIG_NAME):
        print_ok(f"Configuration '{GCLOUD_CONFIG_NAME}' already exists.")
    else:
        result = run_cmd(f"gcloud config configurations create {GCLOUD_CONFIG_NAME}")
        if result.returncode != 0:
            print_warn(f"Failed to create configuration: {result.stderr}")
            return False
        print_ok(f"Created configuration '{GCLOUD_CONFIG_NAME}'.")

    # Set the project in the configuration
    result = run_cmd(
        f"gcloud config set project {project_id} --configuration={GCLOUD_CONFIG_NAME}"
    )
    if result.returncode != 0:
        print_warn(f"Failed to set project: {result.stderr}")
        return False
    print_ok(f"Set project to {project_id}.")

    return True


def check_adc_credentials():
    """Check if valid application-default credentials already exist."""
    print_step("Checking for existing application-default credentials...")

    # Try to get an access token using existing ADC credentials
    result = run_cmd("gcloud auth application-default print-access-token 2>/dev/null")
    if result.returncode == 0 and result.stdout.strip():
        print_ok("Valid application-default credentials found.")
        return True

    print_warn("No valid application-default credentials found.")
    return False


def run_adc_login():
    """Run application-default login with the claude-code configuration."""
    print_step("Running application-default login...")

    print("\n   A browser window will open for authentication.")
    print()
    print("   IMPORTANT: You must check ALL permission checkboxes when prompted!")
    print("   The Google consent screen will ask for access to cloud services.")
    print("   Claude Code needs these permissions to call Vertex AI APIs.")
    print()

    input("   Press Enter to open the browser...")

    # Run ADC login with our configuration active
    env = {"CLOUDSDK_ACTIVE_CONFIG_NAME": GCLOUD_CONFIG_NAME}
    result = run_cmd("gcloud auth application-default login", capture=False, env=env)

    if result.returncode != 0:
        print_warn("ADC login may have failed or been cancelled.")
        return False

    print_ok("Application-default credentials configured.")
    return True


def find_existing_export(content, var_name):
    """Find an existing export line for a variable and return (line_num, full_line, value)."""
    pattern = rf"^\s*export\s+{re.escape(var_name)}\s*=\s*(.+)$"
    for i, line in enumerate(content.split("\n")):
        match = re.match(pattern, line)
        if match:
            # Extract the value, handling quotes
            value = match.group(1).strip()
            # Remove trailing comments for comparison
            value = re.sub(r"\s*#.*$", "", value).strip()
            # Remove surrounding quotes if present
            if (value.startswith('"') and value.endswith('"')) or (
                value.startswith("'") and value.endswith("'")
            ):
                value = value[1:-1]
            return (i, line, value)
    return None


def update_zshrc(project_id):
    """Update ~/.zshrc with the required environment variables."""
    print_step(f"Updating {ZSHRC_PATH}...")

    # Read existing content
    if ZSHRC_PATH.exists():
        content = ZSHRC_PATH.read_text()
    else:
        content = ""
        print_ok(f"Creating new {ZSHRC_PATH}")

    # Prepare all variables including the project-specific one
    all_vars = {**ENV_VARS, "ANTHROPIC_VERTEX_PROJECT_ID": project_id}

    lines = content.split("\n")
    changes_made = []
    lines_to_append = []

    for var_name, new_value in all_vars.items():
        existing = find_existing_export(content, var_name)

        if existing:
            line_num, full_line, old_value = existing
            if old_value == new_value:
                print_ok(f"{var_name} already set correctly.")
                continue

            print(f"\n   Found existing {var_name}:")
            print(f"   Current: {old_value}")
            print(f"   New:     {new_value}")

            if prompt_yes_no(f"   Replace {var_name}?"):
                # Replace the line in place
                new_line = f"export {var_name}={new_value}  {SETUP_COMMENT}"
                lines[line_num] = new_line
                changes_made.append(f"Updated {var_name}")
            else:
                print(f"   Skipped {var_name}.")
        else:
            # Variable not found, will append
            new_line = f"export {var_name}={new_value}  {SETUP_COMMENT}"
            lines_to_append.append(new_line)
            changes_made.append(f"Added {var_name}")

    # Append new lines if any
    if lines_to_append:
        # Add a blank line before our additions if file doesn't end with one
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend(lines_to_append)

    # Write back if changes were made
    if changes_made:
        new_content = "\n".join(lines)
        # Ensure file ends with newline
        if not new_content.endswith("\n"):
            new_content += "\n"
        ZSHRC_PATH.write_text(new_content)
        for change in changes_made:
            print_ok(change)
    else:
        print_ok("No changes needed to ~/.zshrc")

    return True


def generate_mobileconfig(project_id):
    """Render Claude.mobileconfig from the template with the project ID substituted."""
    print_step(f"Generating {MOBILECONFIG_OUTPUT_PATH.name} for Claude Desktop...")

    if not MOBILECONFIG_TEMPLATE_PATH.exists():
        print_warn(f"Template not found at {MOBILECONFIG_TEMPLATE_PATH}; skipping.")
        return True

    template = MOBILECONFIG_TEMPLATE_PATH.read_text()
    if "{{PROJECT_ID}}" not in template:
        print_warn("Template has no {{PROJECT_ID}} placeholder; writing as-is.")

    MOBILECONFIG_OUTPUT_PATH.write_text(template.replace("{{PROJECT_ID}}", project_id))
    print_ok(f"Wrote {MOBILECONFIG_OUTPUT_PATH}")
    return True


def remove_mobileconfig():
    """Delete the generated Claude.mobileconfig if present."""
    if not MOBILECONFIG_OUTPUT_PATH.exists():
        return True
    print_step(f"Removing generated {MOBILECONFIG_OUTPUT_PATH.name}...")
    MOBILECONFIG_OUTPUT_PATH.unlink()
    print_ok(f"Deleted {MOBILECONFIG_OUTPUT_PATH}")
    return True


# All variables that should be managed (commented/uncommented) by undo
ALL_MANAGED_VARS = [
    "CLAUDE_CODE_USE_VERTEX",
    "CLOUDSDK_ACTIVE_CONFIG_NAME",
    "CLOUD_ML_REGION",
    "ANTHROPIC_VERTEX_PROJECT_ID",
]


def undo_zshrc():
    """Comment out the Vertex AI environment variables in ~/.zshrc."""
    print_step(f"Commenting out Vertex AI variables in {ZSHRC_PATH}...")

    if not ZSHRC_PATH.exists():
        print_warn(f"{ZSHRC_PATH} does not exist. Nothing to undo.")
        return True

    content = ZSHRC_PATH.read_text()
    lines = content.split("\n")
    changes_made = []

    for var_name in ALL_MANAGED_VARS:
        # Match both commented and uncommented export lines for this variable
        pattern = rf"^(\s*)(export\s+{re.escape(var_name)}\s*=.*)$"
        for i, line in enumerate(lines):
            match = re.match(pattern, line)
            if match:
                indent, export_part = match.groups()
                # Check if already commented
                if not line.strip().startswith("#"):
                    lines[i] = f"{indent}# {export_part}"
                    changes_made.append(f"Commented out {var_name}")
                break

    if changes_made:
        new_content = "\n".join(lines)
        if not new_content.endswith("\n"):
            new_content += "\n"
        ZSHRC_PATH.write_text(new_content)
        for change in changes_made:
            print_ok(change)
    else:
        print_ok("No Vertex AI variables found to comment out.")

    return True


def print_undo_summary():
    """Print summary after undo operation."""
    print_header("Undo Complete!")

    print("The Vertex AI environment variables have been commented out.")
    print()
    print("Next steps:")
    print("  1. Apply the changes:")
    print(f"     source {ZSHRC_PATH}")
    print()
    print("  2. Or open a new terminal window")
    print()
    print("  3. Claude Code will now use the standard Anthropic API")
    print()
    print("To re-enable Vertex AI, run this script again without --undo.")
    print()


def print_summary(project_id):
    """Print final summary and next steps."""
    print_header("Setup Complete!")

    print("Configuration summary:")
    print(f"  - GCP Project: {project_id}")
    print(f"  - gcloud config: {GCLOUD_CONFIG_NAME}")
    print(f"  - Region: global")
    print()

    print("Next steps:")
    print("  1. Apply the environment changes:")
    print(f"     source {ZSHRC_PATH}")
    print()
    print("  2. Or open a new terminal window")
    print()
    print("  3. Verify the setup by running:")
    print("     claude")
    print()

    if MOBILECONFIG_OUTPUT_PATH.exists():
        print("Claude Desktop configuration profile generated:")
        print(f"     {MOBILECONFIG_OUTPUT_PATH}")
        print("  Double-click the file, then approve it under")
        print("  System Settings > General > Device Management.")
        print()

    print("To revert to standard Claude Code (non-Vertex), run:")
    print("     python3 setup-claude-vertex.py --undo")
    print()


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Setup Claude Code with GCP Vertex AI"
    )
    parser.add_argument(
        "--undo",
        action="store_true",
        help="Revert to standard Claude Code by commenting out Vertex AI variables",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    if args.undo:
        print_header("Claude Code + GCP Vertex AI - Undo")
        undo_zshrc()
        remove_mobileconfig()
        print_undo_summary()
        return 0

    print_header("Claude Code + GCP Vertex AI Setup")
    print("   Tip: Run with --undo to revert to standard Claude Code\n")

    # Check for conflicting Claude settings (e.g., from Unbound)
    if not check_claude_settings():
        return 1

    # Check prerequisites
    if not check_gcloud_installed():
        return 1

    # Get and select project
    projects = get_gcloud_projects()
    project_id = select_project(projects)
    if not project_id:
        print_warn("No project selected. Exiting.")
        return 1

    print(f"\n   Selected project: {project_id}\n")

    # Check Vertex AI API
    if not check_vertex_api(project_id):
        return 1

    # Setup gcloud configuration
    if not setup_gcloud_config(project_id):
        return 1

    # Check for existing ADC credentials, run login if needed
    if check_adc_credentials():
        if not prompt_yes_no("Re-authenticate anyway?", default=False):
            print_ok("Using existing credentials.")
        else:
            if not run_adc_login():
                if not prompt_yes_no("Continue without new ADC login?", default=False):
                    return 1
    else:
        if not run_adc_login():
            if not prompt_yes_no("Continue without ADC login?", default=False):
                return 1

    # Update shell configuration
    if not update_zshrc(project_id):
        return 1

    # Generate Claude Desktop mobileconfig from template
    generate_mobileconfig(project_id)

    # Print summary
    print_summary(project_id)

    return 0


if __name__ == "__main__":
    sys.exit(main())
