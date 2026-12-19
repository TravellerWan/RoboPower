"""RoboPower 的轻量交互式启动入口。"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
DEFAULT_SPEC = ROOT / "examples" / "rev_d.json"
DEFAULT_CLI = Path(r"D:\EDA\lceda-pro\lceda-pro.exe")


def review_packages() -> list[Path]:
    """列出带有评审清单的输出目录，最新的放在前面。"""
    if not OUT.exists():
        return []
    return sorted(
        (path.parent for path in OUT.glob("*/manifest.json")),
        key=lambda path: (path / "manifest.json").stat().st_mtime,
        reverse=True,
    )


def project_files() -> list[Path]:
    """列出常见输出结构中的嘉立创原生工程。"""
    if not OUT.exists():
        return []
    found = set(OUT.glob("*/project/*.eprj3"))
    found.update(OUT.glob("*/*.eprj3"))
    return sorted(found, key=lambda path: path.stat().st_mtime, reverse=True)


def next_output_path(now: datetime | None = None) -> Path:
    """创建不覆盖旧工程的 Rev D2 输出路径。"""
    stamp = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    base = OUT / f"dual_rev_d2_review_{stamp}"
    candidate = base
    suffix = 2
    while candidate.exists():
        candidate = base.with_name(f"{base.name}_{suffix}")
        suffix += 1
    return candidate


def build_review_command(spec_path: Path, destination: Path) -> list[str]:
    """构造 Rev D 评审包命令，供命令行和桌面入口共用。"""
    return [
        python_console_executable(),
        str(ROOT / "build_review.py"),
        str(destination),
        "--revision",
        "D",
        "--spec",
        str(spec_path),
    ]


def python_console_executable() -> str:
    """图形入口可能由 pythonw 启动，子进程需使用同版本 python 以保留日志。"""
    executable = Path(sys.executable)
    name = executable.name
    if name.lower().startswith("pythonw"):
        console_name = "python" + name[len("pythonw"):]
        console_executable = executable.with_name(console_name)
        if console_executable.is_file():
            return str(console_executable)
        resolved = shutil.which(console_name) or shutil.which("python")
        if resolved:
            return resolved
        raise FileNotFoundError("没有找到与图形界面同版本的 python.exe。")
    return str(executable)


def validate_rev_d_spec(spec_path: Path) -> dict:
    """在启动原生工程前，用轻量规则检查 Rev D 配置。"""
    from connectors import connector_plan
    from installation import installation
    from protection import screen
    from robopower import load, validate

    spec = load(spec_path)
    if not isinstance(spec, dict):
        raise ValueError("配置根节点需要是 JSON 对象。")
    if spec.get("branches") != 2:
        raise ValueError("Rev D2 布线模板当前只支持双路输出。")
    harness = load(ROOT / "examples" / "harness.json")
    validate(spec, harness)
    review = screen(spec)
    connector_plan(spec)
    installation(spec, review)
    return spec


def lceda_cli() -> str | None:
    """定位 CLI，并兼容用户显式配置的路径。"""
    configured = os.environ.get("LCEDA_EXE")
    if configured:
        if Path(configured).is_file():
            return configured
        resolved = shutil.which(configured)
        if resolved:
            return resolved
        return None
    return shutil.which("lceda-pro") or (str(DEFAULT_CLI) if DEFAULT_CLI.is_file() else None)


def check_eda(cli: str) -> tuple[bool, str]:
    """确认桌面版已连接且 CLI 版本匹配。"""
    try:
        result = subprocess.run(
            [cli, "doctor"], capture_output=True, timeout=20, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"检查嘉立创 CLI 失败。{exc}"
    try:
        payload = json.loads(result.stdout.decode("utf-8-sig"))
        if not isinstance(payload, dict):
            return False, "嘉立创 CLI 返回的数据格式不正确。"
        status = payload.get("value", payload)
    except (UnicodeError, json.JSONDecodeError):
        detail = result.stderr.decode("utf-8", errors="replace")[:400]
        return False, detail or "CLI 没有返回可识别的状态信息。"
    if not isinstance(status, dict):
        return False, "嘉立创 CLI 返回的数据格式不正确。"
    if result.returncode or not payload.get("ok", True):
        detail = status.get("error") if isinstance(status, dict) else None
        return False, str(detail or "嘉立创 CLI 检查未通过。")
    if not status.get("connected"):
        return False, "嘉立创专业版还没有连接。请先打开专业版，再试一次。"
    if not status.get("versionMatch"):
        return False, "专业版与 CLI 版本不匹配。请先按项目文档检查安装版本。"
    return True, "嘉立创专业版已连接，版本匹配。"


def open_path(path: Path) -> None:
    """用系统默认程序打开文件或目录。"""
    if os.name == "nt":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def choose_path(paths: list[Path], prompt: str) -> Path | None:
    if not paths:
        print("还没有找到可用结果。")
        return None
    print(f"\n{prompt}")
    for index, path in enumerate(paths[:12], start=1):
        print(f"  {index}. {path.relative_to(ROOT)}")
    print("  0. 返回")
    while True:
        answer = input("输入编号：").strip()
        if answer == "0":
            return None
        if answer.isdigit() and 1 <= int(answer) <= min(len(paths), 12):
            return paths[int(answer) - 1]
        print("编号无效，请重新输入。")


def build_review_package() -> None:
    print("\n将按 examples/rev_d.json 生成双路 Rev D2 评审包。")
    print("需要嘉立创专业版已启动且 CLI 可用。此操作会生成新目录，不覆盖旧结果。")
    try:
        validate_rev_d_spec(DEFAULT_SPEC)
    except (OSError, ValueError) as exc:
        print(f"参数预检未通过。{exc}")
        return
    cli = lceda_cli()
    if not cli:
        print("没有找到嘉立创 CLI。请设置 LCEDA_EXE，或检查项目说明中的安装路径。")
        return
    ready, message = check_eda(cli)
    print(message)
    if not ready:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    destination = next_output_path()
    command = build_review_command(DEFAULT_SPEC, destination)
    environment = os.environ.copy()
    environment["LCEDA_EXE"] = cli
    try:
        completed = subprocess.run(command, cwd=ROOT, env=environment, check=False)
    except OSError as exc:
        print(f"启动构建失败。{exc}")
        return
    if completed.returncode:
        print(f"构建没有完成，退出码为 {completed.returncode}。")
        print("已有输出保留在 out/ 中，请先查看终端报错。")
        return
    print(f"评审包已生成在 {destination.relative_to(ROOT)}")
    print("状态仍是设计评审，不能据此投产、上电带载或安装到外骨骼上。")


def open_existing_project() -> None:
    path = choose_path(project_files(), "选择要打开的嘉立创工程")
    if path is None:
        return
    try:
        open_path(path)
        print(f"已请求系统打开 {path.relative_to(ROOT)}")
    except OSError as exc:
        print(f"无法自动打开工程。请在嘉立创专业版中打开这个文件。\n{path}\n{exc}")


def check_existing_package() -> None:
    path = choose_path(review_packages(), "选择要离线复核的评审包")
    if path is None:
        return
    command = [sys.executable, str(ROOT / "build_review.py"), str(path), "--offline-check"]
    completed = subprocess.run(command, cwd=ROOT, check=False)
    if completed.returncode == 0:
        print("离线复核通过。")
    else:
        print(f"离线复核未通过，退出码为 {completed.returncode}。")


def show_workflow() -> None:
    print(
        "\nRoboPower 是本地参数化设计工具，不会自主操作，也不依赖模型服务。\n"
        "1. 读取 examples/rev_d.json 中的电池、支路、接口和工艺参数。\n"
        "2. 调用嘉立创专业版生成可编辑工程，并回读网表和 DRC。\n"
        "3. 导出 BOM、线束、工艺和制造资料，保存到 out/ 下的新目录。\n"
        "4. 对评审包做离线文件与哈希复核，记录仍需实物确认的项目。\n"
        "这些检查能发现部分设计和文件问题，不能证明硬件安全或满足投产条件。"
    )


def show_latest_results() -> None:
    packages = review_packages()
    projects = project_files()
    print("\n最近评审包")
    print(packages[0].relative_to(ROOT) if packages else "尚无带 manifest 的评审包")
    print("最近原生工程")
    print(projects[0].relative_to(ROOT) if projects else "尚无原生工程")


def configure_console() -> None:
    """让 Windows 控制台和重定向输出使用一致的 UTF-8 编码。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", errors="replace")


def main() -> None:
    actions = {
        "1": build_review_package,
        "2": open_existing_project,
        "3": check_existing_package,
        "4": show_workflow,
        "5": show_latest_results,
    }
    while True:
        print(
            "\nRoboPower | 双路分电板设计工具\n"
            "  1. 生成 Rev D2 评审包\n"
            "  2. 打开已有嘉立创工程\n"
            "  3. 离线复核已有评审包\n"
            "  4. 查看工作流程与限制\n"
            "  5. 查看最近结果位置\n"
            "  0. 退出"
        )
        choice = input("选择操作：").strip()
        if choice == "0":
            return
        action = actions.get(choice)
        if action is None:
            print("选项无效，请输入 0 到 5。")
            continue
        try:
            action()
        except KeyboardInterrupt:
            print("\n已取消当前操作。")
        except (OSError, ValueError) as exc:
            print(f"操作失败。{exc}")


if __name__ == "__main__":
    configure_console()
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("\nRoboPower 已退出。")
