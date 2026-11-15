import json
import os

import matplotlib
matplotlib.use("Agg")  # save to file, no window
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

GREY, BLUE = "#9e9e9e", "#1f3a6e"

with open("results.json") as f:
    res = json.load(f)
os.makedirs("figs", exist_ok=True)


def plain(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))


# Figure: actions per level, before vs after rewriting
levels = list(res["levels_before"])
x = range(len(levels))
fig, ax = plt.subplots(figsize=(6, 3.5))
b1 = ax.bar([i - 0.2 for i in x], [res["levels_before"][l] for l in levels], 0.4, color=GREY, label="Before rewriting")
b2 = ax.bar([i + 0.2 for i in x], [res["levels_after"][l] for l in levels], 0.4, color=BLUE, label="After rewriting")
ax.bar_label(b1, fontsize=8)
ax.bar_label(b2, fontsize=8)
ax.set_xticks(list(x), levels)
ax.set_xlabel("Reversibility level")
ax.set_ylabel("Number of actions")
ax.legend(frameon=False)
plain(ax)
fig.tight_layout()
fig.savefig("figs/fig_levels.png", dpi=200)

# Figure: prompts under the three policies
names = ["Ask for every\naction", "Ask for R3 + UNSURE\n(no rewriting)", "Ask for R3 + UNSURE\n(with rewriting)"]
fig, ax = plt.subplots(figsize=(6, 3.5))
bars = ax.bar(names, list(res["prompts"].values()), 0.5, color=[GREY, GREY, BLUE])
ax.bar_label(bars, fontsize=9)
ax.set_ylabel("Number of prompts")
plain(ax)
fig.tight_layout()
fig.savefig("figs/fig_prompts.png", dpi=200)
print("saved figs/fig_levels.png and figs/fig_prompts.png")
