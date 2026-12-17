# 耶鲁食堂硬菜雷达

每天自动汇总 Yale 各住宿学院的午餐和晚餐菜单，标出鱼、虾·海鲜、牛、羊分别在哪个学院、哪一天、午餐还是晚餐出现；食堂关门时显示 Closed。

另外会扫一遍 Yale 官方活动日历（events.yale.edu）和 YaleConnect，把介绍里写了提供食物的活动列成「Free food 雷达」。

- 网站每天早上自动更新（`.github/workflows/update.yml`），数据来自 Yale Hospitality 的 Nutrislice 公开菜单接口。
- 想马上更新：打开仓库的 **Actions** 标签 → 「更新菜单网站」→ **Run workflow**。
- 在自己电脑上运行：`python3 yale_menu.py --open`（只需要 Python 3，不用装任何包）。
- 想加别的类别（比如鸭、猪），改 `yale_menu.py` 开头的 `CATS`。

食堂可能临时换菜，以现场为准。
