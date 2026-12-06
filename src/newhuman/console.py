from __future__ import annotations

import os
import select
import shlex
import subprocess
import sys
from pathlib import Path

from newhuman.logbus import CHANNELS, LogBus
from newhuman.settings import Settings

BANNER = r"""
  _   _             _   _
 | \ | | _____      | | | |_   _ _ __ ___   __ _ _ __
 |  \| |/ _ \ \ /\ / / | | | | '_ ` _ \ / _` | '_ \
 | |\  |  __/\ V  V /| |_| | |_| | | | | | | (_| | | | |
 |_| \_|\___| \_/\_/  \___/ \___/|_| |_| |_|\__,_|_| |_|
                interactive console  v0.2
"""

ENV_PATH = Path(os.getenv("NEWHUMAN_ENV_FILE", ".env"))

FIELDS = {
    "OPENAI_BASE_URL": ("API 端点", False),
    "OPENAI_API_KEY": ("API 密钥", True),
    "NEWHUMAN_MAIN_MODEL": ("主对话模型", False),
    "NEWHUMAN_POST_MODEL": ("后处理模型", False),
    "NEWHUMAN_EDIT_MODEL": ("编辑模型", False),
    "NEWHUMAN_MODEL_FALLBACKS": ("回退模型链", False),
    "NEWHUMAN_THINKING_MAIN": ("主对话思考强度", False),
    "NEWHUMAN_THINKING_POST": ("后处理思考强度", False),
    "NEWHUMAN_THINKING_EDIT": ("编辑思考强度", False),
    "NEWHUMAN_EDIT_PASSWORD": ("sys_edit 密码", True),
    "NEWHUMAN_STATE_PATH": ("状态文件", False),
    "NEWHUMAN_LOG_DIR": ("日志目录", False),
    "QQ_APP_ID": ("QQ App ID", False),
    "QQ_APP_SECRET": ("QQ App Secret", True),
    "QQ_UNIFIED_ACCOUNT_ID": ("QQ 统一账号 ID", False),
}

THINK_LEVELS = ("off", "none", "minimal", "low", "medium", "high")
SLOTS = ("main", "post", "edit")
SLOT_CN = {"main": "主对话", "post": "后处理", "edit": "编辑"}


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
    path.write_text("\n".join(f"{k}={vals[k]}" for k in order) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except Exception:
        pass


def mask(v: str) -> str:
    if not v:
        return "(未设置)"
    if len(v) <= 8:
        return "*" * len(v)
    return v[:4] + "*" * (len(v) - 8) + v[-4:]


class Console:
    def __init__(self):
        self.env = read_env()
        self.logs = LogBus(self.env.get("NEWHUMAN_LOG_DIR", "data/logs"))
        self.current = "default"
        self.mode = "chat"
        self.running = True

    # ------------------------------------------------------------------ util
    def settings(self) -> Settings:
        for k, v in self.env.items():
            os.environ[k] = v
        return Settings.from_env()

    def say(self, *a) -> None:
        print(*a)

    def head(self, title: str) -> None:
        print(f"\n── {title} " + "─" * max(2, 54 - len(title)))

    # ------------------------------------------------------- mode + raw input
    def toggle_mode(self) -> None:
        self.mode = "edit" if self.mode == "chat" else "chat"
        print(f"\n  模式 → {self.mode.upper()}"
              + ("   （输入内容会改人格）" if self.mode == "edit" else "   （输入内容是群聊模拟）"))

    def prompt_label(self) -> str:
        return f"newhuman[{self.current}|{self.mode.upper()}]> "

    def read_line(self) -> str | None:
        """Read a line, detecting Shift+Tab (ESC [ Z) as the mode toggle."""
        if not sys.stdin.isatty():
            try:
                return input(self.prompt_label()).strip()
            except (EOFError, KeyboardInterrupt):
                return None
        import termios
        import tty

        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        buf: list[str] = []
        try:
            tty.setraw(fd)
            sys.stdout.write(self.prompt_label())
            sys.stdout.flush()
            while True:
                ch = sys.stdin.read(1)
                if ch == "\x1b":
                    seq = ch
                    while select.select([fd], [], [], 0.02)[0]:
                        seq += sys.stdin.read(1)
                    if seq == "\x1b[Z":          # Shift+Tab → toggle mode
                        sys.stdout.write("\r\x1b[2K")
                        sys.stdout.flush()
                        termios.tcsetattr(fd, termios.TCSADRAIN, old)
                        self.toggle_mode()
                        termios.tcsetattr(fd, termios.TCSADRAIN, old)
                        tty.setraw(fd)
                        buf.clear()
                        sys.stdout.write(self.prompt_label())
                        sys.stdout.flush()
                        continue
                    if seq in ("\x1b[A", "\x1b[B", "\x1b[C", "\x1b[D", "\x1b[3~"):
                        continue
                    buf.append(seq)
                    sys.stdout.write(seq)
                    sys.stdout.flush()
                    continue
                if ch in ("\r", "\n"):
                    sys.stdout.write("\r\n")
                    sys.stdout.flush()
                    return "".join(buf).strip()
                if ch in ("\x7f", "\b"):
                    if buf:
                        buf.pop()
                        sys.stdout.write("\b \b")
                        sys.stdout.flush()
                    continue
                if ch == "\x03":
                    raise KeyboardInterrupt
                if ch == "\x04":
                    return None
                buf.append(ch)
                sys.stdout.write(ch)
                sys.stdout.flush()
        except KeyboardInterrupt:
            sys.stdout.write("\r\n")
            sys.stdout.flush()
            return None
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)

    def show_post_result(self, n: int = 6) -> None:
        """Show the post-processing log tail: this is the final decision."""
        self.head("后处理结果")
        lines = list(self.logs.tail(group_id=self.current, channel="post", limit=n))
        if not lines:
            self.say("  (暂无后处理记录)")
        for line in lines:
            print("  " + line)

    def send_turn(self, text: str) -> None:
        from newhuman.app import App

        if self.mode == "edit":
            pwd = self.env.get("NEWHUMAN_EDIT_PASSWORD", "")
            if not pwd:
                self.say("  还没设置 sys_edit 密码，先去 [4] API 与密码")
                return
            payload = f"(sys_edit,passwd-{pwd}) {text}"
        else:
            payload = f"(chat_mode) {text}"
        try:
            app = App(self.settings())
            result = app.handle_text(
                payload, group_id=self.current, sender_id="console", source="cli"
            )
        except Exception as e:  # noqa: BLE001
            self.say(f"  出错: {e}")
            return
        if result is None:
            self.say("  没有候选（保持沉默）")
        elif hasattr(result, "decision"):
            self.say(f"  决定 {result.decision.value}  类别 {result.category}")
            if result.final_text:
                self.say(f"  发布 {result.final_text}")
            if result.reason:
                self.say(f"  原因 {result.reason}")
        else:
            self.say(f"  {result}")
        self.show_post_result()

    def pause(self) -> None:
        try:
            input("\n  回车返回菜单…")
        except (EOFError, KeyboardInterrupt):
            print()
    def prompt(self, label: str, allow_empty: bool = False) -> str | None:
        try:
            v = input(f"  {label}: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        if not v and not allow_empty:
            self.say("  已取消")
            return None
        return v

    def ask_int(self, label: str, default: int) -> int:
        v = self.prompt(f"{label} [默认 {default}]", allow_empty=True)
        if v is None or v == "":
            return default
        try:
            return int(v)
        except ValueError:
            self.say("  不是数字，用默认值")
            return default

    def reload_env(self) -> None:
        self.env = read_env()
        self.logs = LogBus(self.env.get("NEWHUMAN_LOG_DIR", "data/logs"))

    # ------------------------------------------------------------------ menu
    def menu(self, title: str, items: list[tuple[str, str]], footer: str = "") -> str | None:
        self.head(title)
        for key, label in items:
            print(f"  [{key}] {label}")
        if footer:
            print(f"\n  {footer}")
        try:
            return input(f"\nnewhuman[{self.current}]> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return "0"

    def print_menu(self) -> None:
        self.head("菜单")
        items = [
            ("1", "状态总览"), ("2", "模型配置"), ("3", "思考强度"),
            ("4", "API 与密码"), ("5", "群管理"), ("6", "日志查看"),
            ("7", "模拟测试"), ("8", "安全与解封"), ("9", "服务控制"),
            ("10", "人格编辑"), ("0", "退出"),
        ]
        for k, label in items:
            print(f"  [{k}] {label}")
        print("\n  用法: /1 打开状态总览   /menu 再看一次   直接打字=按当前模式发送")

    def run(self) -> None:
        print(BANNER)
        print("  直接输入 = 按当前模式发送")
        print("  Shift+Tab = 切换 CHAT / EDIT     /menu = 菜单    /q = 退出\n")
        try:
            import readline  # noqa: F401
        except Exception:
            pass
        self.print_menu()
        while self.running:
            line = self.read_line()
            if line is None:
                break
            if not line:
                continue
            if line.startswith("/"):
                self.dispatch(line[1:])
                continue
            if line.lower() in {"m", "menu"}:
                self.print_menu()
                continue
            self.send_turn(line)
        print("  bye")

    def dispatch(self, raw: str) -> None:
        raw = raw.strip()
        if not raw:
            return
        if raw.lower() in {"q", "quit", "exit", "0"}:
            self.running = False
            return
        if raw.lower() in {"h", "help", "?"}:
            self.page_help()
            return
        if raw.isdigit():
            {
                "1": self.page_status,
                "2": self.menu_model,
                "3": self.menu_think,
                "4": self.menu_api,
                "5": self.menu_group,
                "6": self.menu_log,
                "7": self.page_test,
                "8": self.page_security,
                "9": self.menu_service,
                "10": self.menu_persona,
            }.get(raw, self.page_help)()
            return
        # 直接命令
        try:
            parts = shlex.split(raw)
        except ValueError:
            parts = raw.split()
        cmd, args = parts[0].lower(), parts[1:]
        table = {
            "menu": self.print_menu,
            "mode": self.toggle_mode,
            "status": lambda: self.page_status(),
            "show": self.page_show,
            "config": self.page_show,
            "groups": self.page_groups,
            "group": lambda: self.set_group(args[0]) if args else self.say(f"  当前群: {self.current}"),
            "log": lambda: self.show_log(mixed=True, n=int(args[0]) if args and args[0].isdigit() else 40),
            "logg": lambda: self.show_log(group=args[0] if args else None, n=int(args[1]) if len(args) > 1 and args[1].isdigit() else 40),
            "logc": lambda: self.show_log(channel=args[0] if args else None, n=int(args[1]) if len(args) > 1 and args[1].isdigit() else 40),
            "channels": self.page_channels,
            "test": lambda: self.run_test(" ".join(args)) if args else self.page_test(),
            "unblock": lambda: self.unblock(args[0]) if args else self.page_security(),
            "restart": self.restart_services,
            "reload": lambda: (self.reload_env(), self.say("  已重载 .env")),
        }
        fn = table.get(cmd)
        if fn is None:
            self.say(f"  未知输入: {raw}   (h=帮助)")
            return
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            self.say(f"  出错: {e}")

    # ---------------------------------------------------------------- pages
    def page_help(self) -> None:
        self.head("帮助")
        print("  菜单：输入序号即可。")
        print("  命令：status show groups group log logg logc channels test unblock restart reload")
        print("  任何配置改动都写入 .env，改完选 [9] 服务控制 → 重启生效。")
        self.pause()

    def page_status(self) -> None:
        self.head("状态总览")
        s = self.settings()
        print(f"  API 端点      {s.openai_base_url}")
        print(f"  主对话模型    {s.main_model:<22} 思考={s.thinking_main}")
        print(f"  后处理模型    {s.post_model:<22} 思考={s.thinking_post}")
        print(f"  编辑模型      {s.edit_model:<22} 思考={s.thinking_edit}")
        print(f"  回退链        {s.model_fallbacks or '(无)'}")
        print(f"  状态文件      {s.state_path}")
        print(f"  日志目录      {s.log_dir}")
        print(f"  有日志的群    {len(self.logs.groups())}")
        print(f"  当前群        {self.current}")
        for unit in ("newhuman-web", "newhuman-qq"):
            try:
                r = subprocess.run(
                    ["systemctl", "is-active", unit],
                    capture_output=True, text=True, timeout=10,
                )
                print(f"  {unit:<14} {r.stdout.strip() or 'unknown'}")
            except Exception:
                print(f"  {unit:<14} (systemd 不可用)")
        self.pause()

    def page_show(self) -> None:
        self.head("全部配置")
        for k, (label, secret) in FIELDS.items():
            v = self.env.get(k, "")
            print(f"  {label:<22} {mask(v) if secret else (v or '(未设置)')}")
        print(f"\n  env 文件: {ENV_PATH.resolve()}")
        self.pause()

    def menu_model(self) -> None:
        while True:
            c = self.menu(
                "模型配置",
                [
                    ("1", "查看当前模型"),
                    ("2", "设置 主对话 模型"),
                    ("3", "设置 后处理 模型"),
                    ("4", "设置 编辑 模型"),
                    ("5", "设置 回退模型链"),
                    ("0", "返回"),
                ],
            )
            if c in {None, "0", "q"}:
                return
            if c == "1":
                self.head("当前模型")
                for slot in SLOTS:
                    print(f"  {SLOT_CN[slot]:<8} {self.env.get(f'NEWHUMAN_{slot.upper()}_MODEL', '(未设置)')}")
                print(f"  回退链   {self.env.get('NEWHUMAN_MODEL_FALLBACKS', '(无)')}")
                self.pause()
            elif c in {"2", "3", "4"}:
                slot = SLOTS[int(c) - 2]
                v = self.prompt(f"{SLOT_CN[slot]} 模型名（auto / deepseek-v4-pro / …）")
                if v:
                    self.env[f"NEWHUMAN_{slot.upper()}_MODEL"] = v
                    write_env(self.env)
                    self.say(f"  {SLOT_CN[slot]} 模型 = {v}    改完去 [9] 重启生效")
                    self.pause()
            elif c == "5":
                v = self.prompt("回退模型链，逗号分隔，可留空清除", allow_empty=True)
                if v is not None:
                    self.env["NEWHUMAN_MODEL_FALLBACKS"] = v
                    write_env(self.env)
                    self.say(f"  回退链 = {v or '(无)'}")
                    self.pause()
            else:
                return

    def menu_think(self) -> None:
        while True:
            c = self.menu(
                "思考强度",
                [
                    ("1", "查看当前设置"),
                    ("2", "主对话 思考强度"),
                    ("3", "后处理 思考强度"),
                    ("4", "编辑 思考强度"),
                    ("0", "返回"),
                ],
                footer=f"可选值: {' / '.join(THINK_LEVELS)}",
            )
            if c in {None, "0", "q"}:
                return
            if c == "1":
                self.head("当前思考强度")
                for slot in SLOTS:
                    print(f"  {SLOT_CN[slot]:<8} {self.env.get(f'NEWHUMAN_THINKING_{slot.upper()}', 'off')}")
                self.pause()
            elif c in {"2", "3", "4"}:
                slot = SLOTS[int(c) - 2]
                v = self.prompt(f"{SLOT_CN[slot]} 思考强度 [{'/'.join(THINK_LEVELS)}]")
                if v:
                    v = v.lower()
                    if v not in THINK_LEVELS:
                        self.say("  不在可选值内")
                    else:
                        self.env[f"NEWHUMAN_THINKING_{slot.upper()}"] = v
                        write_env(self.env)
                        self.say(f"  {SLOT_CN[slot]} 思考 = {v}    改完去 [9] 重启生效")
                    self.pause()
            else:
                return

    def menu_api(self) -> None:
        while True:
            c = self.menu(
                "API 与密码",
                [
                    ("1", "查看"),
                    ("2", "设置 API 端点"),
                    ("3", "设置 API 密钥"),
                    ("4", "设置 sys_edit 密码"),
                    ("5", "设置 QQ App ID"),
                    ("6", "设置 QQ App Secret"),
                    ("7", "设置 QQ 统一账号 ID"),
                    ("0", "返回"),
                ],
            )
            if c in {None, "0", "q"}:
                return
            if c == "1":
                self.head("API 与凭据")
                print(f"  API 端点        {self.env.get('OPENAI_BASE_URL', '(未设置)')}")
                print(f"  API 密钥        {mask(self.env.get('OPENAI_API_KEY', ''))}")
                print(f"  sys_edit 密码   {mask(self.env.get('NEWHUMAN_EDIT_PASSWORD', ''))}")
                print(f"  QQ App ID       {self.env.get('QQ_APP_ID', '(未设置)')}")
                print(f"  QQ App Secret   {mask(self.env.get('QQ_APP_SECRET', ''))}")
                print(f"  QQ 统一账号     {self.env.get('QQ_UNIFIED_ACCOUNT_ID', '(未设置)')}")
                self.pause()
            elif c in {"2", "3", "4", "5", "6", "7"}:
                key, label, secret = {
                    "2": ("OPENAI_BASE_URL", "API 端点", False),
                    "3": ("OPENAI_API_KEY", "API 密钥", True),
                    "4": ("NEWHUMAN_EDIT_PASSWORD", "sys_edit 密码", True),
                    "5": ("QQ_APP_ID", "QQ App ID", False),
                    "6": ("QQ_APP_SECRET", "QQ App Secret", True),
                    "7": ("QQ_UNIFIED_ACCOUNT_ID", "QQ 统一账号 ID", False),
                }[c]
                v = self.prompt(label)
                if v:
                    self.env[key] = v
                    write_env(self.env)
                    self.say(f"  {label} = {mask(v) if secret else v}    改完去 [9] 重启生效")
                    self.pause()
            else:
                return

    def page_groups(self) -> None:
        self.head("群列表")
        names = set(self.logs.groups())
        p = Path(self.settings().state_path)
        if p.exists():
            try:
                import json

                names |= set(json.loads(p.read_text(encoding="utf-8")).get("groups", {}).keys())
            except Exception:
                pass
        if not names:
            self.say("  (还没有群)")
        for g in sorted(names):
            print(f"  {'*' if g == self.current else ' '} {g}")
        self.pause()

    def set_group(self, g: str) -> None:
        self.current = g
        self.say(f"  当前群 = {g}")

    def menu_group(self) -> None:
        while True:
            c = self.menu(
                "群管理",
                [
                    ("1", "列出群"),
                    ("2", "切换当前群"),
                    ("3", "查看当前群概况"),
                    ("0", "返回"),
                ],
            )
            if c in {None, "0", "q"}:
                return
            if c == "1":
                self.page_groups()
            elif c == "2":
                v = self.prompt("群 ID")
                if v:
                    self.set_group(v)
                    self.pause()
            elif c == "3":
                self.head(f"群 {self.current}")
                recs = self.logs.read(group_id=self.current, limit=200)
                counts: dict[str, int] = {}
                for r in recs:
                    counts[r.get("channel", "?")] = counts.get(r.get("channel", "?"), 0) + 1
                if not counts:
                    self.say("  (无日志)")
                for ch, n in sorted(counts.items()):
                    print(f"  {ch:<10} {n} 条")
                self.pause()
            else:
                return

    def show_log(self, group: str | None = None, channel: str | None = None, mixed: bool = False, n: int = 40) -> None:
        title = "混合日志（全部群）" if mixed else f"日志 group={group or '-'} channel={channel or '-'}"
        self.head(f"{title}  最近 {n} 条")
        lines = list(self.logs.tail(group_id=group, channel=channel, limit=n))
        if not lines:
            self.say("  (无日志)")
        for line in lines:
            print("  " + line)
        self.pause()

    def menu_log(self) -> None:
        while True:
            c = self.menu(
                "日志查看",
                [
                    ("1", "混合日志（全部群）"),
                    ("2", "当前群日志"),
                    ("3", "指定群日志"),
                    ("4", "指定频道日志"),
                    ("5", "频道列表"),
                    ("0", "返回"),
                ],
                footer=f"频道: {' / '.join(CHANNELS)}",
            )
            if c in {None, "0", "q"}:
                return
            if c == "1":
                self.show_log(mixed=True, n=self.ask_int("条数", 40))
            elif c == "2":
                self.show_log(group=self.current, n=self.ask_int("条数", 40))
            elif c == "3":
                g = self.prompt("群 ID")
                if g:
                    self.show_log(group=g, n=self.ask_int("条数", 40))
            elif c == "4":
                ch = self.prompt("频道")
                if ch:
                    if ch not in CHANNELS:
                        self.say("  未知频道")
                    else:
                        self.show_log(channel=ch, n=self.ask_int("条数", 40))
            elif c == "5":
                self.page_channels()
            else:
                return

    def page_channels(self) -> None:
        self.head("日志频道")
        for c in CHANNELS:
            print(f"  {c}")
        self.pause()

    def run_test(self, text: str) -> None:
        from newhuman.app import App

        self.say(f"  在群 '{self.current}' 跑一次 chat_mode 模拟…")
        try:
            app = App(self.settings())
            result = app.handle_text(f"(chat_mode) {text}", group_id=self.current, sender_id="console")
        except Exception as e:  # noqa: BLE001
            self.say(f"  出错: {e}")
            self.pause()
            return
        if result is None:
            self.say("  没有候选（保持沉默）")
        elif hasattr(result, "decision"):
            self.say(f"  决定     {result.decision.value}")
            self.say(f"  类别     {result.category}")
            if result.final_text:
                self.say(f"  最终文本 {result.final_text}")
            if result.reason:
                self.say(f"  原因     {result.reason}")
        else:
            self.say(f"  {result}")
        self.pause()

    def page_test(self) -> None:
        v = self.prompt("输入群友消息文本")
        if v:
            self.run_test(v)

    def page_security(self) -> None:
        self.head(f"安全状态  群={self.current}")
        try:
            from newhuman.app import App

            app = App(self.settings())
            g = app.repository.group(self.current)
            states = g.get("security_states", {})
            if not states:
                self.say("  (无记录)")
            for uid, s in states.items():
                print(f"  {uid:<16} {s.get('status'):<8} 警告次数={s.get('warning_count', 0)}")
        except Exception as e:  # noqa: BLE001
            self.say(f"  读取失败: {e}")
        v = self.prompt("要解封的用户 ID（留空跳过）", allow_empty=True)
        if v:
            self.unblock(v)
        else:
            self.pause()

    def unblock(self, user: str) -> None:
        from newhuman.app import App

        try:
            app = App(self.settings())
            app.security.unblock(self.current, user)
            self.logs.emit(self.current, "security", "unblocked from console", user=user)
            self.say(f"  已在群 {self.current} 解封 {user}")
        except Exception as e:  # noqa: BLE001
            self.say(f"  出错: {e}")
        self.pause()

    def menu_persona(self) -> None:
        """Persona editing. Uses the trusted CLI source; password never displayed."""
        while True:
            c = self.menu(
                f"人格编辑  群={self.current}",
                [
                    ("1", "查看主对话（人格工作区）"),
                    ("2", "输入编辑要求"),
                    ("0", "返回"),
                ],
                footer="人格不是文件，是主对话本身。QQ 群里不能编辑，只能在这里或 WebUI。",
            )
            if c in {None, "0", "q"}:
                return
            if c == "1":
                self.head(f"主对话 群={self.current}")
                try:
                    from newhuman.app import App

                    app = App(self.settings())
                    hist = app.repository.main_dialogue(self.current, limit=40)
                except Exception as e:  # noqa: BLE001
                    self.say(f"  读取失败: {e}")
                    self.pause()
                    continue
                if not hist:
                    self.say("  (空——还没开始对话)")
                for h in hist:
                    print(f"  [{h.get('role','')}] {h.get('text','')[:300]}")
                self.pause()
            elif c == "2":
                pwd = self.env.get("NEWHUMAN_EDIT_PASSWORD", "")
                if not pwd:
                    self.say("  还没设置 sys_edit 密码，先去 [4] API 与密码 设置")
                    self.pause()
                    continue
                body = self.prompt("编辑要求（例：让它更毒舌，但别骂群主）")
                if not body:
                    continue
                from newhuman.app import App

                self.say("  正在编辑…")
                try:
                    app = App(self.settings())
                    reply = app.handle_text(
                        f"(sys_edit,passwd-{pwd}) {body}",
                        group_id=self.current,
                        sender_id="console",
                        source="cli",
                    )
                except Exception as e:  # noqa: BLE001
                    self.say(f"  出错: {e}")
                    self.pause()
                    continue
                self.head("编辑回复")
                self.say(f"  {reply}")
                self.pause()
            else:
                return

    def restart_services(self) -> None:
        if not Path("/etc/systemd/system/newhuman-web.service").exists():
            self.say("  本机没有 newhuman systemd 单元")
            self.pause()
            return
        for unit in ("newhuman-web", "newhuman-qq"):
            try:
                subprocess.run(["systemctl", "restart", unit], check=False, timeout=30)
                self.say(f"  已重启 {unit}")
            except Exception as e:  # noqa: BLE001
                self.say(f"  {unit}: {e}")
        self.pause()

    def menu_service(self) -> None:
        while True:
            c = self.menu(
                "服务控制",
                [
                    ("1", "重启服务（应用配置）"),
                    ("2", "查看服务状态"),
                    ("3", "重载 .env"),
                    ("0", "返回"),
                ],
            )
            if c in {None, "0", "q"}:
                return
            if c == "1":
                self.restart_services()
            elif c == "2":
                self.head("服务状态")
                for unit in ("newhuman-web", "newhuman-qq"):
                    try:
                        r = subprocess.run(
                            ["systemctl", "is-active", unit],
                            capture_output=True, text=True, timeout=10,
                        )
                        print(f"  {unit:<14} {r.stdout.strip() or 'unknown'}")
                    except Exception:
                        print(f"  {unit:<14} (systemd 不可用)")
                self.pause()
            elif c == "3":
                self.reload_env()
                self.say("  已重载")
                self.pause()
            else:
                return


def main() -> None:
    Console().run()


if __name__ == "__main__":
    main()
