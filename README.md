# Motion-detective-game-controller

A motion detective game controller driven by PIC18F4520 microprocessor using C language.

用 PIC18F4520 讀取 GY-61（ADXL335）加速度計，再透過 HC-06 藍牙把資料送到電腦。電腦端的 Python 遊戲「史萊姆劍士」把麵包板當成劍：左右傾斜是劍的角度，前傾揮劍，後仰格擋。

遊戲規則和各關卡設計請看 [docs/game_design.md](docs/game_design.md)。

## 專案結構

| 路徑                  | 內容                                 |
| --------------------- | ------------------------------------ |
| `main.c`、`settings/` | PIC 韌體（XC8）                      |
| `test.c`              | 早期的單檔測試版韌體                 |
| `game/`               | Python 遊戲（pygame）                |
| `tools/hc06read/`     | macOS 專用的 HC-06 讀取工具（Swift） |
| `docs/`               | 遊戲設計文件                         |

## 硬體接腳

| 元件                                  | PIC18F4520 接腳                  |
| ------------------------------------- | -------------------------------- |
| GY-61 X_OUT / Y_OUT / Z_OUT           | Pin 2 / 3 / 4（AN0 / AN1 / AN2） |
| 按鈕（外接 10k 上拉電阻，按下時為 0） | Pin 33（RB0）                    |
| 狀態 LED                              | Pin 19（RD0）                    |
| UART TX → HC-06 RXD                   | Pin 25（RC6），9600 baud         |

## 韌體

用 MPLAB X 和 XC8 編譯 `main.c` 加上 `settings/*.c`，再燒錄到 PIC18F4520。

輸出格式由 [settings/config.h](settings/config.h) 裡的 `UART_GAME_MODE` 決定：

| 設定        | 輸出格式                                                                                             | 用途                            |
| ----------- | ---------------------------------------------------------------------------------------------------- | ------------------------------- |
| `1`（預設） | 每個迴圈送一行 `G,<dY>,<dZ>,<按鈕>`，約每秒 50 行。按鈕：0 沒事件、1 短按、2 長按                    | 給遊戲用，反應快                |
| `0`         | 約每 140 ms 送一行 `dX:.. dY:.. dZ:.. \| LR: .. FB: ..`，按鈕事件另外送 `[BTN] short` / `[BTN] long` | 用 PuTTY 或 `screen` 直接看數值 |

兩種格式遊戲都讀得懂，而且會自動判斷。用 `0` 的舊格式時資料比較慢（約 5 Hz），遊戲會自動放寬判定時間。

## 執行遊戲

### 1. 安裝（所有電腦都要做）

需要 Python 3.10 以上的版本。在專案根目錄執行：

```
pip install -r game/requirements.txt
```

會安裝 `pygame` 和 `pyserial`。

### 2. 依作業系統連線

HC-06 **一次只能連一台電腦**。換人玩之前，原本那台要先結束遊戲或中斷藍牙。

#### Windows

1. 在藍牙設定中配對 HC-06，PIN 通常是 `1234`。
2. 找出 HC-06 的 COM 埠：「裝置管理員」→「連接埠 (COM 和 LPT)」。如果有兩個，用「傳出」（Outgoing）的那一個。
3. 在專案根目錄執行，把 `COM5` 換成實際的號碼：

   ```
   python game\main.py --serial COM5
   ```

#### macOS

macOS 26 的系統點字服務會自動接上 HC-06，搶走它的序列通道，所以直接開 `/dev/cu.HC-06`（例如用 `screen`）會收不到資料，或只收到一行就停了。遊戲改用 `tools/hc06read`，直接透過系統的藍牙框架讀取資料。

1. 先在系統藍牙設定中配對 HC-06。
2. 安裝 Xcode Command Line Tools，然後編譯 `hc06read`。每台 Mac 只要做一次，編出來的執行檔不會放進 git：

   ```
   xcode-select --install
   tools/hc06read/build.sh
   ```

3. 執行遊戲。如果你的 HC-06 不是 `98-DA-60-0F-F1-13`，要用 `--address` 指定位址（位址可以在 `system_profiler SPBluetoothDataType` 的輸出裡找到）：

   ```
   python3 game/main.py
   python3 game/main.py --address xx-xx-xx-xx-xx-xx
   ```

   遊戲會自己在背景啟動 `hc06read`，**不要先開 `screen` 或 `hc06read`**，它們會互相搶連線。如果點字服務正佔著 HC-06，第一次連線大約要等 15 秒。

#### 沒有硬體

任何電腦都可以用鍵盤玩，方便測試畫面和關卡：

```
python game/main.py --keyboard
```

### 3. 其他參數

| 參數              | 說明                                                         |
| ----------------- | ------------------------------------------------------------ |
| `--level 3`       | 從第 3 關開始，方便測試                                      |
| `--keyboard`      | 用鍵盤代替控制器                                             |
| `--serial PORT`   | 序列埠（Windows 的 `COM5`、Linux 的 `/dev/rfcomm0`）         |
| `--address ADDR`  | HC-06 藍牙位址（macOS）                                      |
| `--hc06read PATH` | `hc06read` 的位置（macOS，預設是 `tools/hc06read/hc06read`） |

## 操作

| 動作             | 控制器       | 鍵盤   |
| ---------------- | ------------ | ------ |
| 劍的角度         | 左右傾斜     | ← / →  |
| 揮劍             | 從直立往前傾 | ↑      |
| 格擋             | 往後仰並維持 | 按住 ↓ |
| 開始／確認／暫停 | 短按按鈕     | Enter  |
| 重新校正         | 長按按鈕     | C      |
| 重新連線         | —            | R      |
| 除錯資訊         | —            | F1     |
| 返回／離開       | —            | Esc    |

第一次玩會先做 5 步角度校正：直立、最左、最右、前傾、後仰。每步照畫面指示擺好姿勢並停住 3 秒。結果存在 `game/calibration.json`，每台電腦、每個人各自一份，不會放進 git。

加速度計量的是**傾斜**（重力的方向），不是移動。請用手腕傾斜麵包板，不要整隻手臂推來推去，太猛的動作會被當成雜訊。

戰鬥中如果控制器斷線，遊戲會自動暫停並重新連線，資料恢復後倒數 3 秒再繼續。

## 常見問題

- **右上角一直顯示「沒有收到控制器資料」**：確認 HC-06 有電，燈在快閃（還沒有被連線）。也確認沒有其他電腦或程式正連著它。可以按 `R` 重新連線。
- **`ModuleNotFoundError: No module named 'pygame'`**：執行遊戲用的 Python 跟安裝套件用的不是同一個（常見於 conda 環境）。用 `python -m pip install -r game/requirements.txt` 裝到同一個 Python 裡。
- **角度怪怪的，或很難揮出某個角度**：長按按鈕重新校正。所有手感數值都在 [game/config.py](game/config.py)。

## 測試

```
python -m unittest discover game
```
