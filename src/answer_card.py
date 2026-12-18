"""Leitura do cartão V4 independente da transcrição de letras."""
import numpy as np
from PIL import Image, ImageOps

from src.exam_print import CORNERS, GUIDE, bubble


def _corner(ink, right, bottom):
    # A maior região compacta de tinta deve ser um quadrado de registro.
    x0, y0 = (475 if right else 0), (707 if bottom else 0)
    tile = ink[y0:y0+135, x0:x0+120]
    summed = np.pad(tile, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    counts = summed[10:, 10:] - summed[:-10, 10:] - summed[10:, :-10] + summed[:-10, :-10]
    if counts.max() < 90:
        return None
    ys, xs = np.where(counts >= 90)
    # Pode haver dois marcadores no canto de orientação.
    axis = xs.max() if right else xs.min()
    near = abs(xs-axis) <= 9
    return x0+xs[near].mean()+5, y0+ys[near].mean()+5


def _register(ink):
    found = [_corner(ink, right, bottom) for bottom in (False, True) for right in (False, True)]
    if None in found:
        return None
    rows = []
    for (x, y), (u, v) in zip(CORNERS, found):
        rows.extend([[x, y, 1, 0, 0, 0, -x*u, -y*u],
                     [0, 0, 0, x, y, 1, -x*v, -y*v]])
    try:
        a, b, c, d, e, f, g, h = np.linalg.solve(rows, np.ravel(found))
    except np.linalg.LinAlgError:
        return None

    def map_point(x, y):
        w = g*x+h*y+1
        return round((a*x+b*y+c)/w), round((d*x+e*y+f)/w)

    x, y = map_point(*GUIDE)
    if ink[y-4:y+4, x-4:x+4].sum() < 57:
        return None
    return map_point


def read_card(image):
    gray = ImageOps.exif_transpose(image).convert("L")
    if gray.width > gray.height:
        gray = gray.transpose(Image.Transpose.ROTATE_90)
    if gray.height < 700:
        return None
    gray = np.array(gray.resize((595, 842), Image.Resampling.LANCZOS))
    for pixels in (gray, gray[::-1, ::-1]):
        mapping = _register(pixels < 135)
        if mapping is None:
            continue
        answers, ambiguous = {}, []
        for i in range(60):
            dark, faint = [], []
            for j, letter in enumerate("ABCDE"):
                x, y = mapping(*bubble(i, j))
                area = pixels[y-3:y+3, x-3:x+3]
                score = (area < 165).sum()
                if score >= 22:
                    dark.append(letter)
                elif score >= 5 or (area < 202).sum() >= 10:
                    faint.append(letter)
            key = f"{i+1:02}"
            if faint or len(dark) > 1:
                ambiguous.append(key)
            elif dark:
                answers[key] = dark[0]
        return answers, ambiguous
    return None
