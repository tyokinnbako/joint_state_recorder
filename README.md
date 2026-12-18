# joint_state_recorder

![test](https://github.com/tyokinnbako/joint_state_recorder/actions/workflows/test.yml/badge.svg)

`sensor_msgs/msg/JointState` の関節角度を記録・再生する ROS 2 パッケージです。
記録停止時に CSV データ、時系列グラフ画像（PNG）、統計サマリ（TXT）を自動で出力します。
出力した CSV は速度倍率やループ再生を指定して再度トピックへ出版できます。

## 動作環境

- Ubuntu 24.04
- ROS 2 Jazzy Jalisco
- Python 3.12
- matplotlib 3.6.3（`python3-matplotlib`）

### 必要な外部ソフトウェア

```bash
$ sudo apt update
$ sudo apt install -y python3-matplotlib
```

## ノードと通信仕様

### `recorder`

関節角度のトピックを購読し、サービス呼び出しで記録の開始・停止を行います。
停止時に出力先ディレクトリへ日時入りファイル名（`joint_states_YYYYMMDD_HHMMSS.{csv,png,txt}`）で3ファイルを保存します。

- 購読トピック: `/joint_states`（`sensor_msgs/msg/JointState`、`topic_name` パラメータで変更可能）
- サービス:
  - `/recorder/start`（`std_srvs/srv/Trigger`）: 記録を開始します。
  - `/recorder/stop`（`std_srvs/srv/Trigger`）: 記録を停止し、CSV・PNG・TXT を出力します。
- パラメータ:
  - `output_dir`（デフォルト: `.`）: ファイルの出力先ディレクトリ
  - `topic_name`（デフォルト: `/joint_states`）: 購読するトピック名

### `player`

`recorder` が出力した形式の CSV ファイルを読み込み、記録時の経過時刻に合わせて関節角度を出版します。

- 出版トピック: `/joint_states`（`sensor_msgs/msg/JointState`、`topic_name` パラメータで変更可能）
- パラメータ:
  - `csv_path`（必須）: 読み込む CSV ファイルのパス
  - `speed`（デフォルト: `1.0`）: 再生速度の倍率（`0` より大きい有限値）
  - `loop`（デフォルト: `false`）: `true` で繰り返し再生
  - `topic_name`（デフォルト: `/joint_states`）: 出版するトピック名

## 使い方

ビルド後、コマンドを実行する各端末でワークスペースの `setup.bash` を読み込みます。

```bash
$ source ~/ros2_ws/install/setup.bash
```

### 再生する（`player`）

同梱のサンプル CSV を指定して `/joint_states` へ出版します（終了するときは `Ctrl + C` を押します）。

```bash
$ ros2 run joint_state_recorder player --ros-args -p csv_path:=$(ros2 pkg prefix joint_state_recorder)/share/joint_state_recorder/examples/sample_joint_states.csv -p speed:=0.5 -p loop:=true
```

別端末で出版内容を確認できます。

```bash
$ ros2 topic echo /joint_states
```

### 記録する（`recorder`）

1つ目の端末で `recorder` を起動します。

```bash
$ ros2 run joint_state_recorder recorder --ros-args -p output_dir:=.
```

2つ目の端末で記録を開始します。

```bash
$ ros2 service call /recorder/start std_srvs/srv/Trigger {}
```

3つ目の端末で `/joint_states` へ関節角度を流します（実機がない場合は同梱の `player` を使います）。

```bash
$ ros2 run joint_state_recorder player --ros-args -p csv_path:=$(ros2 pkg prefix joint_state_recorder)/share/joint_state_recorder/examples/sample_joint_states.csv
```

再生が終わったら、2つ目の端末で記録を停止して CSV・PNG・TXT を出力します。

```bash
$ ros2 service call /recorder/stop std_srvs/srv/Trigger {}
```

## 出力ファイルと入力 CSV の形式

- CSV: UTF-8（BOM 付き可）。1行目のヘッダは `time,<関節1>,<関節2>,...` で、1列目が経過時刻 [s]、2列目以降が各関節角度 [rad] です。
- PNG: 経過時刻に対する各関節角度の時系列グラフです。
- TXT: サンプル数、計測時間 [s]、各関節の最小値・最大値・平均値 [rad] を出力します。

`player` が読み込める CSV の条件は次のとおりです。

- 空行は無視されます。
- 関節名は空文字不可・重複不可で、1関節以上・データ1行以上が必要です。
- 各データ行はヘッダと同じ列数で、すべて有限の数値である必要があります（非数値・`NaN`・`inf`・オーバーフローする巨大値は不可）。
- `time` 列は逆行できません（同一時刻の行は許可されます）。

出力 TXT の例（`examples/sample_joint_states.csv` を記録した場合）:

```text
samples: 10
duration [s]: 0.900
joint: min [rad], max [rad], mean [rad]
joint1: 0.000000, 0.500000, 0.250000
joint2: -0.250000, 0.000000, -0.125000
joint3: 0.550000, 1.000000, 0.775000
```

## エラー・異常系仕様

### `recorder`

- 記録中の二重 `/recorder/start`、未記録時の `/recorder/stop`、有効データ 0 件時の `/recorder/stop`、存在しない・書き込み不可の `output_dir` は、ノードを停止させず `success: false` と理由メッセージを返します。
- 停止時に `output_dir` が書き込み不可になった場合や、CSV・TXT の書き込みに失敗した場合は、記録状態を維持したまま `success: false` を返します（PNG 出力のみ失敗した場合は CSV・TXT は保存済みで `success: false` を返します）。
- 次の条件に当たるメッセージは警告ログを出してスキップし、停止時の返答メッセージにスキップ件数を含めます。
  - `name` が空、空文字または重複を含む
  - `position` の要素数が `name` より少ない、または `NaN`・`inf` を含む
  - 先頭メッセージから関節名の集合が変わった（同じ関節の順序違いは先頭メッセージの列順に揃えて記録）
  - 時刻が逆行している（`header.stamp` が `0` の場合は受信時刻で補完）
- 同秒に複数回停止した場合はファイル名末尾に `_2`、`_3` のように連番を付けて上書きを防ぎます。
- `topic_name` が空文字または文字列以外の場合は、エラーログを出して終了コード `1` で終了します。

### `player`

- `csv_path` が未指定・存在しない・ディレクトリ・上記形式に違反する CSV の場合、`speed` が 0 以下・非有限値・数値以外（真偽値含む）の場合、`loop` が真偽値以外の場合、`topic_name` が空文字または文字列以外の場合は、エラーログを出して終了コード `1` で終了します。

## テスト

ワークスペースのルートでビルドとテストを実行します。

```bash
$ colcon build --packages-select joint_state_recorder
$ source install/setup.bash
$ colcon test --packages-select joint_state_recorder
$ colcon test-result --verbose
```

## ライセンス

- MIT License
- © 2026 Akira Niitsuma
