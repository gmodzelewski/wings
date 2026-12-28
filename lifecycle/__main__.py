import argparse
import subprocess
import sys

import yaml

from . import bootstrap, demo, models, profile
from .cluster import run
from .ownership import Inventory


def arguments():
    parser = argparse.ArgumentParser(prog="wings")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "plan", "install", "prepare", "check", "uninstall", "reset", "backup"):
        command = commands.add_parser(name)
        command.add_argument("--profile", choices=["minimal", "presentation"], default="presentation")
        if name in ("install", "reset"):
            command.add_argument("--prepare", action="store_true")
            command.add_argument("--skip-llm", action="store_true", help="Leave the provisioned model untouched")
        if name == "uninstall":
            command.add_argument("--all", action="store_true", help="Also remove WINGS build cache")
        if name == "reset":
            command.add_argument("--select-models", action="store_true")
        if name == "backup":
            command.add_argument("action", choices=["start", "stop"])
    return parser.parse_args()


def inspect(state):
    print(run("oc", "whoami", "--show-server"))
    print(run("oc", "get", "nodes"))
    print(run("oc", "get", "dsc,dsci"))
    print(run("oc", "get", "inferenceservice", "-A"))
    if state.data:
        summary = {k: state.data.get(k) for k in ("project", "config", "completed", "evaluation")}
        summary["releases"] = list(state.data["releases"])
        summary["inventory"] = len(state.data["entries"])
        print(yaml.safe_dump(summary))
    else:
        print("No inventory")


def main():
    args = arguments()
    config = profile.load(args.profile)
    if args.command == "plan":
        print(yaml.safe_dump(dict(**config, stages=list(profile.stages(config)))))
        return
    if args.command == "backup":
        models.backup(args.action)
        return
    installing = args.command in ("install", "reset")
    if installing:
        if args.skip_llm and args.prepare:
            raise ValueError("--prepare controls the backup model. Omit --skip-llm or --prepare.")
        bootstrap.preflight(config)
    state = Inventory(config["project"], initialize=installing)
    if args.command == "inspect":
        inspect(state)
    elif args.command == "uninstall":
        demo.uninstall(state, remove_build=args.all)
    elif installing:
        if args.command == "reset":
            if args.select_models:
                models.interactive_cleanup(state)
            demo.uninstall(state, remove_build=False)
        demo.install(state, config)
        if args.prepare:
            demo.prepare(state, config["features"])
    else:
        if not state.data or "config" not in state.data:
            raise RuntimeError("No demo installed")
        features = state.data["config"]["features"]
        demo.verify(state, features)
        if args.command == "prepare":
            demo.prepare(state, features)
    print(f"{args.command} complete")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired, yaml.YAMLError) as exc:
        sys.exit(f"WINGS failed: {exc}")
