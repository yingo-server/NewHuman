from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

from newhuman.logbus import CHANNELS, LogBus
from newhuman.settings import Settings

BANNER = r"""
  _   _             _   _                      
 | \ | | _____      | | | |_   _ _ __ ___   __ _ _ __  
 |  \| |/ _ \ \ /\ / / | | | | | '_ ` _ \ / _` | '_ \ 
 | |\  |  __/\ V  V /| |_| | |_| | | | | | | (_| | | | |
 |_| \_|\___| \_/\_/  \___/ \___/|_| |_| |_|\__,_|_| |_|
                interactive console  v0.1
"""

ENV_PATH = Path(os.getenv("NEWHUMAN_ENV_FILE", ".env"))

# env key -> (label, secret?)
FIELDS = {
    "OPENAI_BASE_URL": ("api base url", False),
    "OPENAI_API_KEY": ("api key", True),
    "NEWHUMAN_MAIN_MODEL": ("main model", False),
    "NEWHUMAN_POST_MODEL": ("post model", False),
    "NEWHUMAN_EDIT_MODEL": ("edit model", False),
    "NEWHUMAN_MODEL_FALLBACKS": ("fallback models (comma list)", False),
    "NEWHUMAN_THINKING_MAIN": ("main thinking effort", False),
    "NEWHUMAN_THINKING_POST": ("post thinking effort", False),
    "NEWHUMAN_THINKING_EDIT": ("edit thinking effort", False),
    "NEWHUMAN_EDIT_PASSWORD": ("sys_edit password", True),
    "NEWHUMAN_STATE_PATH": ("state file", False),
    "NEWHUMAN_LOG_DIR": ("log dir", False),
    "QQ_APP_ID": ("qq app id", False),
    "QQ_APP_SECRET": ("qq app secret", True),
    "QQ_UNIFIED_ACCOUNT_ID": ("qq unified account id", False),
}


def read_env(path: Path = ENV_PATH) -> dict[str, str]:
    vals: dict[str, str] = {}
    if not path.exists():
        return vals
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            vals[k.strip()] = v
    return vals


def write_env(vals: dict[str, str], path: Path = ENV_PATH) -> None:
    order = [k for k in FIELDS if k in vals]
    order += [k for k in vals if k not in order]
    lines = [f"{k}={vals[k]}" for k in order]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except Exception:
        pass


def mask(v: str) -> str:
    if not v:
        return "(unset)"
    if len(v) <= 8:
        return "*" * len(v)
    return v[:4] + "*" * (len(v) - 8) + v[-4:]


class Console:
    def __init__(self):
        self.env = read_env()
        self.logs = LogBus(self.env.get("NEWHUMAN_LOG_DIR", "data/logs"))
        self.current = "default"
        self.running = True

    # ---------- helpers ----------
    def settings(self) -> Settings:
        for k, v in self.env.items():
            os.environ[k] = v
        return Settings.from_env()

    def say(self, *a) -> None:
        print(*a)

    def header(self, title: str) -> None:
        print(f"\n── {title} " + "─" * max(2, 56 - len(title)))

    # ---------- commands ----------
    def cmd_help(self, *_):
        self.header("commands")
        rows = [
            ("help", "this list"),
            ("status", "services, models, groups, security"),
            ("show", "all config values (secrets masked)"),
            ("set <key> <value>", "set any config value"),
            ("model [main|post|edit] [name]", "show / set models"),
            ("think [main|post|edit] [off|low|medium|high]", "show / set thinking effort"),
            ("api [base|key] [value]", "show / set OpenAI endpoint"),
            ("password [value]", "show / set sys_edit password"),
            ("groups", "list known groups"),
            ("group <id>", "switch current group"),
            ("log [n]", "mixed log, all groups"),
            ("logg <group> [n]", "single group log"),
            ("logc <channel> [n]", "single channel log"),
            ("channels", "list log channels"),
            ("test <text>", "run chat_mode simulation in current group"),
            ("unblock <user>", "unblock account in current group"),
            ("restart", "restart systemd services"),
            ("reload", "re-read .env"),
            ("exit / quit", "leave console"),
        ]
        for c, d in rows:
            print(f"  {c:<38} {d}")

    def cmd_show(self, *_):
        self.header("configuration")
        for k, (label, secret) in FIELDS.items():
            v = self.env.get(k, "")
            print(f"  {label:<34} {mask(v) if secret else (v or '(unset)')}")
        self.say(f"\n  env file: {ENV_PATH.resolve()}")

    def cmd_set(self, *args):
        if len(args) < 2:
            self.say("usage: set <KEY> <value>")
            return
        key = args[0].upper()
        if key not in FIELDS:
            self.say(f"unknown key: {key}")
            self.say("known: " + ", ".join(FIELDS))
            return
        value = " ".join(args[1:])
        self.env[key] = value
        write_env(self.env)
        label, secret = FIELDS[key]
        self.say(f"  {label} = {mask(value) if secret else value}")
        self.say("  written to .env — run 'restart' to apply")

    def cmd_model(self, *args):
        if not args:
            self.header("models")
            for slot in ("main", "post", "edit"):
                k = f"NEWHUMAN_{slot.upper()}_MODEL"
                print(f"  {slot:<6} {self.env.get(k, '(unset)')}")
            print(f"  fallback {self.env.get('NEWHUMAN_MODEL_FALLBACKS', '(none)')}")
            return
        if len(args) == 1:
            slot = args[0].lower()
            if slot not in {"main", "post", "edit"}:
                self.say("usage: model [main|post|edit] [name]")
                return
            k = f"NEWHUMAN_{slot.upper()}_MODEL"
            self.say(f"  {slot}: {self.env.get(k, '(unset)')}")
            return
        slot, name = args[0].lower(), args[1]
        if slot not in {"main", "post", "edit"}:
            self.say("usage: model [main|post|edit] [name]")
            return
        self.env[f"NEWHUMAN_{slot.upper()}_MODEL"] = name
        write_env(self.env)
        self.say(f"  {slot} model = {name}  (restart to apply)")

    def cmd_think(self, *args):
        levels = {"off", "none", "minimal", "low", "medium", "high"}
        if not args:
            self.header("thinking effort")
            for slot in ("main", "post", "edit"):
                k = f"NEWHUMAN_THINKING_{slot.upper()}"
                print(f"  {slot:<6} {self.env.get(k, 'off')}")
            return
        if len(args) == 1:
            self.say(f"  {args[0]}: {self.env.get('NEWHUMAN_THINKING_' + args[0].upper(), 'off')}")
            return
        slot, level = args[0].lower(), args[1].lower()
        if slot not in {"main", "post", "edit"} or level not in levels:
            self.say(f"usage: think [main|post|edit] [{'|'.join(sorted(levels))}]")
            return
        self.env[f"NEWHUMAN_THINKING_{slot.upper()}"] = level
        write_env(self.env)
        self.say(f"  {slot} thinking = {level}  (restart to apply)")

    def cmd_api(self, *args):
        if not args:
            self.header("api endpoint")
            print(f"  base {self.env.get('OPENAI_BASE_URL', '(unset)')}")
            print(f"  key  {mask(self.env.get('OPENAI_API_KEY', ''))}")
            return
        if len(args) == 1:
            self.say("usage: api [base|key] [value]")
            return
        which, value = args[0].lower(), " ".join(args[1:])
        if which == "base":
            self.env["OPENAI_BASE_URL"] = value
            self.say(f"  base = {value}")
        elif which == "key":
            self.env["OPENAI_API_KEY"] = value
            self.say(f"  key = {mask(value)}")
        else:
            self.say("usage: api [base|key] [value]")
            return
        write_env(self.env)
        self.say("  written — run 'restart' to apply")

    def cmd_password(self, *args):
        if not args:
            self.say(f"  sys_edit password: {mask(self.env.get('NEWHUMAN_EDIT_PASSWORD', ''))}")
            return
        value = " ".join(args)
        self.env["NEWHUMAN_EDIT_PASSWORD"] = value
        write_env(self.env)
        self.say(f"  password = {mask(value)}  (restart to apply)")

    def cmd_groups(self, *_):
        self.header("groups")
        names = set(self.logs.groups())
        state = self.settings().state_path
        p = Path(state)
        if p.exists():
            try:
                import json

                data = json.loads(p.read_text(encoding="utf-8"))
                names |= set(data.get("groups", {}).keys())
            except Exception:
                pass
        if not names:
            self.say("  (no groups yet)")
            return
        for g in sorted(names):
            mark = " *" if g == self.current else "  "
            print(f" {mark} {g}")

    def cmd_group(self, *args):
        if not args:
            self.say(f"  current group: {self.current}")
            return
        self.current = args[0]
        self.say(f"  current group = {self.current}")

    def cmd_log(self, *args):
        n = int(args[0]) if args and args[0].isdigit() else 40
        self.header(f"log (mixed, all groups) last {n}")
        for line in self.logs.tail(limit=n):
            print("  " + line)

    def cmd_logg(self, *args):
        if not args:
            self.say("usage: logg <group> [n]")
            return
        g = args[0]
        n = int(args[1]) if len(args) > 1 and args[1].isdigit() else 40
        self.header(f"log group={g} last {n}")
        for line in self.logs.tail(group_id=g, limit=n):
            print("  " + line)

    def cmd_logc(self, *args):
        if not args:
            self.say("usage: logc <channel> [n]   channels: " + ", ".join(CHANNELS))
            return
        c = args[0].lower()
        n = int(args[1]) if len(args) > 1 and args[1].isdigit() else 40
        self.header(f"log channel={c} last {n}")
        for line in self.logs.tail(channel=c, limit=n):
            print("  " + line)

    def cmd_channels(self, *_):
        self.header("channels")
        for c in CHANNELS:
            print(f"  {c}")

    def cmd_test(self, *args):
        if not args:
            self.say("usage: test <text>")
            return
        text = " ".join(args)
        from newhuman.app import App

        self.say(f"  simulating in group '{self.current}' ...")
        try:
            app = App(self.settings())
            result = app.handle_text(f"(chat_mode) {text}", group_id=self.current, sender_id="console")
        except Exception as e:  # noqa: BLE001
            self.say(f"  error: {e}")
            return
        if result is None:
            self.say("  no candidate (speaker stays silent)")
            return
        if hasattr(result, "decision"):
            self.say(f"  decision : {result.decision.value}")
            self.say(f"  category : {result.category}")
            if result.final_text:
                self.say(f"  final    : {result.final_text}")
            if result.reason:
                self.say(f"  reason   : {result.reason}")
        else:
            self.say(f"  {result}")

    def cmd_unblock(self, *args):
        if not args:
            self.say("usage: unblock <user_id>")
            return
        from newhuman.app import App

        app = App(self.settings())
        app.security.unblock(self.current, args[0])
        self.logs.emit(self.current, "security", "account unblocked from console", user=args[0])
        self.say(f"  unblocked {args[0]} in {self.current}")

    def cmd_restart(self, *_):
        if not Path("/etc/systemd/system/newhuman-web.service").exists():
            self.say("  no systemd units found on this host")
            return
        for unit in ("newhuman-web", "newhuman-qq"):
            try:
                subprocess.run(["systemctl", "restart", unit], check=False, timeout=30)
                self.say(f"  restarted {unit}")
            except Exception as e:  # noqa: BLE001
                self.say(f"  {unit}: {e}")

    def cmd_reload(self, *_):
        self.env = read_env()
        self.logs = LogBus(self.env.get("NEWHUMAN_LOG_DIR", "data/logs"))
        self.say("  reloaded .env")

    def cmd_status(self, *_):
        self.header("status")
        s = self.settings()
        print(f"  base url      {s.openai_base_url}")
        print(f"  main model    {s.main_model}   thinking={s.thinking_main}")
        print(f"  post model    {s.post_model}   thinking={s.thinking_post}")
        print(f"  edit model    {s.edit_model}   thinking={s.thinking_edit}")
        print(f"  fallbacks     {s.model_fallbacks or '(none)'}")
        print(f"  state file    {s.state_path}")
        print(f"  log dir       {s.log_dir}")
        print(f"  groups        {len(self.logs.groups())} with logs")
        for unit in ("newhuman-web", "newhuman-qq"):
            try:
                r = subprocess.run(
                    ["systemctl", "is-active", unit],
                    capture_output=True, text=True, timeout=10,
                )
                print(f"  {unit:<14} {r.stdout.strip() or 'unknown'}")
            except Exception:
                print(f"  {unit:<14} (systemd unavailable)")

    # ---------- loop ----------
    def dispatch(self, line: str) -> None:
        line = line.strip()
        if not line:
            return
        try:
            parts = shlex.split(line)
        except ValueError:
            parts = line.split()
        cmd, args = parts[0].lower(), parts[1:]
        table = {
            "help": self.cmd_help, "h": self.cmd_help, "?": self.cmd_help,
            "status": self.cmd_status,
            "show": self.cmd_show, "config": self.cmd_show,
            "set": self.cmd_set,
            "model": self.cmd_model,
            "think": self.cmd_think, "thinking": self.cmd_think,
            "api": self.cmd_api,
            "password": self.cmd_password, "passwd": self.cmd_password,
            "groups": self.cmd_groups,
            "group": self.cmd_group,
            "log": self.cmd_log,
            "logg": self.cmd_logg,
            "logc": self.cmd_logc,
            "channels": self.cmd_channels,
            "test": self.cmd_test,
            "unblock": self.cmd_unblock,
            "restart": self.cmd_restart,
            "reload": self.cmd_reload,
        }
        if cmd in {"exit", "quit", "q"}:
            self.running = False
            return
        fn = table.get(cmd)
        if fn is None:
            self.say(f"  unknown command: {cmd}  (try 'help')")
            return
        try:
            fn(*args)
        except TypeError as e:
            self.say(f"  bad arguments: {e}")
        except Exception as e:  # noqa: BLE001
            self.say(f"  error: {e}")

    def run(self) -> None:
        print(BANNER)
        print("  type 'help' for commands, 'exit' to leave\n")
        try:
            import readline  # noqa: F401
        except Exception:
            pass
        while self.running:
            try:
                line = input(f"newhuman[{self.current}]> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            self.dispatch(line)
        print("  bye")


def main() -> None:
    Console().run()


if __name__ == "__main__":
    main()
