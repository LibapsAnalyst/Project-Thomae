import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
for f in fm.findSystemFonts():
    if "NotoSansCJK" in f: fm.fontManager.addfont(f)
plt.rcParams["font.family"] = "Noto Sans CJK KR"
ink, ink2, grid, base = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
src = "자료: 과학기술정보통신부, NTIS R&D데이터(2007~2024). 필자 집계."

# ---- 1. survival curves
series = [("3년", [100,96.3,92.3], "#257de0"),
          ("4년", [100,91.2,84.7,75.6], "#f47230"),
          ("5년", [100,95.1,89.7,85.1,79.2], "#00b894"),
          ("6년 이상", [100,88.7,81.5,69.1,62.3,57.4], "#f2a600")]
fig, ax = plt.subplots(figsize=(9, 5.2), dpi=200)
ypos = {"3년": 92.3, "4년": 75.6, "5년": 79.2, "6년 이상": 57.4}
for name, v, c in series:
    x = list(range(1, len(v)+1))
    ax.plot(x, v, color=c, lw=2, solid_capstyle="round", label=name)
    ax.plot(x[-1], v[-1], "o", color=c, ms=5, mec="#fff", mew=1.5)
    ax.annotate(f"{name} {v[-1]:.1f}%", (x[-1], v[-1]), xytext=(x[-1]+0.12, ypos[name]), va="center", fontsize=9.5, color=ink)
ax.set_xlim(0.8, 7.0); ax.set_ylim(50, 101)
ax.set_xticks(range(1, 7)); ax.set_xticklabels([f"{k}년째" for k in range(1, 7)])
ax.set_yticks(range(50, 101, 10)); ax.set_yticklabels([f"{v}%" for v in range(50, 101, 10)])
ax.tick_params(colors=ink2, labelsize=9.5, length=0)
ax.grid(axis="y", color=grid, lw=0.8); ax.set_axisbelow(True)
for s in ["top", "right", "left"]: ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color(base); ax.spines["bottom"].set_bounds(1, 6)
ax.legend(loc="lower left", frameon=False, fontsize=9.5, labelcolor=ink2, ncol=4)
fig.text(0.06, 0.94, "계획 길이별, 몇 년째까지 이어졌나", fontsize=13, color=ink, weight="bold")
fig.text(0.06, 0.895, "처음 설계 기준 계획 연차 · 2013~2020년 시작 과제 · 6년 이상은 6년째까지만 표시", fontsize=9.5, color=ink2)
fig.text(0.06, 0.02, src, fontsize=8.5, color=ink2)
plt.subplots_adjust(left=0.08, right=0.97, top=0.85, bottom=0.11)
plt.savefig("ep6_survival.png", facecolor="#fff"); plt.close()

# ---- 2. decomposition steps
fig, ax = plt.subplots(figsize=(9, 5.0), dpi=200)
labels = ["3년짜리 과제", "6년 이상 과제가\n3년짜리처럼 끊겼다면", "6년 이상 과제\n(실제)"]
vals = [92.3, 78.3, 52.0]
cols = ["#257de0", "#f9d27a", "#f2a600"]
bars = ax.bar(range(3), vals, width=0.55, color=cols, zorder=3)
for i, v in enumerate(vals):
    ax.text(i, v + 1.5, f"{v:.1f}%", ha="center", fontsize=11, color=ink, weight="bold")
ax.text(0.5, 94.5, "다리가 길어서\n−14.0%p (약 1/3)", ha="center", va="bottom", fontsize=9.5, color=ink2)
ax.text(1.5, 80.5, "돌이 더 미끄러워서\n−26.3%p (약 2/3)", ha="center", va="bottom", fontsize=9.5, color=ink2)
ax.set_xticks(range(3)); ax.set_xticklabels(labels, fontsize=9.5, color=ink)
ax.set_ylim(0, 108); ax.set_yticks(range(0, 101, 20)); ax.set_yticklabels([f"{v}%" for v in range(0, 101, 20)])
ax.tick_params(colors=ink2, labelsize=9.5, length=0)
ax.grid(axis="y", color=grid, lw=0.8); ax.set_axisbelow(True)
for s in ["top", "right", "left"]: ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color(base)
fig.text(0.06, 0.94, "계획대로 끝까지 간 비율, 그 차이는 어디서 왔나", fontsize=13, color=ink, weight="bold")
fig.text(0.06, 0.895, "가운데 막대 = 해마다 3.9%(3년짜리 과제의 평균)씩만 끊겼다고 가정한 값", fontsize=9.5, color=ink2)
fig.text(0.06, 0.02, src, fontsize=8.5, color=ink2)
plt.subplots_adjust(left=0.08, right=0.97, top=0.84, bottom=0.15)
plt.savefig("ep6_decomposition.png", facecolor="#fff"); plt.close()
print("ok")
