# joint_state_recorder

![test](https://github.com/tyokinnbako/joint_state_recorder/actions/workflows/test.yml/badge.svg)

`sensor_msgs/msg/JointState` の関節角度を記録・再生する ROS 2 パッケージです。
記録停止時に CSV データ、時系列グラフ画像（PNG）、統計サマリ（TXT）を自動で出力します。
出力した CSV は速度倍率やループ再生を指定して再度トピックへ出版できます。

## 動作環境

- Ubuntu 24.04
- ROS 2 Jazzy Jalisco
- Python 3.12
- matplotlib（`python3-matplotlib`）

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

### 再生する（`player`）

同梱のサンプル CSV を指定して `/joint_states` へ出版します。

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

## 出力ファイル

- CSV: 1列目が経過時刻 [s]（`time`）、2列目以降が各関節角度 [rad] です。
- PNG: 経過時刻に対する各関節角度の時系列グラフです。
- TXT: サンプル数、計測時間 [s]、各関節の最小値・最大値・平均値 [rad] を出力します。

```text
samples: 10
duration [s]: 0.900
joint: min [rad], max [rad], mean [rad]
joint1: 0.000000, 0.500000, 0.250000
joint2: -0.250000, 0.000000, -0.125000
joint3: 0.550000, 1.000000, 0.775000
```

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
