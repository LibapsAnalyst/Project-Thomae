import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm

for f in fm.findSystemFonts():
    if "NotoSansCJK" in f.replace(" ", "") or "NotoSansCJK" in f:
        fm.fontManager.addfont(f)
plt.rcParams["font.family"] = "Noto Sans CJK KR"
plt.rcParams["axes.unicode_minus"] = False

years = list(range(2008, 2025))
data = {
 "단년":      [65.7,51.4,49.0,53.3,45.9,50.6,51.5,50.3,48.5,42.5,46.4,48.2,38.3,33.3,34.2,41.7,37.6],
 "2연차":     [13.1,16.6,15.8,14.5,13.8,13.5,12.8,14.7,14.2,14.5,14.8,15.4,19.8,18.8,21.7,21.1,18.5],
 "3연차":     [12.9,19.5,22.2,20.4,28.7,26.4,24.8,27.8,26.3,31.3,27.3,25.6,23.9,28.5,26.0,20.3,20.5],
 "4~5연차":   [6.5,9.6,11.0,9.3,9.0,5.5,8.8,6.2,9.2,10.3,10.1,10.1,14.6,17.6,16.1,15.6,21.9],
 "6연차 이상": [1.8,3.0,2.1,2.4,2.6,4.1,2.1,1.0,1.7,1.3,1.4,0.7,3.4,1.7,2.1,1.4,1.5],
}
colors = ["#257de0","#f47230","#00b894","#f2a600","#ee7fac"]
ink, ink2, grid, base = "#191919", "#666666", "#e7e7e7", "#c2c2c2"

fig, ax = plt.subplots(figsize=(9, 5.2), dpi=200)
fig.patch.set_facecolor("#ffffff"); ax.set_facecolor("#ffffff")
for (name, vals), c in zip(data.items(), colors):
    ax.plot(years, vals, color=c, lw=2, solid_capstyle="round", label=name)
    ax.plot(years[-1], vals[-1], "o", color=c, ms=5, mec="#ffffff", mew=1.5)

# direct end labels (nudged to avoid overlap)
ends = {"단년": 37.6, "2연차": 18.5, "3연차": 20.5, "4~5연차": 21.9, "6연차 이상": 1.5}
ypos = {"단년": 37.6, "2연차": 16.2, "3연차": 19.6, "4~5연차": 23.4, "6연차 이상": 1.5}
for name in data:
    ax.annotate(f"{name} {ends[name]:.1f}%", (2024, ends[name]), xytext=(2024.35, ypos[name]),
                textcoords="data", va="center", fontsize=9.5, color=ink)

ax.set_xlim(2007.6, 2027.2)
ax.set_ylim(0, 70)
ax.set_xticks([2008, 2012, 2016, 2020, 2024])
ax.set_yticks(range(0, 71, 10))
ax.set_yticklabels([f"{v}%" for v in range(0, 71, 10)])
ax.tick_params(colors=ink2, labelsize=9.5, length=0)
ax.grid(axis="y", color=grid, lw=0.8); ax.set_axisbelow(True)
for s in ["top", "right", "left"]: ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color(base)
ax.spines["bottom"].set_bounds(2008, 2024)

fig.text(0.06, 0.95, "새로 시작한 과제의 계획 연차 비중", fontsize=13, color=ink, weight="bold")
fig.text(0.06, 0.905, "시작연도별, 과제 수 기준 · 계획 연차는 첫해에 적힌 총연구기간", fontsize=9.5, color=ink2)
leg = ax.legend(loc="upper center", bbox_to_anchor=(0.42, 1.02), ncol=5, frameon=False, fontsize=9.5,
                handlelength=1.6, columnspacing=1.2, labelcolor=ink2)
fig.text(0.06, 0.02, "자료: 과학기술정보통신부, NTIS R&D데이터(2007~2024). 필자 집계.", fontsize=8.5, color=ink2)
plt.subplots_adjust(left=0.07, right=0.98, top=0.83, bottom=0.1)
plt.savefig("/home/claude/thomae_drafts/charts/ep4_new_project_length.png", facecolor="#ffffff")
