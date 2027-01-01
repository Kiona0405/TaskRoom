# Task Room — みんなの仕事部屋

![仕事部屋のデモ](preview.png)

## Mac アプリ

Finder の「移動」→「フォルダへ移動」で `~/Applications` を開き、Task Room を起動します。ターミナルなら `open "$HOME/Applications/Task Room.app"` でも起動できます。Mac 版は Web サーバーを使用しません。

- 起動時は Task Room に入室中の人物を表示します。「Codex に戻る」で記録ファイルの監視を終了し、現在の人物に戻ります。「記録を開く」で選んだファイルを2秒ごとに確認し、各 ID の最新の報告に基づいて人物を表示します。tmux のペインは自動登録しません。
- 「記録を開く」で進捗ファイルを選択します。Mac 版は `~/TaskRoom/targets.json` に登録した ID だけ移動できます。下記の移動先登録の手順 1～3 を使い、手順 4 のサーバー起動は省略します。

開発版を再ビルドして起動するには、起動中の Task Room を終了し、このディレクトリで次のコマンドを実行します。

```sh
make run
```

`make run` は PATH または Homebrew から Python 3.11 以上を検出し、初回に仮想環境を作成します。開発版（`dist/dev/Task Room.app`）はこのディレクトリと `.venv` を使用します。初回に Python を指定する場合は `make run PYTHON=python3.11` を使います。

配布用のアプリは `make build` で `dist/release/Task Room.app` に作成します。`~/Applications` のアプリは上書きしません。

## ブラウザ版


`open -a "Google Chrome" index.html` で9人のデモを起動します。「次のイベント」で移動、「記録を開く」で example.jsonl などを選択します。人物にカーソルを合わせると概要、クリックすると最新50件の履歴を表示します。

## 進捗ファイル

[エージェント報告仕様](AGENT_INTERFACE.md) に従って、各エージェントが UTF-8 の JSONL に現在の状態を追記します。[記録例](agent.example.jsonl) を「記録を開く」で選ぶと、担当変更を含む履歴を確認できます。既存の example.jsonl も読み込めます。AI のフックと Pod からの転送は未実装です。

## tmux へ移動する

Mac 版のライブ表示では、ローカルの人物をクリックすると Codex を起動した tmux のセッション、ウィンドウ、ペインに移動します。標準の tmux サーバーにクライアントを接続しておいてください。Shift＋クリックで履歴を開けます。Pod のライブ表示ではクリックで履歴を開きます。

記録ファイルで移動先を指定する場合は次の手順を使います。

Mac 側の tmux と、そこから kubectl exec で接続中の Pod 側の tmux が対象です。既定の tmux ソケットを使います。Mac 側には iTerm2、kubectl、tmux、Python 3.10 以上が必要です。

1. Mac 側で `tmux list-panes -a -F '#{session_name} #{pane_id} #{pid}-#{pane_pid}'` を実行し、接続元の pane と identity を確認します。Pod 側でも同じコマンドで移動先を確認します。
2. Pod 側で `tmux list-clients -F '#{client_tty} #{client_pid} #{session_name}'` を実行し、Mac の接続に対応する先頭2項目を client に記入します。
3. `cp targets.example.json targets.json` で設定を作成し、エージェント ID と各値を置き換えます。Mac のみの作業なら remote 項目を丸ごと省けます。移動先は信頼するローカル設定だけに登録してください。
4. `python3 room.py example.jsonl --targets targets.json` を実行し、表示された URL を開きます。実運用では example.jsonl を自分の進捗ファイルに変更します。終了は Ctrl+C です。
5. 登録した人物をクリックします。リモートのクライアントを切り替え、同梱の focus.shで Mac のペインに移動します。共有中の tmux セッションでは他の閲覧者にもウィンドウ変更が見えることがあります。

設定変更時はサーバーを再起動します。切断時の自動再接続はありません。再接続や Pod の再作成後は ID、PID、接続元と接続先の対応を再確認してください。実際の接続先の組み合わせまでは自動判定できません。動作確認には `python3 test_room.py` を使います（模擬コマンドのみ）。

## Codex の人物を表示する（Mac 版）

1. 起動中の Task Room を終了し、このディレクトリで `make run` を実行します。開発版が開きます。
2. 信頼済みのこのリポジトリで `codex` を起動し、初回は `/hooks` で [プロジェクトの5つのコマンド](.codex/hooks.json) を確認して有効にします。[Codex のフック設定](https://learn.chatgpt.com/docs/hooks)に従い、変更後は再度確認してください。
3. Codex を閉じて `codex` で新しいセッションを開始すると、約2秒でラウンジに人物が登場します。別のターミナルでもう一度実行すると2人目が登場します。`make codex` は互換用の別名です。
4. Codex に次の例を入力してください。

> Task Room の update_status で作業を「表示色の決定」、状態を working、詳細を「色を確認中」と報告してください。ask_choice で「表示色は？」と「青」「緑」の2択を一度だけ送り、返された question_id で get_choice を wait_seconds=30 で呼んでください。pending なら同じ ID で再確認し、回答が届いたら complete_task で選ばれた色を報告してください。期限切れの場合は選ばずに停止してください。

5. Mac アプリの上部で色を選びます。作業中に戻った後、完了するとラウンジへ移ります。すぐに完了すると途中の表示を飛ばすことがあります。人物を Shift＋クリックすると最新50件の履歴を確認できます。

### スキルと他のプロジェクトでの利用

- 入退室は SessionStart と SessionEnd が担当します。人物が表示されない場合は `/hooks`、進捗報告や相談が使えない場合は `/mcp` で taskroom を確認してください。MCP の起動・再接続だけでは入退室しません。
- 入室後に `$task-room 状態`、`$task-room 退出`、`$task-room 入室`、`$task-room 名前を検索担当に変更` を使えます。明示的に退出した場合は手動で再入室するか、次のセッション開始時に自動入室します。
- 他のプロジェクトでも自動入室させたい場合だけ、このディレクトリで一度 `make install-skill` を実行します。ユーザーの Codex 設定に taskroom MCP と5つのコマンドフックを追加し、`~/.agents/skills/task-room` にスキルへのリンクを作成します。表示された5件と共通コマンドを確認し、`y` で一括承認して新しい Codex セッションを開始します（Codex CLI 0.180.0 で確認）。Enter または `n` で登録のみ行い、後から `/hooks` で承認できます。TaskRoom リポジトリ内のプロジェクトフックは別途 `/hooks` で確認してください。このリポジトリは移動せずに使ってください。解除は `/hooks` で追加分を無効にし、 `codex mcp remove taskroom` と、作成したシンボリックリンクの削除で行います。

### 状態と操作

| タイミング | 状態・動作 |
| --- | --- |
| SessionStart | 1セッションに1人を登録。指示待ちでラウンジに表示 |
| UserPromptSubmit（フック使用時） | 新しいタスク ID で作業中に移動 |
| ask_choice | 相談待ちに移動。未回答の質問は1人1件 |
| 回答 | 作業中に復帰。選んだ内容は get_choice で取得 |
| Interrupt ／ 質問の期限切れ | 停止中。未回答の質問がある場合は相談を優先 |
| Stop（フック使用時） | 作業中の人物のみ完了へ。応答が終わったことを表し、成果の検証は行わない |
| SessionEnd | 人物、履歴、未回答の質問を削除。強制終了時は Mac アプリが親プロセスの終了を検出して削除 |

`register_agent` で表示名を変更でき、`get_status` で現在の報告を読み取れます。`update_status` はタスク名・状態・詳細を更新し、`complete_task` は結果を記録します。`unregister_agent` で明示的に退出できます。再入室には `register_agent` を使用します。

表示名は起動時の tmux セッション名、取得できない場合は Codex とプロセス番号です。`TASKROOM_NAME=検索担当 codex` で指定もできます。フックの session_id と MCP 呼び出しの threadId を対応させます。プロンプトと応答の全文はフックから保存しません。具体的な作業名や詳細には MCP の報告を使います。会話の切り替えだけでは即時に退出しません。設定前から起動中のセッションは開き直してください。

同じ Mac の同一ユーザーで実行します。質問は2〜5択、単一選択です。進捗ファイルとは独立して最大20件ずつ表示します。Codex が確認を続けている間だけ回答を受け取れます。終了したセッションの再開やコマンド実行の承認には使えません。

データは `~/Library/Application Support/Task Room/choices.sqlite3` に保存します。期限は質問作成から1時間で、期限切れの行は次の質問作成時に削除します。秘密情報は入力しないでください。MCP は標準入出力を使い、ネットワーク待受はありません。

テストは `.venv/bin/python -m unittest` と `node test_reports.js` で実行できます。

## Kubernetes 上の Codex を Mac に表示する

Mac から指定した Pod に [kubectl exec -i](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_exec/) で接続し、標準入出力を使って進捗と選択式の質問・回答を同期します。Mac 側の受信用ポートや Kubernetes Service は不要です。自分が管理する信頼済みのコンテナを対象にしてください。

### 初回の登録

Mac の kubectl で対象の Pod を参照して exec できること、コンテナの非対話環境で `python3`（3.11 以降）と `codex` が使えることを確認します。exec と Codex は同じコンテナ、ユーザー、HOME、CODEX_HOME、Task Room のデータベースを使う必要があります。

以下は例です。Mac 側の TaskRoom ディレクトリで実行し、コンテキスト、名前空間、Pod 名、コンテナ名を実際の値に置き換えます。

```sh
kubectl config current-context
kubectl -n default get pods -o 'custom-columns=NAME:.metadata.name,CONTAINERS:.spec.containers[*].name'
make k8s-add CONTEXT=minikube NAMESPACE=default POD=dev-01 CONTAINER=app
```

- `CONTEXT` の既定値は kubectl の現在のコンテキスト、`NAMESPACE` は `default` です。複数の Pod は1件ずつ登録します。
- `k8s-add` は実行に必要なソースだけをコンテナの `~/.local/share/task-room` に配置します。同じ場所の管理対象ファイルは再登録で更新されます。Mac の認証情報やローカルの記録は送りません。
- コンテナ内でユーザー用の MCP サーバー設定、5つの Hooks、スキルのリンクを追加し、成功後に Mac の `~/TaskRoom/k8s.json` に接続先を保存します。
- Pod 側の Codex で `/hooks` から Task Room の5件を確認して有効にし、Codex を開き直します。Mac 側では起動中の Task Room を終了し `make run` を実行します。以後は登録した Pod にアプリが自動で接続します。

### 表示・再接続・解除

Pod の人物には ☁ が付きます。人物の詳細で接続先、作業内容、履歴を確認できます。質問への回答は送信元のコンテナに返します。ローカルと合わせた人物の表示上限は10人です。

同期は約2秒間隔です。応答が12秒以内に来ない場合や切断を検知した場合は該当 Pod の人物と質問を非表示にし、5秒後に再接続を試みます。接続できないときはアプリ上部の接続先、kubectl の権限、Pod の起動状況、コンテナの HOME を確認してください。Mac が停止している間に終了したセッションの履歴は取得できません。

```sh
make k8s-remove CONTEXT=minikube NAMESPACE=default POD=dev-01 CONTAINER=app
```

解除は Mac の登録だけを削除します。アプリを再起動すると反映されます。Pod の名前が変わった場合は古い接続先を解除して新しい Pod を登録してください。コンテナのホームが永続化されていない場合も再登録が必要です。
