"""texlab の補完データベースにパッケージのコマンド・環境を追加する。

TeX ディストリビューションから kpsewhich で .sty/.cls を探し、その中の
コマンド定義・環境定義・\\RequirePackage を正規表現で抜き出して
crates/completion-data/data/completion.json.gz に追加する。

使い方:
    python scripts/add_package.py lua-ul              # lua-ul.sty を追加 (既存エントリにはマージ)
    python scripts/add_package.py foo.cls bar         # 複数可, .cls も可
    python scripts/add_package.py lua-ul --dry-run    # 抽出結果を表示するだけ
    python scripts/add_package.py lua-ul --replace    # 既存エントリを置き換え
    python scripts/add_package.py lua-ul --install    # 追加後に cargo install まで実行
    python scripts/add_package.py lua-ul --cmd LuaULResetUnderline   # 手動でコマンドを追加

制限:
- 正規表現ベースなので、マクロで間接的に定義されるコマンド
  (例: \\newunderlinetype 経由, Lua 側で定義されるもの) は拾えない。--cmd で補う。
- @ / _ / : を含む内部コマンドは除外する。
- 引数情報 (parameters) は付けない。
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO / "crates" / "completion-data" / "data" / "completion.json.gz"

NAME = r"\\([A-Za-z]+)(?![A-Za-z@_:])"  # 公開コマンド名のみ (@ _ : を含むものは除外)

COMMAND_PATTERNS = [
    # LaTeX2e: \newcommand{\foo} / \newcommand*\foo
    r"\\(?:new|renew|provide)command\*?\s*\{?\s*" + NAME,
    r"\\DeclareRobustCommand\*?\s*\{?\s*" + NAME,
    r"\\DeclareTextCommand(?:Default)?\s*\{?\s*" + NAME,
    r"\\DeclareMathOperator\*?\s*\{?\s*" + NAME,
    r"\\DeclareMathSymbol\s*\{?\s*" + NAME,
    r"\\DeclarePairedDelimiter\w*\s*\{?\s*" + NAME,
    # xparse / LaTeX3 ドキュメントコマンド
    r"\\(?:New|Renew|Provide|Declare)(?:Expandable)?DocumentCommand\s*\{?\s*" + NAME,
    # TeX プリミティブ
    r"(?:\\(?:protected|long|outer|global)\s*)*\\[gex]?def\s*" + NAME,
    r"\\let\s*" + NAME,
    # expl3
    r"\\cs_(?:new|gnew|set|gset)(?:_protected)?(?:_nopar)?:N[pn]*\s*" + NAME,
    r"\\cs_(?:new|gnew|set|gset)_eq:NN\s*" + NAME,
]

ENV_PATTERNS = [
    r"\\(?:new|renew|provide)environment\*?\s*\{\s*([A-Za-z*]+)\s*\}",
    r"\\(?:New|Renew|Provide|Declare)DocumentEnvironment\s*\{\s*([A-Za-z*]+)\s*\}",
]

# \expandafter\let\csname ... などで誤検出されやすいプリミティブ
PRIMITIVES = {
    "csname", "endcsname", "expandafter", "noexpand", "unexpanded", "detokenize", "the",
    "relax", "global", "long", "outer", "protected", "def", "edef", "gdef", "xdef", "let",
    "futurelet", "begingroup", "endgroup", "bgroup", "egroup", "string", "number",
    "romannumeral", "ifx", "if", "else", "fi", "or", "unless", "afterassignment",
    "aftergroup", "empty", "undefined", "z", "next", "reserved",
}

REQUIRE_PATTERN =r"\\(?:RequirePackage|usepackage)\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}"
LOADCLASS_PATTERN = r"\\LoadClass(?:WithOptions)?\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}"


def strip_comments(text: str) -> str:
    # エスケープされていない % 以降を削除
    return "\n".join(re.sub(r"(?<!\\)%.*", "", line) for line in text.splitlines())


def normalize_file_name(name: str) -> str:
    return name if name.endswith((".sty", ".cls")) else name + ".sty"


def kpsewhich(file_name: str) -> Path | None:
    exe = shutil.which("kpsewhich")
    if exe is None:
        sys.exit("kpsewhich が見つかりません (TeX ディストリビューションの bin を PATH に入れてください)")
    out = subprocess.run([exe, file_name], capture_output=True, text=True).stdout.strip()
    return Path(out) if out else None


def tlmgr_info(package: str) -> tuple[str | None, str | None]:
    exe = shutil.which("tlmgr") or shutil.which("tlmgr.bat")
    if exe is None:
        return None, None
    try:
        proc = subprocess.run(
            # tlmgr.bat はカンマを引数区切りとして扱うため shortdesc だけ取る
            [exe, "info", package, "--only-installed", "--data", "shortdesc"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None, None
    for row in csv.reader(proc.stdout.splitlines()):
        if row and row[0]:
            return row[0], None
    return None, None


def extract(path: Path, kernel: set[str]) -> tuple[list[str], list[str], list[str]]:
    text = strip_comments(path.read_text(encoding="utf-8", errors="replace"))

    commands: list[str] = []
    for pattern in COMMAND_PATTERNS:
        for name in re.findall(pattern, text):
            if name in PRIMITIVES or name in kernel:
                continue
            if name not in commands:
                commands.append(name)

    environments: list[str] = []
    for pattern in ENV_PATTERNS:
        for name in re.findall(pattern, text):
            if name not in environments:
                environments.append(name)

    references: list[str] = []
    for group in re.findall(REQUIRE_PATTERN, text):
        for name in group.split(","):
            name = name.strip()
            if re.fullmatch(r"[A-Za-z0-9-]+", name):
                ref = name + ".sty"
                if ref not in references:
                    references.append(ref)
    for name in re.findall(LOADCLASS_PATTERN, text):
        ref = name.strip() + ".cls"
        if ref not in references:
            references.append(ref)

    return commands, environments, references


def main() -> None:
    parser = argparse.ArgumentParser(description="texlab の補完データベースにパッケージを追加する")
    parser.add_argument("packages", nargs="+", help="パッケージ名 (例: lua-ul, foo.cls)")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="completion.json.gz のパス")
    parser.add_argument("--dry-run", action="store_true", help="書き込まずに抽出結果だけ表示")
    parser.add_argument("--replace", action="store_true", help="既存エントリをマージせず置き換える")
    parser.add_argument("--cmd", action="append", default=[], metavar="NAME",
                        help="追加するコマンド名を手動指定 (バックスラッシュ無し, 複数回可)")
    parser.add_argument("--env", action="append", default=[], metavar="NAME",
                        help="追加する環境名を手動指定 (複数回可)")
    parser.add_argument("--install", action="store_true", help="追加後に cargo install でビルド・インストール")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    with gzip.open(args.db, "rt", encoding="utf-8") as f:
        db = json.load(f)
    # LaTeX カーネルのコマンド (\renewcommand で上書きされるだけのものを除外するため)
    kernel = {c["name"] for p in db["components"] if not p["fileNames"] for c in p["commands"]}

    changed = False
    for package in args.packages:
        file_name = normalize_file_name(package)
        stem = file_name.rsplit(".", 1)[0]
        path = kpsewhich(file_name)
        if path is None and not (args.cmd or args.env):
            print(f"[{file_name}] 見つかりません (kpsewhich)。スキップします")
            continue

        commands, environments, references = extract(path, kernel) if path else ([], [], [])
        commands += [c.lstrip("\\") for c in args.cmd if c.lstrip("\\") not in commands]
        environments += [e for e in args.env if e not in environments]

        print(f"[{file_name}] {path or '(ファイル無し, 手動指定のみ)'}")
        print(f"  コマンド ({len(commands)}): {', '.join(commands) or '-'}")
        print(f"  環境     ({len(environments)}): {', '.join(environments) or '-'}")
        print(f"  依存     ({len(references)}): {', '.join(references) or '-'}")

        existing = next((c for c in db["components"] if c["fileNames"] == [file_name]), None)
        if existing is None or args.replace:
            if existing is not None:
                db["components"].remove(existing)
            entry = {"fileNames": [file_name], "references": [], "commands": [], "environments": []}
            db["components"].append(entry)
            print("  -> 新規エントリとして追加" if existing is None else "  -> 既存エントリを置き換え")
        else:
            entry = existing
            print("  -> 既存エントリにマージ")

        known = {c["name"] for c in entry["commands"]}
        added = [c for c in commands if c not in known]
        entry["commands"] += [{"name": c, "image": None, "glyph": None, "parameters": []} for c in added]
        entry["environments"] += [e for e in environments if e not in entry["environments"]]
        entry["references"] += [r for r in references if r not in entry["references"]]
        print(f"  新しく追加されたコマンド: {', '.join(added) or '(なし)'}")

        if not any(m["name"] == stem for m in db["metadata"]):
            caption, description = tlmgr_info(stem)
            db["metadata"].append({"name": stem, "caption": caption, "description": description})
            print(f"  メタデータ追加: {caption or '(説明なし)'}")

        changed = True

    if args.dry_run:
        print("\n--dry-run のため書き込みません")
        return
    if not changed:
        return

    backup = args.db.with_suffix(args.db.suffix + ".bak")
    if not backup.exists():
        shutil.copy2(args.db, backup)
        print(f"\nバックアップ: {backup}")
    with gzip.open(args.db, "wt", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, separators=(",", ":"))
    print(f"書き込み完了: {args.db}")

    if args.install:
        cargo = shutil.which("cargo") or str(Path.home() / ".cargo" / "bin" / "cargo")
        subprocess.run([cargo, "install", "--path", str(REPO / "crates" / "texlab"), "--locked"], check=True)
        print("インストール完了。エディタで言語サーバーを再起動してください")
    else:
        print("反映するには --install を付けるか cargo install --path crates/texlab --locked を実行してください")


if __name__ == "__main__":
    main()
