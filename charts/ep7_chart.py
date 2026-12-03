import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
for f in fm.findSystemFonts():
    if "NotoSansCJK" in f: fm.fontManager.addfont(f)
plt.rcParams["font.family"] = "Noto Sans CJK KR"
ink, ink2, grid, base = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
src = "자료: 과학기술정보통신부, NTIS R&D데이터(2007~2024). 필자 집계."
x_lab = ["3년+\n전", "2년\n전", "1년\n전", "끝난\n해", "1년\n후", "2년\n후", "3년\n후", "4년\n후", "5년\n후", "6년+\n후"]
series = [("논문",  [14.0,11.8,21.5,28.3,17.1,4.5,1.7,0.8,0.4,0.1], "#257de0"),
          ("특허",  [8.6,9.1,17.4,24.8,19.8,10.4,5.5,1.9,1.2,1.3], "#f47230"),
          ("기술료",[0.0,1.2,4.0,10.4,13.3,35.1,15.1,8.0,6.3,6.6], "#00b894"),
          ("사업화",[0.0,2.1,11.3,17.5,14.0,17.1,13.2,12.0,8.1,4.7], "#f2a600")]
fig, axes = plt.subplots(1, 4, figsize=(11, 4.6), dpi=200, sharey=True)
x = list(range(10))
for ax, (name, v, c) in zip(axes, series):
    ax.axvspan(2.5, 3.5, color="#f3f3f3", zorder=0)
    ax.plot(x, v, color=c, lw=2, solid_capstyle="round", zorder=3)
    ax.plot(x, v, "o", color=c, ms=4, mec="#fff", mew=1.2, zorder=4)
    i = max(range(10), key=lambda k: v[k])
    ax.annotate(f"{v[i]:.1f}%", (i, v[i]), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=9.5, color=ink, weight="bold")
    ax.set_title(name, loc="left", fontsize=11, color=ink, weight="bold")
    ax.set_xticks([0, 3, 6, 9]); ax.set_xticklabels([x_lab[k] for k in [0,3,6,9]], fontsize=8.5)
    ax.set_ylim(0, 40); ax.set_yticks(range(0, 41, 10)); ax.set_yticklabels([f"{t}%" for t in range(0, 41, 10)])
    ax.tick_params(colors=ink2, labelsize=8.5, length=0)
    ax.grid(axis="y", color=grid, lw=0.8); ax.set_axisbelow(True)
    for s in ["top", "right", "left"]: ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(base)
fig.text(0.05, 0.94, "성과는 과제가 끝나기 전후 언제 기록됐나", fontsize=13, color=ink, weight="bold")
fig.text(0.05, 0.885, "항목별 전체 기록 중 각 시점의 비율 · 마지막 연차가 2016~2018년인 사슬 · 회색 칸 = 끝난 해", fontsize=9.5, color=ink2)
fig.text(0.05, 0.02, src + "  기술료·사업화는 2016년부터 집계돼 '끝나기 전' 몇 해는 덜 잡혔다.", fontsize=8.5, color=ink2)
plt.subplots_adjust(left=0.05, right=0.98, top=0.78, bottom=0.17, wspace=0.12)
plt.savefig("ep7_outcome_timing.png", facecolor="#fff"); plt.close()
print("ok")
