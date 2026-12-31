# Task Room — みんなの仕事部屋

![仕事部屋のデモ](preview.png)

## Mac アプリ

Finder の「移動」→「フォルダへ移動」で `~/Applications` を開き、Task Room を起動します。ターミナルなら `open "$HOME/Applications/Task Room.app"` でも起動できます。Mac 版は Web サーバーを使用しません。

- 起動時は Mac の既定の tmux サーバーから最大10件のペインを2秒間隔で取得します。「接続中」はペインの存在を示し、AI の実行状態は判定しません。人物 →「tmux に移動」で同梱の `focus.sh` を呼びます。iTerm の操作許可を求められた場合は許可してください。
- 「デモに戻る」で9人のサンプル、「Mac の tmux」で実際のペインに切り替わります。
- 「記録を開く」で進捗ファイルを選択します。Mac 版は `~/TaskRoom/targets.json` に登録した ID だけ移動できます。下記の移動先登録の手順 1～3 を使い、手順 4 のサーバー起動は省略します。

開発用に再ビルドする場合はこのディレクトリで実行します。

```sh
/opt/homebrew/bin/python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-mac.txt
.venv/bin/python setup.py py2app --dist-dir dist/release
open "dist/release/Task Room.app"
```

## ブラウザ版


`open -a "Google Chrome" index.html` で9人のデモを起動します。「次のイベント」で移動、「記録を開く」で example.jsonl などを選択します。人物にカーソルを合わせると概要、クリックすると最新50件の履歴を表示します。

## 進捗ファイル

example.jsonl を参考に UTF-8 で1行に1イベントを追記します。タスクごとに固定の id を付けます。最初の行で name（人物名）、task、agent、pod を指定すると次回から省略できます。毎回必要なのは id、at（ISO 8601）、state、summary です。状態は working、waiting、blocked、done の4種類です。最後に追記された状態を採用します。最大10人、5 MB までです。監視対象は Mac 上のファイルです。AI のフックと Pod からの転送は未実装です。

## tmux へ移動する

Mac 側の tmux と、そこから kubectl exec で接続中の Pod 側の tmux が対象です。既定の tmux ソケットを使います。Mac 側には iTerm2、kubectl、tmux、Python 3.10 以上が必要です。

1. Mac 側で `tmux list-panes -a -F '#{session_name} #{pane_id} #{pid}-#{pane_pid}'` を実行し、接続元の pane と identity を確認します。Pod 側でも同じコマンドで移動先を確認します。
2. Pod 側で `tmux list-clients -F '#{client_tty} #{client_pid} #{session_name}'` を実行し、Mac の接続に対応する先頭2項目を client に記入します。
3. `cp targets.example.json targets.json` で設定を作成し、タスク ID と各値を置き換えます。Mac のみの作業なら remote 項目を丸ごと省けます。移動先は信頼するローカル設定だけに登録してください。
4. `python3 room.py example.jsonl --targets targets.json` を実行し、表示された URL を開きます。実運用では example.jsonl を自分の進捗ファイルに変更します。終了は Ctrl+C です。
5. 登録した人物の詳細画面で「tmux に移動」を押します。リモートのクライアントを切り替え、同梱の focus.shで Mac のペインに移動します。共有中の tmux セッションでは他の閲覧者にもウィンドウ変更が見えることがあります。

設定変更時はサーバーを再起動します。切断時の自動再接続はありません。再接続や Pod の再作成後は ID、PID、接続元と接続先の対応を再確認してください。実際の接続先の組み合わせまでは自動判定できません。動作確認には `python3 test_room.py` を使います（模擬コマンドのみ）。
