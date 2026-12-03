import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
for f in fm.findSystemFonts():
    if "NotoSansCJK" in f: fm.fontManager.addfont(f)
plt.rcParams["font.family"] = "Noto Sans CJK KR"

years = list(range(2007, 2021))
vals = [20.6,29.5,23.1,16.1,18.4,16.5,9.5,9.6,3.9,4.9,3.4,4.2,3.4,3.5]
blue, ink, ink2, grid, base = "#257de0", "#191919", "#666666", "#e7e7e7", "#c2c2c2"

fig, ax = plt.subplots(figsize=(9, 5.0), dpi=200)
ax.axvspan(2012.5, 2020.5, color="#f2f2f2", lw=0, zorder=0)
ax.text(2016.5, 31.5, "분석에 쓴 기간 (2013~2020년 시작)", ha="center", va="top", fontsize=9.5, color=ink2)
ax.plot(years, vals, color=blue, lw=2, zorder=3, solid_capstyle="round")
ax.plot(years, vals, "o", color=blue, ms=5, mec="#ffffff", mew=1.5, zorder=4)
ax.annotate("2008년 29.5%", (2008, 29.5), xytext=(2008.35, 29.5), va="center", fontsize=9.5, color=ink)
ax.annotate("2020년 3.5%", (2020, 3.5), xytext=(2020, 6.2), ha="center", fontsize=9.5, color=ink)

ax.set_xlim(2006.5, 2020.9); ax.set_ylim(0, 33)
ax.set_xticks([2007, 2010, 2013, 2016, 2020])
ax.set_yticks(range(0, 31, 10)); ax.set_yticklabels([f"{v}%" for v in range(0, 31, 10)])
ax.tick_params(colors=ink2, labelsize=9.5, length=0)
ax.grid(axis="y", color=grid, lw=0.8); ax.set_axisbelow(True)
for s in ["top", "right", "left"]: ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color(base); ax.spines["bottom"].set_bounds(2007, 2020)

fig.text(0.06, 0.94, "시작연도별, 계획보다 2연차 이상 일찍 끊긴 과제 비율", fontsize=13, color=ink, weight="bold")
fig.text(0.06, 0.895, "2년 이상으로 계획된 과제 중 · 계획 종료가 2024년 이전인 과제", fontsize=9.5, color=ink2)
fig.text(0.06, 0.02, "자료: 과학기술정보통신부, NTIS R&D데이터(2007~2024). 필자 집계.", fontsize=8.5, color=ink2)
plt.subplots_adjust(left=0.07, right=0.97, top=0.85, bottom=0.11)
plt.savefig("ep5_break_by_start_year.png", facecolor="#ffffff")
