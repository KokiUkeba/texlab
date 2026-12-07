[![CI](https://github.com/latex-lsp/texlab/workflows/CI/badge.svg)](https://github.com/latex-lsp/texlab/actions)
[![Wiki](https://img.shields.io/badge/docs-Wiki-success)](https://github.com/latex-lsp/texlab/wiki)
[![GitHub release](https://img.shields.io/github/release/latex-lsp/texlab?label=github)](https://github.com/latex-lsp/texlab/releases)
[![CTAN](https://img.shields.io/ctan/v/texlab)](https://ctan.org/pkg/texlab)

# TexLab（個人用フォーク）

[TexLab](https://github.com/latex-lsp/texlab) は、[LaTeX](https://www.latex-project.org/) 用の
[Language Server Protocol](https://microsoft.github.io/language-server-protocol) サーバーです。
LSP に対応したエディタ（Zed、VS Code、Neovim など）で、コマンドの補完・定義ジャンプ・診断・ビルドなどが使えるようになります。

このリポジトリは上流 [latex-lsp/texlab](https://github.com/latex-lsp/texlab) の個人用フォークで、
**補完データベースに無いパッケージのコマンドを自分で追加できるようにしたもの**です。

![Demo](images/demo.gif)

## 上流との違い

| 追加・変更したもの | 内容 |
| --- | --- |
| `crates/completion-data/data/completion.json.gz` | `lua-ul` パッケージ（`\highLight`、`\underLine`、`\strikeThrough` など）を追加 |
| `scripts/add_package.py` | インストール済みの `.sty` / `.cls` からコマンドを抜き出して補完データベースに追加するスクリプト |

変更は `local/lua-ul-completion` ブランチにあります。

---

## なぜパッケージのコマンドが補完されないことがあるのか

TexLab は、TeX ディストリビューションの `.sty` ファイルを**読みません**。
`\usepackage{foo}` と書いたときに補完に出るのは、TexLab のバイナリに埋め込まれた
補完データベース（`completion.json.gz`）に登録されている `foo.sty` のコマンドだけです。

そのため、次のような場合は補完に出てきません。

- パッケージがデータベースに登録されていない（例：もともとの `lua-ul`）
- パッケージは登録されているが、新しいバージョンで追加されたコマンドが入っていない

このフォークでは、`scripts/add_package.py` でデータベースにパッケージを追加し、
TexLab をビルドし直すことでこの問題を解決します。

---

## パッケージ（.sty）を補完に追加する方法

### 必要なもの

- **TeX Live などの TeX ディストリビューション**：`kpsewhich` が使えること（`.sty` の場所を探すのに使います）
- **Python 3**
- **Rust**（[rustup](https://rustup.rs/) でインストール）：TexLab のビルドに使います

### 手順

以下はすべてこのリポジトリのフォルダ（例：`C:\Users\<ユーザー名>\Desktop\texlab`）で実行します。

#### 1. 補完に入っているか確認する

```shell
python scripts/add_package.py パッケージ名 --dry-run
```

`--dry-run` を付けると、**何も書き換えずに**、抜き出されるコマンド・環境と、
データベースの現在の状態（「新規エントリとして追加」か「既存エントリにマージ」か）を表示します。

出力例：

```
[lua-ul.sty] c:\texlive\2026\texmf-dist\tex\lualatex\lua-ul\lua-ul.sty
  コマンド (11): newunderlinetype, LuaULSetHighLightColor, underLine, strikeThrough, highLight, ...
  環境     (0): -
  依存     (1): luacolor.sty
  -> 新規エントリとして追加
  新しく追加されたコマンド: newunderlinetype, LuaULSetHighLightColor, underLine, ...
```

- 「新しく追加されたコマンド: (なし)」なら、そのパッケージはすでに補完に入っています。
- 補完してほしいコマンドがリストに無い場合は、手順 3 の手動追加を使います。

#### 2. データベースに追加してインストールする

```shell
python scripts/add_package.py パッケージ名 --install
```

これで次のことがまとめて行われます。

1. `.sty` からコマンド・環境・依存パッケージを抜き出してデータベースに追加
2. TexLab をビルドして `~/.cargo/bin/texlab.exe` にインストール（数分かかります）

`--install` を付けずに実行した場合は、データベースの更新だけ行われます。
あとから次のコマンドでビルド・インストールできます。

```shell
cargo install --path crates/texlab --locked
```

#### 3. 拾えなかったコマンドを手動で追加する（必要なら）

スクリプトは `.sty` の中の `\newcommand`、`\NewDocumentCommand`、`\def` などを探しているだけなので、
**独自のマクロ経由で定義されるコマンドや、Lua 側で定義されるコマンドは拾えません**。
その場合は `--cmd`（コマンド）や `--env`（環境）で名前を指定します。バックスラッシュは不要です。

```shell
python scripts/add_package.py lua-ul --cmd LuaULResetUnderline
python scripts/add_package.py tabularray --env tblr --env longtblr
```

`--cmd` / `--env` は何回でも指定できます。

#### 4. エディタで反映する

インストールが終わったら、エディタの言語サーバーを再起動します。

- **Zed**：コマンドパレットで `editor: restart language server`
- **VS Code**：コマンドパレットで `Developer: Reload Window`

`.tex` ファイルで `\usepackage{パッケージ名}` を書いたあと、コマンドを途中まで入力して補完が出れば完了です。

### オプション一覧

| オプション | 説明 |
| --- | --- |
| `パッケージ名`（複数可） | `lua-ul` のように拡張子なしなら `.sty` として扱います。クラスは `foo.cls` のように拡張子を付けます |
| `--dry-run` | 抜き出した結果を表示するだけで、何も書き換えません |
| `--install` | 追加したあと、TexLab をビルドしてインストールします |
| `--cmd 名前` | コマンドを手動で追加します（複数回指定可） |
| `--env 名前` | 環境を手動で追加します（複数回指定可） |
| `--replace` | 既存のエントリにマージせず、作り直します |
| `--db パス` | 書き換えるデータベースのパスを指定します（通常は不要） |

### スクリプトが自動でやること・やらないこと

- **やること**
  - 既にデータベースにあるパッケージは、足りないコマンドだけを追加（マージ）します
  - `\RequirePackage` で読み込まれる依存パッケージも登録します（依存先のコマンドも補完に出るようになります）
  - パッケージの一行説明を `tlmgr` から取得して登録します
  - 初回の書き込み時に、データベースのバックアップ `completion.json.gz.bak` を同じフォルダに作ります
- **やらないこと**
  - `@`、`_`、`:` を含む内部コマンドは追加しません
  - LaTeX カーネルにすでにあるコマンド（`\renewcommand` で上書きされているだけのもの）は追加しません
  - 引数の情報は付けません（コマンド名だけが補完されます）

### 元に戻したいとき

```shell
# データベースを最後の commit の状態に戻す
git checkout -- crates/completion-data/data/completion.json.gz

# バックアップから戻す
copy crates\completion-data\data\completion.json.gz.bak crates\completion-data\data\completion.json.gz
```

戻したあとは、もう一度 `cargo install --path crates/texlab --locked` を実行してください。

### ビルドせずに済ませたいとき

プロジェクト内の `.tex` ファイルで `\newcommand` や `\NewDocumentCommand` を使ってコマンドを定義すると、
TexLab はそれをユーザー定義コマンドとして補完します。1〜2 個だけ補完したいときはこちらが手軽です。

---

## エディタの設定

### Zed

Zed の LaTeX 拡張は、デフォルトでは自分でダウンロードした TexLab を使います。
このフォークでビルドしたものを使わせるには、`settings.json`
（Windows では `%APPDATA%\Zed\settings.json`）に次を追加します。

```json
"lsp": {
  "texlab": {
    "binary": {
      "path": "C:\\Users\\<ユーザー名>\\.cargo\\bin\\texlab.exe"
    }
  }
}
```

### その他のエディタ

`~/.cargo/bin` を `PATH` に入れるか、各エディタの設定で TexLab の実行ファイルのパスを
`~/.cargo/bin/texlab`（Windows では `texlab.exe`）に指定してください。

---

## 上流の更新を取り込む

このリポジトリでは、リモートを次のように設定しています。

- `origin`：上流 `latex-lsp/texlab`
- `fork`：このフォーク `KokiUkeba/texlab`

```shell
git fetch origin
git switch local/lua-ul-completion
git rebase origin/master
git push --force-with-lease fork local/lua-ul-completion
```

上流が `completion.json.gz` を更新していると、rebase のときにこのファイルで競合します。
その場合は上流の版を採用し、追加したいパッケージをスクリプトで入れ直してください。

```shell
# rebase 中は --ours が上流の版（--theirs が自分の変更）
git checkout --ours crates/completion-data/data/completion.json.gz
python scripts/add_package.py lua-ul
git add crates/completion-data/data/completion.json.gz
git rebase --continue
```

---

## TexLab 本体について（上流の README より）

### 動作に必要なもの

- TeX ディストリビューションは必須ではありませんが、無いと文書のコンパイルはできません。
  [Tectonic](https://tectonic-typesetting.github.io/) でのコンパイルにも対応しています
  （設定例は[こちら](https://github.com/latex-lsp/texlab/wiki/Tectonic)）。
- Windows では [Microsoft Visual C++ 再頒布可能パッケージ](https://www.microsoft.com/en-US/download/details.aspx?id=48145)
  が必要になることがあります。

### ソースからのビルド

[Rust](https://rustup.rs/) の安定版を入れて、このフォルダで次を実行します。

```shell
cargo build --release        # target/release/texlab が作られる
cargo install --path crates/texlab --locked   # ~/.cargo/bin にインストール
```

### 使い方

エディタの拡張機能を入れれば、そのまま LaTeX ファイルの編集を始められます。
`%!TEX root` のようなマジックコメントは不要で、ファイル間の依存関係は TexLab が自動で解析します。
フォルダが複数あるプロジェクトでは `texlab.rootDirectory` の設定が必要になることがあります。

ビルドやフォワードサーチなどの設定項目については [Wiki](https://github.com/latex-lsp/texlab/wiki) を参照してください。

### 開発

`--release` を付けずにビルドするとデバッグビルドになります。テストは次で実行できます。

```shell
cargo test
```

### コントリビュート

上流への貢献方法は [CONTRIBUTING.md](CONTRIBUTING.md) を参照してください。

### メンテナー（上流）

- Patrick Förster (patrick.foerster@outlook.de)

### ライセンス

[GPL-3.0](https://choosealicense.com/licenses/gpl-3.0/)
