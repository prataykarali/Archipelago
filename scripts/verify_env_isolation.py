#!/usr/bin/env python3
"""Verify strict isolation between archipelago-sigir and archipelago-blue."""
import argparse, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", choices=["blue", "sigir"], required=True)
    args = ap.parse_args()
    errors = []

    rc, branch = subprocess.getstatusoutput(f"git -C '{ROOT}' rev-parse --abbrev-ref HEAD")
    branch = branch.strip()
    if rc != 0 or branch != args.env:
        errors.append(f"Expected branch '{args.env}', got '{branch}'")

    hook = ROOT / ".git" / "hooks" / "pre-push"
    if not hook.exists() or not os.access(hook, os.X_OK):
        errors.append(f"Missing or non-executable hook: {hook}")

    vproj = ROOT / ".vercel" / "project.json"
    if vproj.exists():
        txt = vproj.read_text(errors="ignore")
        if args.env == "blue" and ("archipelago-sigir" in txt or "prj_BjRCpNfUItbG8BO26CIQbPhP1oi9" in txt):
            errors.append(f"Contaminated .vercel/project.json in blue: {txt.strip()}")
        if args.env == "sigir" and ("archipelago-blue" in txt or "prj_UX7oVIYxkdB3YpWMI0UElh7TnvDo" in txt):
            errors.append(f"Contaminated .vercel/project.json in sigir: {txt.strip()}")

    for rel in ("ui/chat/landing.html", "host_inference/ui/landing.html", "host_inference/ui/library.html"):
        page = ROOT / rel
        if page.exists():
            ltxt = page.read_text(errors="ignore")
            if args.env == "blue" and "archipelago-sigir.vercel.app" in ltxt:
                errors.append(f"Cross-domain bleed: {rel} in blue references archipelago-sigir.vercel.app")
            if args.env == "sigir" and "archipelago-blue.vercel.app" in ltxt:
                errors.append(f"Cross-domain bleed: {rel} in sigir references archipelago-blue.vercel.app")

    if errors:
        print(f"FAIL [{args.env}]:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    print(f"PASS [{args.env}]: branch={branch}, hook=OK, isolation=CLEAN")


if __name__ == "__main__":
    main()
