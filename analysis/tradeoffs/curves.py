"""Draw the two R1 comparisons in Figure 5 from the frozen validation grid."""
import argparse
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

HERE = Path(__file__).resolve().parent
LEARNERS = [('', 'Ridge'), ('LightGBM', 'LightGBM'),
            ('TCN', 'Temporal CNN'), ('Patch', 'Patch Transformer')]
CAPS = range(25, 256)
MATCH = 127
NAVY, TEAL, GRAY = '#193954', '#00786b', '#405c74'
STYLE = [('B', NAVY, (0, (3, 1.6)), 's'), ('R', TEAL, '-', 'o')]


def read_grid():
    """Pool disjoint windows at each validation allowance, keeping both leads."""
    data = {}
    with (HERE / 'grid.csv').open(encoding='utf8', newline='') as source:
        for r in csv.DictReader(source):
            key = r['model'], int(r['year']), int(r['cap'])
            if key in data:
                raise ValueError(f'Repeated annual result for {key}')
            data[key] = int(r['F']), int(r['H'])
    curves = {}
    for prefix, _ in LEARNERS:
        for suffix, *_ in STYLE:
            k = prefix + suffix
            curves[k] = [tuple(sum(p) for p in zip(data[k, 2025, n], data[k, 2026, n]))
                         for n in CAPS]
            for a, b in zip(curves[k], curves[k][1:]):
                if a[0] > b[0] or a[1] > b[1]:
                    raise ValueError(f'Expected nested alert sets for {k}')
    if len(data) != 2 * len(CAPS) * len(curves):
        raise ValueError('Unexpected model, allowance or year')
    return curves


def draw(output):
    curves = read_grid()
    match = CAPS.index(MATCH)
    limit = curves['B'][match][0]
    plt.rcParams.update({'pdf.fonttype':42, 'font.family':'DejaVu Sans',
                         'font.size':7.5, 'text.color':NAVY,
                         'axes.spines.top':False, 'axes.spines.left':False,
                         'axes.spines.right':False, 'axes.edgecolor':'#adc0d0'})
    fig, axes = plt.subplots(1, 4, figsize=(7, 127/72))
    fig.subplots_adjust(left=.039, right=.983, bottom=.333, top=.731, wspace=.19)
    fig.text(.003, .932, 'Storms warned', fontsize=8.2, weight='bold')
    handles = [Line2D([], [], color=c, ls=ls, marker=mk, ms=4.5, lw=1.2)
               for _, c, ls, mk in STYLE]
    fig.legend(handles, ['Bulletin', 'History'], ncol=2, bbox_to_anchor=(.385,1.02),
               loc='upper center', frameon=False, fontsize=8.1, borderpad=0)
    fig.text(.995, .932, 'Markers at 5% validation allowance',
             ha='right', fontsize=7.8)
    for j, (ax, (k, name)) in enumerate(zip(axes, LEARNERS)):
        ax.set_title(name, fontsize=8.35, fontweight='bold', pad=3.5)
        ax.set_xlim(0, 2500)
        ax.set_ylim(0, 50)
        ax.set_xticks([0, limit, 2400], ['0', f'{limit:,}', '2,400'])
        ax.set_yticks([0, 20, 40])
        ax.tick_params(length=0, pad=2, colors=GRAY, labelleft=(j==0))
        ax.set_axisbelow(True)
        ax.grid(axis='y', color='#d4e1e7', lw=.55)
        ax.axvline(limit, color='#7d91a2', lw=.86, ls=(0,(2,1.7)), zorder=0)
        center = (ax.get_position().x0 + ax.get_position().x1) / 2
        fig.add_artist(Rectangle((center-.105,.004),.21,.116,
                                 transform=fig.transFigure, fc='#eaf2f6', ec='none'))
        fig.text(center-.094, .06, 'Max at cap', va='center', fontsize=7.4, color=GRAY)
        for tag, color, line, marker in STYLE:
            points = curves[k+tag]
            # Steps connect nested validation rules; no intermediate cutoffs are fitted.
            ax.step(*zip(*points), where='post', color=color, ls=line, lw=1.12)
            x, y = points[match]
            ax.plot(x,y,color=color,marker=marker,ms=5.6,mec='white',mew=.7,zorder=4)
            above = (tag=='B') == (j>=2)
            dx, dy = (-5,5) if above else (5,-10)
            ax.annotate(str(y), (x,y), xytext=(dx,dy), textcoords='offset points',
                        ha='right' if above else 'left', color=color, fontsize=8,
                        weight='bold', bbox=dict(boxstyle='square,pad=.035',
                        facecolor='white', edgecolor='none'), zorder=5)
            # This is a retrospective maximum at an upper bound on test cost.
            best = max(h for f,h in points if f <= limit)
            x0 = center + (.004 if tag == 'B' else .059)
            fig.add_artist(Line2D([x0], [.06], marker=marker, ms=4.4, color=color,
                                  transform=fig.transFigure))
            fig.text(x0+.009, .06, str(best), weight='bold', va='center',
                     color=color, fontsize=8.0)
    fig.text(.451, .161, 'False alarm hours on test dates', fontsize=7.85, ha='right')
    fig.add_artist(Line2D([.486,.512], [.181,.181], color=GRAY, lw=.9,
                          ls=(0,(2,1.7)), transform=fig.transFigure))
    fig.text(.524, .161, f'Common test cap of {limit:,} h', fontsize=7.85, color=GRAY)
    fig.savefig(output / 'events.pdf', metadata={'CreationDate':None})
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, nargs='?', default=HERE)
    destination = parser.parse_args().output
    destination.mkdir(exist_ok=True, parents=True)
    draw(destination)
