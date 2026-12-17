"""Localização geométrica de blocos verticais A–E em cadernos impressos."""
import numpy as np
from PIL import Image, ImageOps


def margin(image):
    page = ImageOps.exif_transpose(image).convert("L")
    if page.width > page.height or page.height < 850:
        return None
    # Normaliza a escala e conserva apenas a faixa que contém os rótulos.
    return np.asarray(page.crop((0, 0, int(page.height * .125), page.height))
                      .resize((250, 2000), Image.Resampling.LANCZOS))


def _runs(indices):
    return np.split(indices, np.flatnonzero(np.diff(indices) > 2) + 1)


def _labels(ink):
    # Os rótulos intactos têm uma margem livre e um parêntese à direita.
    # O rótulo circulado pode desaparecer por completo no OCR.
    candidates = []
    for x in range(12, ink.shape[1] - 28, 3):
        strip = ink[:, x:x+20]
        rows = np.flatnonzero(strip.sum(axis=1) >= 3)
        for run in _runs(rows):
            if not 12 <= len(run) <= 24:
                continue
            y = int((run[0] + run[-1]) // 2)
            if y < 14 or y > len(ink)-15:
                continue
            if ink[y-7:y+8, x-9:x].sum() > 10:
                continue
            if strip[y-6:y+7, :5].sum() < 14 or strip[y-6:y+7, 14:].sum() < 14:
                continue
            if ink[y-14:y-10, x:x+19].sum() + ink[y+11:y+15, x:x+19].sum() > 13:
                continue
            candidates.append((x, y))
    return candidates


def grids(ink):
    labels = _labels(ink)
    if not 3 <= len(labels) <= 320:
        return []
    xs, ys = np.array(labels).T
    axis = max(xs, key=lambda x: np.count_nonzero(abs(xs-x) <= 8))
    valid = abs(xs-axis) <= 16
    xs, ys = xs[valid], ys[valid]
    if len(xs) > 120:
        return []
    groups = []
    for x, y in zip(xs, ys):
        nearby = (abs(xs-x) <= 12) & (abs(ys-y) < 214)
        for end in ys[nearby & (ys >= y + 35)]:
            for n in (4, 3, 2, 1):
                step = (end-y) / n
                if not 35 <= step <= 53:
                    continue
                for offset in range(5-n):
                    top = y - offset * step
                    if top < 10 or top + step * 4 > len(ink)-10:
                        continue
                    row = np.rint((ys-top)/step).astype(int)
                    error = abs(ys-top-row*step)
                    fits = nearby & (error < 5) & (row >= 0) & (row <= 4)
                    count = len(set(row[fits]))
                    if count < 2:
                        continue
                    # Prévia da posição das cinco letras, incluindo as encobertas.
                    slope, left = np.polyfit(row[fits], xs[fits], 1)
                    pitch, start = np.polyfit(row[fits], ys[fits], 1)
                    if abs(slope) > 3:
                        continue
                    grid = [(round(left+i*slope), round(start+i*pitch)) for i in range(5)]
                    score = count * 1.5 - error[fits].mean() * .3
                    ex, ey = grid[-1]
                    score -= min(6, ink[ey+30:ey+59, ex:ex+24].sum()/30)
                    ax, ay = grid[0]
                    score -= min(3, ink[max(0,ay-43):ay-30, ax:ax+20].sum()/45)
                    for i, (a, b) in enumerate(grid):
                        if a < 8 or b < 10 or b >= len(ink)-10:
                            score -= 10
                            continue
                        label = ink[b-7:b+8, a:a+20]
                        score += min(3, label.sum()/42)
                        score -= min(3, ink[b-6:b+7, a-7:a].sum()/30)
                        score += min(1, ink[b-7:b+7, a+25:a+60].sum()/70)
                        score -= min(2, ink[b+13:b+25, a+24:a+60].sum()/50)
                        score -= min(2, ink[b+14:b+24, a:a+20].sum()/35)
                        if i == 4:
                            score += label[:, :4].mean() + label[-3:, :11].mean()
                    groups.append((score, grid))
    chosen = []
    for score, grid in sorted(groups, reverse=True):
        if score >= 12 and all(abs(grid[0][1]-g[0][1]) > 215 for g in chosen):
            chosen.append(grid)
    return sorted(chosen, key=lambda g: g[0][1])


def read_grid(strip, grid):
    """Exige tinta em três lados do rótulo. Um risco no texto não basta."""
    marked = []
    uncertain = False
    for letter, (x, y) in zip("ABCDE", grid):
        if x < 15 or y < 24 or y+24 >= len(strip):
            uncertain = True
            continue
        window = strip[y-23:y+23, x-15:x+20]
        dark = window < 160
        faint = window < 200
        left = dark[10:37, 1:13].sum()
        above = dark[:13, 9:].sum()
        below = dark[34:, 9:].sum()
        # Margem cortada, sombra de dobra ou letra coberta.
        if dark[11:35, 11:33].mean() > .60 or above > 190 or left > 245:
            uncertain = True
        elif left >= 25 and min(above, below) >= 22:
            marked.append(letter)
        elif (faint[9:37, :13].sum() >= 22 or
              min(faint[:13, 9:].sum(), faint[34:, 9:].sum()) >= 40):
            uncertain = True
    if uncertain or len(marked) > 1:
        return "?"
    return marked[0] if marked else ""


def read_booklet(image):
    strip = margin(image)
    if strip is None:
        return []
    return [read_grid(strip, grid) for grid in grids(strip < 145)]
