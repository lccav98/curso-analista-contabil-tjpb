"""A4 vetorial. O navegador e o PDF usam as mesmas coordenadas em pontos."""
import html
import unicodedata

from src.edition4 import SUBJECTS

WIDTH, HEIGHT = 595, 842
INK, GREEN, GRAY, FAINT = "162C36", "005B4D", "445C62", "D4E1DE"
# Centros em pontos na folha A4, com origem no alto à esquerda.
CORNERS = ((34, 34), (561, 34), (34, 808), (561, 808))
GUIDE = (62, 34)


def bubble(row, column):
    return (113 + (row // 30) * 258 + column * 37, 179 + (row % 30) * 20)


# Larguras conservadoras de Helvetica em milésimos de em.
ADVANCE = {}
for characters, value in ((" .,:;!ijlI'|", 280), ("ft()-/[]r", 380),
                          ("0123456789abcdeghknopqsuvxyz$+=", 562),
                          ("mwMW@%&", 940), ("ABCDEFGHKNOPQRSTUVXYZ", 790)):
    ADVANCE.update(dict.fromkeys(characters, value))
SUBS = str.maketrans({"−":"-", "≥":">=", "≤":"<=", "≠":"<>", "→":"->", "≈":"~",
                      "Δ":"delta", "√":"raiz de ", "∑":"soma", "π":"pi", "×":"×",
                      "₀":"0", "₁":"1", "₂":"2", "⁴":"^4", "⁵":"^5",
                      "∀":"para todo ", "∃":"existe ", "∧":" e ", "∨":" ou ", "¬":"não ", "⇒":" implica ", "↔":" se e somente se "})


def printable(value):
    return unicodedata.normalize("NFC", value).translate(SUBS)


def wrap(value, size, room, bold=False):
    lines, line, used = [], [], 0
    for word in printable(value).split():
        ascii_word = "".join(c for c in unicodedata.normalize("NFD", word)
                             if not unicodedata.combining(c))
        width = sum(ADVANCE.get(c, 770) for c in ascii_word) * size * (1.12 if bold else 1) / 1000
        if line and used + width > room:
            lines.append(" ".join(line))
            line, used = [], 0
        line.append(word)
        used += width + .30 * size
    return lines + [" ".join(line)]


class Page:
    def __init__(self, code, title, number, sheet=False):
        self.ops = []
        if not sheet:
            self.text(36, 40, "ATLAS   /   CONTÁBIL", 11, True, GREEN)
            self.text(350, 40, title, 10, True, GRAY)
            self.rule(36, 54, 559, GREEN)
            self.rule(36, 791, 559)
            self.text(36, 809, code, 9, False, GRAY)
            self.text(481, 809, f"TJPB     /     {number:02d}", 9, True, GREEN)

    def text(self, x, y, value, size=11, bold=False, color=INK):
        self.ops.append(("text", x, y, color, (printable(value), size, bold)))

    def rule(self, x, y, end, color=FAINT):
        self.ops.append(("rect", x, y, color, (end-x, .7)))

    def block(self, y, value, size=11, bold=False, x=36, width=520, color=INK):
        for line in wrap(value, size, width, bold):
            self.text(x, y, line, size, bold, color)
            y += size * 1.34
        return y


def card(code, marks=""):
    page = Page(code, "", 0, True)
    for x, y in (*CORNERS, GUIDE):
        page.ops.append(("rect", x-7, y-7, "000000", (14, 14)))
    page.text(83, 41, "ATLAS   /   CARTÃO DE RESPOSTAS", 15, True, GREEN)
    page.text(52, 78, code, 13, True)
    page.text(52, 102, "Preencha um círculo inteiro por questão, com caneta azul ou preta.", 11)
    page.text(52, 120, "Digitalize somente esta página. Preserve os cinco quadrados pretos.", 11)
    for col in (0, 1):
        x = 57 + 258 * col
        page.text(x, 156, "Nº", 10, True, GRAY)
        for j, letter in enumerate("ABCDE"):
            page.text(bubble(col*30, j)[0]-4, 156, letter, 11, True, GREEN)
        for i in range(30):
            idx = i + 30 * col
            _, y = bubble(idx, 0)
            page.text(x, y + 4, f"{idx + 1:02}", 10, True)
            for j, letter in enumerate("ABCDE"):
                bx, by = bubble(idx, j)
                page.ops.append(("circle", bx, by, "131F24", (idx < len(marks) and letter in marks[idx],)))
    page.text(70, 799, "Confira as letras lidas e o protocolo antes de calcular a nota da objetiva.", 10, True, GREEN)
    return page


def pages(code, questions, case, *, key=False):
    if key:
        return solutions(code, questions, case)
    result = []
    for i, q in enumerate(questions):
        header = i == 0 or q.skill != questions[i-1].skill
        lines = wrap(q.prompt, 11, 490)
        opts = [(k, wrap(v, 10.6, 467)) for k, v in q.options.items()]
        height = 15 * len(lines) + sum(14*len(ls) + 3 for _, ls in opts) + 24
        if not result or y + height + 27*header > 788:
            page = Page(code, "SIMULADO   /   ANALISTA CONTÁBIL", len(result)+1)
            result.append(page)
            y = 78
            if i == 0:
                page.text(36, 87, "Tribunal de Justiça da Paraíba", 21, True)
                page.text(36, 113, "60 objetivas    /    1 estudo de caso    /    5 horas    /    100 pontos", 12, True, GREEN)
                y = page.block(138, "Resolva sem consulta. Assinale uma opção por questão e transfira as respostas para o cartão. Reserve tempo para o estudo de caso de 30 linhas. Use caneta azul ou preta. Este simulado é autoral.", 10.8)
                y += 13
        if header:
            page.text(36, y, SUBJECTS[q.skill], 12, True, GREEN)
            y += 25
        page.text(36, y, f"{i+1:02}.", 11, True, GREEN)
        for line in lines:
            page.text(65, y, line)
            y += 15
        y += 4
        for k, ls in opts:
            page.text(65, y, k+")", 10.6, True, GREEN)
            for line in ls:
                page.text(88, y, line, 10.6)
                y += 14
            y += 3
        page.rule(36, y-1, 559)
        y += 20
    page = Page(code, "DISCURSIVA    /    40 PONTOS", len(result)+1)
    result.append(page)
    page.text(36, 91, "Estudo de caso", 23, True, GREEN)
    page.text(36, 126, case["title"], 15, True)
    y = page.block(160, case["scenario"], 12) + 16
    y = page.block(y, "Elabore um texto técnico fundamentado. Integre os quatro pontos a seguir em uma resposta de 30 linhas.", 11.5, True) + 14
    for letter, (task, _) in zip("abcd", case["parts"]):
        page.text(36, y, letter+")", 12, True, GREEN)
        y = page.block(y, task, 11.5, x=62, width=492)+12
    page.rule(36, y+3, 559)
    page.text(36, y+27, "Use a folha seguinte. Não escreva seu nome ou qualquer sinal de identificação.", 10, True, GRAY)
    page.text(36, y+47, "O espelho para revisão é separado do caderno. A leitura do cartão avalia apenas a objetiva.", 10, False, GRAY)
    page = Page(code, "FOLHA DE TEXTO DEFINITIVO", len(result)+1)
    result.append(page)
    page.text(36, 80, "Estudo de caso   /   30 linhas", 13, True, GREEN)
    for i in range(30):
        y = 111 + i*22.6
        page.text(36, y, f"{i+1:02}", 9, False, GRAY)
        page.rule(58, y+2, 557, "8FA3A3")
    result.append(card(code))
    return result


def solutions(code, questions, case):
    page = Page(code, "ESPELHO    /    USO APÓS A PROVA", 1)
    result = [page]
    page.text(36, 88, "Gabarito e critérios de revisão", 19, True, GREEN)
    for row in range(6):
        for col in range(10):
            i = 10*row + col
            page.text(36+52*col, 122+row*19, f"{i+1:02}  {questions[i].answer}", 11, True)
    page.text(36, 257, case["title"], 14, True, GREEN)
    y = page.block(282, "Distribuição didática sugerida, sem valor oficial. Atribua até 10 pontos a cada parte, observando a conclusão, os fundamentos, os cálculos pertinentes e a clareza. Some à nota objetiva de 0 a 60. A correção do texto requer leitura humana.", 10.6) + 15
    for letter, (task, model) in zip("abcd", case["parts"]):
        y = page.block(y, letter+") "+task, 10.6, True, color=GREEN)+3
        y = page.block(y, model, 10.6)+12
    y = 999
    for i, q in enumerate(questions, 1):
        lines = wrap(q.explanation, 11, 471)
        if y + 15*len(lines) + 22 > 788:
            page = Page(code, "RESOLUÇÕES    /    OBJETIVA", len(result)+1)
            result.append(page)
            y = 82
        page.text(36, y, f"{i:02}   {q.answer}", 11, True, GREEN)
        for line in lines:
            page.text(85, y, line)
            y += 15
        page.rule(36, y-1, 559)
        y += 22
    return result


def pdf_bytes(sheets):
    """PDF 1.4 com fontes padrão WinAnsi e texto pesquisável."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    for name in ("Helvetica", "Helvetica-Bold"):
        objs.append(f"<< /Type /Font /Subtype /Type1 /BaseFont /{name} /Encoding /WinAnsiEncoding >>".encode())
    refs = []
    for page in sheets:
        commands = []
        for op, x, y, color, args in page.ops:
            rgb = " ".join(f"{c/255:.3f}" for c in bytes.fromhex(color))
            y = HEIGHT-y
            if op == "text":
                value, size, bold = args
                escaped = value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                commands.append(f"{rgb} rg BT /F{1+int(bold)} {size} Tf {x} {y:.2f} Td ({escaped}) Tj ET")
            elif op == "rect":
                w, h = args
                commands.append(f"{rgb} rg {x} {y-h:.2f} {w} {h} re f")
            elif op == "circle":
                commands.append(f"{rgb} rg {rgb} RG 1 w {x+6} {y} m")
                for dx, dy in ((1,0), (0,1), (-1,0), (0,-1)):
                    commands.append(f"{x+6*dx-3.314*dy} {y+6*dy+3.314*dx} "
                                    f"{x+3.314*dx-6*dy} {y+3.314*dy+6*dx} {x-6*dy} {y+6*dx} c")
                commands.append("B" if args[0] else "S")
        stream = "\n".join(commands).encode("cp1252")
        objs.append(f"<< /Length {len(stream)} >>\nstream\n".encode()+stream+b"\nendstream")
        refs.append(f"{len(objs)+1} 0 R")
        objs.append(("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                     "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
                     f"/Contents {len(objs)} 0 R >>").encode())
    objs[1] = f"<< /Type /Pages /Count {len(refs)} /Kids [{' '.join(refs)}] >>".encode()
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for n, obj in enumerate(objs, 1):
        offsets.append(len(output))
        output.extend(f"{n} 0 obj\n".encode()+obj+b"\nendobj\n")
    start = len(output)
    output.extend(f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode())
    for pos in offsets:
        output.extend(f"{pos:010} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
    return bytes(output)


def svg(page):
    content = ['<svg viewBox="0 0 595 842" xmlns="http://www.w3.org/2000/svg" font-family="Arial, sans-serif">']
    for op, x, y, color, args in page.ops:
        if op == "text":
            value, size, bold = args
            content.append(f'<text x="{x}" y="{y}" fill="#{color}" font-size="{size}" '
                           f'font-weight="{700 if bold else 400}">{html.escape(value)}</text>')
        elif op == "rect":
            content.append(f'<rect x="{x}" y="{y}" width="{args[0]}" height="{args[1]}" fill="#{color}"/>')
        else:
            content.append(f'<circle cx="{x}" cy="{y}" r="6" fill="none" stroke="#{color}"/>')
    return "".join(content)+"</svg>"


def webpage(code, questions, case):
    esc = html.escape
    link = "/prova.pdf?protocolo="+code
    body = [f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Simulado completo | Atlas Contábil</title>
    <style>
    *{{box-sizing:border-box}}body{{font:17px/1.55 system-ui,sans-serif;background:#f6f6f2;color:#152c32;margin:0}}
    main{{max-width:850px;margin:auto;padding:38px 5%}} h1{{font-size:clamp(32px,5vw,50px);letter-spacing:-.04em;line-height:1.08}}
    h2{{margin-top:45px;color:#075647;font-size:22px}}h3{{font-size:17px;font-weight:560}}
    a{{color:#00594c}}nav{{display:flex;flex-wrap:wrap;align-items:center;gap:18px}}
    nav a:first-child{{background:#075647;color:white;text-decoration:none;padding:13px 20px;border-radius:10px;font-weight:600}}
    small{{display:block;overflow-wrap:anywhere;font-variant-numeric:tabular-nums;margin-bottom:18px}}
    article{{padding:10px 0 15px;border-bottom:1px solid #c9d5d2}}li{{padding:3px 0}}li::marker{{font-weight:600;color:#075647}}
    svg{{width:100%;display:block;background:white}}.print{{display:none}}
    @page{{size:A4;margin:0}}@media print{{main{{display:none}}.print{{display:block}}svg{{height:296.8mm;break-after:page}}svg:last-child{{break-after:auto}}body:has(#include-case:not(:checked)) .print svg:nth-last-child(3), body:has(#include-case:not(:checked)) .print svg:nth-last-child(2){{display:none}}}}
    </style></head><body><main><a href="/">Atlas Contábil</a> &nbsp; / &nbsp; TJPB
    <h1>Simulado de Analista Contábil</h1><p>60 questões objetivas e um <a href="#caso">estudo de caso</a>. Reserve 5 horas, sem consulta.</p>
    <small>Protocolo {code}</small>
    <nav><a href="{link}" download>Baixar PDF completo</a><a href="#caso">Ir ao estudo de caso</a><a href="/#avaliacao">Devolver cartão</a><a href="/prova">Gerar outra prova</a></nav>
    <p><label><input id="include-case" type="checkbox" checked> Incluir a discursiva ao imprimir pelo navegador</label> · <button type="button" onclick="window.print()">Imprimir</button></p>
    <p>O PDF completo inclui a discursiva. Escreva a discursiva nas 30 linhas e envie somente o cartão da última página para leitura. Guarde o protocolo para a conferência.</p>"""]
    for i, q in enumerate(questions):
        if i == 0 or q.skill != questions[i-1].skill:
            body.append(f"<h2>{SUBJECTS[q.skill]}</h2>")
        body.append(f'<article class="question"><h3>{i+1}. {esc(q.prompt)}</h3><ol type="A">')
        body.extend(f"<li>{esc(v)}</li>" for v in q.options.values())
        body.append("</ol></article>")
    body.append(f"""<h2 id="caso">Estudo de caso · 40 pontos</h2><h3>{esc(case['title'])}</h3>
        <p><a href="/discursiva.pdf?protocolo={code}" download>Baixar só a discursiva e a folha de 30 linhas</a></p>
        <p>{esc(case['scenario'])}</p><p>Redija um texto técnico fundamentado de 30 linhas. Não se identifique.</p><ol type="a">""")
    body.extend(f"<li>{esc(task)}</li>" for task, _ in case["parts"])
    sheets = pages(code, questions, case)
    body.append('</ol><p>Após a prova, use o espelho comentado para revisar o texto com um professor. A discursiva requer correção humana.</p>')
    body.append(f'<a href="{link}">Baixar prova com as folhas de texto e de respostas</a></main>')
    body.append('<div class="print" aria-hidden="true">'+''.join(map(svg, sheets))+'</div></body></html>')
    return ''.join(body).encode()
