"""Build docs/PDC_Chat_Server_Presentation.pptx (16:9). Run: .venv\\Scripts\\python docs\\build_pptx.py
Code snippets are read live from the real source files by line range, so they are exact copies."""
import json
import os
import re

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "docs", "PDC_Chat_Server_Presentation.pptx")

NAVY = RGBColor(0x0F, 0x17, 0x2A)
BLUE = RGBColor(0x25, 0x63, 0xEB)
TEAL = RGBColor(0x14, 0xB8, 0xA6)
RED = RGBColor(0xDC, 0x26, 0x26)
GREEN = RGBColor(0x16, 0xA3, 0x4A)
AMBER = RGBColor(0xF5, 0x9E, 0x0B)
INK = RGBColor(0x1E, 0x29, 0x3B)
MUTED = RGBColor(0x64, 0x74, 0x8B)
BG = RGBColor(0xF8, 0xFA, 0xFC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CODE_BG = RGBColor(0x11, 0x18, 0x27)
CODE_FG = RGBColor(0xE5, 0xE7, 0xEB)
CODE_DIM = RGBColor(0x6B, 0x72, 0x80)
CARD = RGBColor(0xFF, 0xFF, 0xFF)
LINE = RGBColor(0xE2, 0xE8, 0xF0)

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
SW, SH = 13.333, 7.5
BLANK = prs.slide_layouts[6]
warnings = []
state = {"n": 0}


def rgb_fill(shape, color):
    shape.fill.solid()
    shape.fill.fore_color.rgb = color


def no_line(shape):
    shape.line.fill.background()


def box(slide, x, y, w, h, fill=CARD, line=LINE, shape=MSO_SHAPE.RECTANGLE, lw=0.75):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.shadow.inherit = False
    if fill is None:
        s.fill.background()
    else:
        rgb_fill(s, fill)
    if line is None:
        no_line(s)
    else:
        s.line.color.rgb = line
        s.line.width = Pt(lw)
    return s


def text(slide, x, y, w, h, content, size=16, color=INK, bold=False, font="Calibri",
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False):
    """content: str or list of str / (str, dict) paragraphs."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    tf.vertical_anchor = anchor
    paras = content if isinstance(content, list) else [content]
    est = 0.0
    for i, p in enumerate(paras):
        opts = {}
        if isinstance(p, tuple):
            p, opts = p
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        r = para.add_run()
        r.text = p
        f = r.font
        psize = opts.get("size", size)
        f.size = Pt(psize)
        f.bold = opts.get("bold", bold)
        f.italic = italic
        f.name = opts.get("font", font)
        f.color.rgb = opts.get("color", color)
        para.space_after = Pt(opts.get("after", 4))
        cw = 0.55 if f.name == "Calibri" else 0.6
        chars_per_line = max(1, (w - 0.1) * 72 / (psize * cw * 0.92))
        lines = max(1, -(-len(p) // int(chars_per_line)))
        est += lines * psize * 1.2 / 72 + opts.get("after", 4) / 72
    if est > h + 0.05:
        warnings.append(f"slide {state['n']}: text may overflow ({est:.2f}in > {h:.2f}in): {paras[0] if isinstance(paras[0], str) else paras[0][0]!r:.50}")
    return tb


def bullets(slide, x, y, w, h, items, size=17, gap=8, color=INK, dot=BLUE):
    """Bulleted list; each item is str or (bold_lead, rest)."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.05)
    est = 0.0
    for i, it in enumerate(items):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.space_after = Pt(gap)
        lead, rest = (it if isinstance(it, tuple) else ("", it))
        d = para.add_run()
        d.text = "\u25A0  "
        d.font.size = Pt(size * 0.55)
        d.font.color.rgb = dot
        d.font.name = "Calibri"
        if lead:
            r = para.add_run()
            r.text = lead + " "
            r.font.bold = True
            r.font.size = Pt(size)
            r.font.name = "Calibri"
            r.font.color.rgb = color
        r = para.add_run()
        r.text = rest
        r.font.size = Pt(size)
        r.font.name = "Calibri"
        r.font.color.rgb = color
        n = len(lead) + len(rest) + 3
        cpl = max(1, (w - 0.1) * 72 / (size * 0.55 * 0.92))
        est += (-(-n // int(cpl))) * size * 1.2 / 72 + gap / 72
    if est > h + 0.05:
        warnings.append(f"slide {state['n']}: bullets may overflow ({est:.2f}in > {h:.2f}in)")
    return tb


def new_slide(title, subtitle=None):
    state["n"] += 1
    s = prs.slides.add_slide(BLANK)
    rgb_fill(s.background, BG) if False else None
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = BG
    bar = box(s, 0, 0, SW, 1.05, fill=NAVY, line=None)
    box(s, 0, 1.05, SW, 0.05, fill=TEAL, line=None)
    text(s, 0.55, 0.12, 11.3, 0.62, title, size=30, color=WHITE, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    if subtitle:
        text(s, 0.55, 0.64, 11.3, 0.36, subtitle, size=14, color=RGBColor(0x94, 0xA3, 0xB8))
    text(s, SW - 1.6, 0.3, 1.1, 0.45, f"{state['n']:02d}", size=22, color=TEAL, bold=True,
         align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 0.55, 7.1, 9, 0.3, "PDC Project 7  \u00B7  Multi-Client TCP Chat Server  \u00B7  thread-per-client",
         size=10, color=MUTED)
    return s


def src(path, ranges):
    """Exact lines from a source file; ranges separated by a '# ...' marker."""
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        lines = f.read().split("\n")
    out = []
    chunks = [lines[a - 1:b] for a, b in ranges]
    ind = min((len(l) - len(l.lstrip()) for c in chunks for l in c if l.strip()), default=0)
    for i, chunk in enumerate(chunks):
        if i:
            out.append("# ...")
        out.extend(l[ind:].rstrip() for l in chunk)
    return "\n".join(out)


def code(slide, x, y, w, h, body, label=None, size=11):
    """Dark monospace code panel with a file label header."""
    hdr = 0.32 if label else 0
    box(slide, x, y, w, h, fill=CODE_BG, line=None, shape=MSO_SHAPE.RECTANGLE)
    if label:
        bar = box(slide, x, y, w, hdr, fill=RGBColor(0x1F, 0x29, 0x37), line=None)
        text(slide, x + 0.1, y + 0.01, w - 0.2, hdr - 0.02, label, size=11, color=TEAL, font="Consolas",
             anchor=MSO_ANCHOR.MIDDLE)
    lines = body.split("\n")
    tb = slide.shapes.add_textbox(Inches(x + 0.1), Inches(y + hdr + 0.06), Inches(w - 0.2), Inches(h - hdr - 0.1))
    tf = tb.text_frame
    tf.word_wrap = False
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(0)
        p.line_spacing = 1.0
        r = p.add_run()
        r.text = ln if ln else " "
        r.font.name = "Consolas"
        r.font.size = Pt(size)
        stripped = ln.strip()
        r.font.color.rgb = CODE_DIM if stripped.startswith("#") else CODE_FG
    need_h = len(lines) * size * 1.22 / 72 + hdr + 0.15
    need_w = max(len(l) for l in lines) * size * 0.55 / 72 + 0.35
    if need_h > h + 0.02:
        warnings.append(f"slide {state['n']}: code too tall ({need_h:.2f}in > {h:.2f}in) {label}")
    if need_w > w:
        warnings.append(f"slide {state['n']}: code too wide ({need_w:.2f}in > {w:.2f}in) {label}")


def callout(slide, x, y, w, h, title, body, color=BLUE, size=14):
    box(slide, x, y, w, h, fill=CARD, line=LINE)
    box(slide, x, y, 0.08, h, fill=color, line=None)
    text(slide, x + 0.2, y + 0.08, w - 0.3, 0.38, title, size=size + 2, bold=True, color=color)
    text(slide, x + 0.2, y + 0.5, w - 0.3, h - 0.55, body, size=size, color=INK)


def table(slide, x, y, w, h, rows, col_w, size=13, header_fill=NAVY, colors=None, first_bold=True):
    nr, nc = len(rows), len(rows[0])
    gt = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(w), Inches(h))
    t = gt.table
    tblPr = gt._element.graphic.graphicData.tbl.tblPr
    # drop the default style banding look by explicit fills
    for ci, cw in enumerate(col_w):
        t.columns[ci].width = Inches(cw)
    rh = h / nr
    for ri in range(nr):
        t.rows[ri].height = Inches(rh)
        for ci in range(nc):
            c = t.cell(ri, ci)
            c.margin_left = c.margin_right = Inches(0.08)
            c.margin_top = c.margin_bottom = Inches(0.03)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = c.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            r = p.add_run()
            r.text = str(rows[ri][ci])
            r.font.size = Pt(size)
            r.font.name = "Calibri"
            c.fill.solid()
            if ri == 0:
                c.fill.fore_color.rgb = header_fill
                r.font.color.rgb = WHITE
                r.font.bold = True
            else:
                c.fill.fore_color.rgb = WHITE if ri % 2 else RGBColor(0xF1, 0xF5, 0xF9)
                r.font.color.rgb = INK
                if ci == 0 and first_bold:
                    r.font.bold = True
                if colors and (ri, ci) in colors:
                    r.font.color.rgb = colors[(ri, ci)]
                    r.font.bold = True
            # wrap estimate
            cpl = (col_w[ci] - 0.16) * 72 / (size * 0.5)
            if len(str(rows[ri][ci])) > cpl * 2.2:
                warnings.append(f"slide {state['n']}: table cell long r{ri}c{ci}")
    return t


def arrow(slide, x1, y1, x2, y2, color=MUTED, w=2.0, both=False):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(w)
    ln = c.line._get_or_add_ln()
    from lxml import etree
    ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
    tail = etree.SubElement(ln, f"{{{ns}}}tailEnd")
    tail.set("type", "triangle")
    if both:
        head = etree.SubElement(ln, f"{{{ns}}}headEnd")
        head.set("type", "triangle")
    return c


def node(slide, x, y, w, h, label, sub=None, fill=BLUE, fg=WHITE, size=14):
    s = box(slide, x, y, w, h, fill=fill, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    s.adjustments[0] = 0.12
    tf = s.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.06)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size = Pt(size)
    r.font.bold = True
    r.font.color.rgb = fg
    r.font.name = "Calibri"
    if sub:
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        r2 = p2.add_run()
        r2.text = sub
        r2.font.size = Pt(size - 3)
        r2.font.color.rgb = fg
        r2.font.name = "Consolas" if "(" in sub else "Calibri"
    return s


def picture_fit(slide, path, x, y, w, h):
    from PIL import Image
    iw, ih = Image.open(path).size
    sc = min(w / iw, h / ih)
    pw, ph = iw * sc, ih * sc
    px, py = x + (w - pw) / 2, y + (h - ph) / 2
    box(slide, px - 0.04, py - 0.04, pw + 0.08, ph + 0.08, fill=WHITE, line=LINE)
    slide.shapes.add_picture(path, Inches(px), Inches(py), Inches(pw), Inches(ph))


# ------------------------------------------------------------------ data
with open(os.path.join(ROOT, "docs", "results", "results.json"), encoding="utf-8") as f:
    RES = json.load(f)

# ------------------------------------------------------------------ 1 title
state["n"] += 1
s = prs.slides.add_slide(BLANK)
bg = s.background.fill
bg.solid()
bg.fore_color.rgb = NAVY
box(s, 0, 0, 0.35, SH, fill=TEAL, line=None)
text(s, 1.0, 0.9, 8, 0.4, "PARALLEL & DISTRIBUTED COMPUTING  \u00B7  PROJECT 7", size=15, color=TEAL, bold=True)
text(s, 1.0, 1.4, 11, 2.2, ["Multi-Client TCP", "Chat Server"], size=60, color=WHITE, bold=True)
text(s, 1.0, 3.6, 10.5, 0.9,
     "Thread-per-client concurrency in Python: how many users chat at the same time, and what a single-threaded server costs.",
     size=20, color=RGBColor(0xCB, 0xD5, 0xE1))
box(s, 1.0, 4.85, 1.2, 0.05, fill=TEAL, line=None)
team = ["Muhammad Abdullah  235133", "Sarmad Irfan  235124", "Zohaib Hassan  235163", "Muhammad Awais  235167"]
text(s, 1.0, 5.1, 6, 1.6, team, size=18, color=WHITE)
text(s, 8.2, 5.1, 4.6, 1.6,
     [("Python 3 \u00B7 socket \u00B7 threading", {"color": TEAL, "font": "Consolas", "size": 14}),
      ("server.py \u00B7 client_cli.py \u00B7 client_gui.py", {"color": RGBColor(0x94, 0xA3, 0xB8), "font": "Consolas", "size": 12})],
     size=14, align=PP_ALIGN.RIGHT)

# ------------------------------------------------------------------ 2 problem / goal
s = new_slide("Problem & goal", "Why a chat server needs concurrency")
callout(s, 0.55, 1.45, 5.95, 2.5, "The problem",
        "Each client sits in a blocking recv() waiting for input. A server that handles one socket at a time "
        "makes every other user wait, even though the CPU is idle.", color=RED, size=18)
callout(s, 6.85, 1.45, 5.95, 2.5, "The goal",
        "Serve many clients at the same time. Everyone can log in, send, and receive without waiting for anyone else, "
        "and one crashing client must never take the server down.", color=GREEN, size=18)
text(s, 0.55, 4.25, 12, 0.4, "Requirements we implemented", size=18, bold=True, color=NAVY)
bullets(s, 0.55, 4.75, 6.1, 2.2, [
    ("Concurrent clients:", "one dedicated worker thread per connection"),
    ("Shared state:", "nickname table protected by a lock"),
    ("Commands:", "/nick, /msg, /quit, plain text = broadcast"),
], size=16)
bullets(s, 6.85, 4.75, 6.0, 2.2, [
    ("Fault tolerance:", "abrupt disconnects cleaned up, others unaffected"),
    ("LAN ready:", "server binds 0.0.0.0, clients connect by IP"),
    ("Evidence:", "single-threaded baseline + measured benchmarks"),
], size=16)

# ------------------------------------------------------------------ 3 architecture
s = new_slide("Architecture", "One accept loop, one worker thread per client, one shared lock")
# clients
cy = [1.55, 2.75, 3.95, 5.15]
labels = [("Client 1", "CLI"), ("Client 2", "GUI"), ("Client 3", "CLI"), ("Client N", "LAN PC")]
for (l, sub), y in zip(labels, cy):
    node(s, 0.55, y, 2.1, 0.85, l, sub, fill=RGBColor(0x47, 0x55, 0x69), size=15)
# workers
for i, y in enumerate(cy):
    nm = f"Worker-{i + 1}" if i < 3 else "Worker-N"
    node(s, 5.0, y, 2.5, 0.85, nm, "handle_client()", fill=BLUE, size=15)
    arrow(s, 2.65, y + 0.42, 5.0, y + 0.42, color=MUTED, both=True)
text(s, 3.0, 1.2, 1.9, 0.3, "TCP :5555", size=12, color=MUTED, font="Consolas", align=PP_ALIGN.CENTER)
# main thread
node(s, 5.0, 6.3, 2.5, 0.7, "Main thread", "accept() loop", fill=TEAL, size=15)
for y in cy:
    pass
arrow(s, 6.25, 6.3, 6.25, 6.0, color=TEAL, w=2)
text(s, 7.65, 6.4, 3.6, 0.5, "spawns Thread(target=handle_client)", size=11, color=TEAL, font="Consolas")
# lock + dict
node(s, 9.4, 2.0, 3.4, 0.95, "threading.Lock", "lock", fill=AMBER, fg=NAVY, size=16)
node(s, 9.4, 3.65, 3.4, 1.35, "clients = {}", "{socket: nickname}", fill=NAVY, size=16)
arrow(s, 7.5, 2.0, 9.4, 2.4, color=AMBER, w=1.5)
arrow(s, 7.5, 3.2, 9.4, 2.7, color=AMBER, w=1.5)
arrow(s, 7.5, 5.55, 9.4, 3.0, color=AMBER, w=1.5)
arrow(s, 11.1, 2.95, 11.1, 3.65, color=AMBER, w=2.5)
text(s, 9.4, 5.2, 3.4, 1.2,
     ["Lock held only to read or modify the dict.", "All socket I/O happens outside the lock."],
     size=13, color=MUTED)

# ------------------------------------------------------------------ 4 accept loop
s = new_slide("Parallelism 1/5: accept loop + a thread per client", "server/server.py")
code(s, 0.55, 1.4, 7.4, 5.4, src("server/server.py", [(375, 379), (396, 396), (399, 404), (413, 421)]),
     "server/server.py  start_server()", size=12)
bullets(s, 8.25, 1.45, 4.6, 5.3, [
    ("Main thread" , "only accepts. It never reads chat data."),
    ("accept()", "blocks until a client connects, then returns a fresh connected socket."),
    ("Thread(...).start()", "hands that socket to handle_client() and the loop goes straight back to accept()."),
    ("daemon=True", "workers die with the process, no hung shutdown."),
    ("Result:", "N clients = N threads blocked in recv() at once, each independent."),
], size=16, gap=10)

# ------------------------------------------------------------------ 5 lock
s = new_slide("Parallelism 2/5: shared state behind a Lock", "Threads share one dict, so every access goes through one lock")
code(s, 0.55, 1.4, 8.0, 1.75, src("server/server.py", [(9, 11)]), "server/server.py  shared state", size=12)
code(s, 0.55, 3.35, 8.0, 2.0, src("server/server.py", [(126, 130)]), "register_nickname()  check + insert atomically", size=11)
bullets(s, 8.85, 1.45, 4.0, 5.4, [
    ("One dict, many threads:", "all workers read and write clients."),
    ("Atomic check + insert:", "uniqueness test and insert cannot interleave, so two users never get the same nick."),
    ("Short sections:", "dict access only, never network I/O."),
    ("Same pattern", "for /nick, /msg lookup and disconnect."),
], size=15, gap=10)

# ------------------------------------------------------------------ 6 broadcast
s = new_slide("Parallelism 3/5: broadcast copies under the lock", "A slow client must not freeze the lock")
code(s, 0.55, 1.4, 7.9, 2.7, src("server/server.py", [(55, 59), (73, 74)]), "server/server.py  broadcast()", size=11)
box(s, 0.55, 4.35, 7.9, 1.9, fill=CARD, line=LINE)
text(s, 0.75, 4.43, 7.0, 0.4, "Why not send inside the lock?", size=17, bold=True, color=RED)
text(s, 0.75, 4.85, 7.5, 1.4,
     "sendall() can block on a slow receiver. If it ran while the lock was held, every other thread "
     "(login, /nick, /msg, disconnect) would stall behind one bad connection.", size=16)
node(s, 8.75, 1.5, 4.05, 0.8, "1. with lock: snapshot list", "microseconds", fill=AMBER, fg=NAVY, size=15)
node(s, 8.75, 2.75, 4.05, 0.8, "2. release the lock", "other threads continue", fill=TEAL, size=15)
node(s, 8.75, 4.0, 4.05, 0.8, "3. send_line() to each socket", "may block, harmless now", fill=BLUE, size=15)
arrow(s, 10.775, 2.3, 10.775, 2.75, color=MUTED)
arrow(s, 10.775, 3.55, 10.775, 4.0, color=MUTED)
text(s, 8.75, 5.1, 4.05, 1.7, ["Sender excluded via exclude_sock.", "Same idea for join/leave notices and chat text."],
     size=13, color=MUTED)

# ------------------------------------------------------------------ 7 crash handling
s = new_slide("Parallelism 4/5: isolation and crash handling", "Each worker's failure stays inside its own thread")
code(s, 0.55, 1.4, 8.0, 4.1, src("server/server.py", [(326, 336), (347, 352)]),
     "server/server.py  handle_client() tail", size=12)
bullets(s, 8.85, 1.45, 4.0, 5.3, [
    ("except ...:", "ConnectionResetError, BrokenPipeError and OSError end only this worker."),
    ("finally:", "pop the socket from clients under the lock, close it, announce the departure."),
    ("Other clients", "keep chatting. Verified by killing a client without /quit."),
    ("send_line()", "returns False on OSError instead of raising into other threads."),
], size=16, gap=10)
callout(s, 0.55, 5.75, 8.0, 1.1, "Forced-crash test",
        "user7 socket closed abruptly, server broadcast \"user7 has left the chat\", next message still reached user2.",
        color=GREEN, size=13)

# ------------------------------------------------------------------ 8 client 2-thread
s = new_slide("Parallelism 5/5: two threads inside every client", "Receiving must not wait for typing, and typing must not wait for receiving")
code(s, 0.55, 1.4, 6.1, 2.75, src("client/client_cli.py", [(55, 60)]) + "\n\n" + "# main thread, same function:\n" +
     src("client/client_cli.py", [(63, 65)]), "client/client_cli.py  start_client()", size=12)
code(s, 0.55, 4.3, 6.1, 2.5, src("client/client_cli.py", [(13, 15), (22, 22)]).replace("\n    # ...\n", "\n    # ...\n"),
     "client/client_cli.py  receive_messages() thread", size=12)
code(s, 6.95, 1.4, 5.85, 2.55, src("client/client_gui.py", [(105, 110)]), "client/client_gui.py  receiver thread", size=12)
code(s, 6.95, 4.15, 5.85, 1.3, src("client/client_gui.py", [(425, 425)]), "client_gui.py  hand over to Tk main thread", size=12)
text(s, 6.95, 5.6, 5.85, 1.3,
     ["CLI: main thread blocks in input(), receiver thread blocks in recv().",
      "GUI: Tk owns the UI thread. The receiver never touches widgets, it schedules root.after(0, ...)."],
     size=13, color=INK)

# ------------------------------------------------------------------ 9 GIL
s = new_slide("Does the GIL kill the parallelism?", "No: this workload is I/O-bound, not CPU-bound")
node(s, 0.55, 1.5, 3.7, 1.0, "Thread blocks in recv()", "waiting for the network", fill=RGBColor(0x47, 0x55, 0x69), size=16)
node(s, 4.8, 1.5, 3.7, 1.0, "CPython releases the GIL", "during blocking socket calls", fill=AMBER, fg=NAVY, size=16)
node(s, 9.05, 1.5, 3.7, 1.0, "Other threads run", "real concurrency for I/O", fill=GREEN, size=16)
arrow(s, 4.25, 2.0, 4.8, 2.0, color=MUTED)
arrow(s, 8.5, 2.0, 9.05, 2.0, color=MUTED)
bullets(s, 0.55, 3.0, 12.2, 3.8, [
    ("What the GIL limits:", "only one thread executes Python bytecode at any instant. CPU-heavy work would not speed up with threads."),
    ("What a chat server does:", "almost all the time is spent waiting in recv() and sendall(). Work per message is a few microseconds of string handling."),
    ("So threads still win here:", "recv() on one socket never blocks the thread serving another. The benchmark shows all 10 clients welcomed in ~2.7 ms median."),
    ("If it were CPU-bound:", "we would use multiprocessing or an event loop. Not needed for this design."),
], size=17, gap=12)

# ------------------------------------------------------------------ 10 features
s = new_slide("Features", "Newline-framed UTF-8 text protocol over TCP")
cards = [
    ("/nick <name>", "Change nickname. 1-32 chars, no spaces, must be unique. Renames broadcast to all.", BLUE),
    ("/msg <name> <text>", "Private message. Receiver sees [PM from x], sender sees [PM to y]. Nobody else gets it.", TEAL),
    ("/quit", "Clean exit. Server replies Goodbye, closes the socket, others see the leave notice.", AMBER),
    ("Plain text", "Anything else is broadcast to every other connected client as [nick] text.", GREEN),
    ("Crash handling", "Reset, abort or broken pipe are caught per thread. The user is removed and the rest carry on.", RED),
    ("0.0.0.0 / LAN", "Server binds all interfaces and prints its LAN IP. Clients on other PCs use --host <ip>.", NAVY),
]
for i, (h, b, c) in enumerate(cards):
    cx = 0.55 + (i % 3) * 4.1
    cyy = 1.45 + (i // 3) * 2.75
    callout(s, cx, cyy, 3.95, 2.55, h, b, color=c, size=17)
text(s, 0.55, 6.85, 12, 0.3, "Also: GUI client (customtkinter) and a server thread visualizer (server/server.py --gui).",
     size=12, color=MUTED)

# ------------------------------------------------------------------ 11 baseline
s = new_slide("Baseline: the single-threaded server", "server/server_single.py and client/client_single.py")
code(s, 0.55, 1.4, 7.9, 3.9, src("server/server_single.py", [(117, 117), (121, 126), (129, 131)]),
     "server/server_single.py  start_server()", size=11)
bullets(s, 8.75, 1.45, 4.1, 4.2, [
    ("Same protocol,", "same commands, same flags. Only the concurrency differs."),
    ("One loop:", "accept() then serve_client() until that client leaves."),
    ("No threading,", "select or asyncio on purpose."),
], size=16, gap=10)
callout(s, 0.55, 5.55, 12.25, 1.3, "What it shows: head-of-line blocking",
        "Client 2 connects at TCP level (listen backlog) but gets no nickname prompt until client 1 sends /quit.",
        color=RED, size=16)

# ------------------------------------------------------------------ 12 comparison table
s = new_slide("Multithreaded vs single-threaded", "Same code base, same protocol, one design difference")
rows = [
    ["", "Multithreaded (server.py)", "Single-threaded (server_single.py)"],
    ["Clients served at once", "N, one worker thread each", "1, others queue in the backlog"],
    ["Second client during first", "Welcomed in ~1-3 ms", "No reply until client 1 quits"],
    ["Silent / stalled client", "Others unaffected", "Blocks the whole server"],
    ["Broadcast between users", "Works, shared clients dict", "Impossible, only one user connected"],
    ["Shared state", "Needs Lock (race-prone)", "None needed, no sharing"],
    ["Code complexity", "Higher: threads + locking", "Lowest: one loop"],
    ["Fits a chat room", "Yes", "No, only a serial echo-style service"],
]
table(s, 0.55, 1.45, 12.25, 5.1, rows, [3.35, 4.45, 4.45], size=15,
      colors={(i, 1): GREEN for i in range(1, 8)} | {(i, 2): RED for i in (1, 2, 3, 4, 7)})
text(s, 0.55, 6.65, 12, 0.35, "Trade-off: threads cost locking discipline, but they are what makes a chat room possible.",
     size=13, color=MUTED, italic=True)

# ------------------------------------------------------------------ 13 benchmark connect
s = new_slide("Benchmark 1/2: concurrent connect + login", "tests/compare_benchmark.py, localhost, 3 s per-client timeout")
ns = [1, 2, 5, 8, 10]
multi_ok = [1, 2, 5, 8, 10]
single_ok = [1, 1, 1, 1, 1]
cd = CategoryChartData()
cd.categories = [f"N={n}" for n in ns]
cd.add_series("Multithreaded", multi_ok)
cd.add_series("Single-threaded", single_ok)
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.55), Inches(1.4), Inches(7.0), Inches(5.4), cd)
ch = gf.chart
ch.has_title = True
ch.chart_title.text_frame.text = "Clients welcomed out of N"
ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(16)
ch.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
ch.has_legend = True
ch.legend.position = XL_LEGEND_POSITION.BOTTOM
ch.legend.include_in_layout = False
ch.legend.font.size = Pt(13)
ch.category_axis.tick_labels.font.size = Pt(13)
ch.value_axis.tick_labels.font.size = Pt(12)
ch.value_axis.maximum_scale = 10
ch.value_axis.has_major_gridlines = True
ch.value_axis.major_gridlines.format.line.color.rgb = LINE
for ser, col in zip(ch.plots[0].series, (BLUE, RED)):
    ser.format.fill.solid()
    ser.format.fill.fore_color.rgb = col
ch.plots[0].has_data_labels = True
ch.plots[0].data_labels.font.size = Pt(12)
ch.plots[0].data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
ch.plots[0].gap_width = 60
rows = [
    ["N", "Multi welcomed", "Single welcomed", "Single timed out"],
    ["1", "1/1", "1/1", "0"],
    ["2", "2/2", "1/2", "1"],
    ["5", "5/5", "1/5", "4"],
    ["8", "8/8", "1/8", "7"],
    ["10", "10/10", "1/10", "9"],
]
table(s, 7.85, 1.5, 4.95, 3.3, rows, [0.6, 1.5, 1.55, 1.3], size=13,
      colors={(i, 1): GREEN for i in range(1, 6)} | {(i, 3): RED for i in range(2, 6)})
text(s, 7.85, 5.0, 4.95, 1.8,
     ["Multithreaded: median welcome 1.3-2.7 ms, max 15 ms even at N=10.",
      "Single: clients 2..N wait the full 3 s timeout while client 1 stays connected."],
     size=14)

# ------------------------------------------------------------------ 14 benchmark latency
s = new_slide("Benchmark 2/2: broadcast latency and a stalled client", "Delivery time from sender to every receiver, 20 rounds per N")
cd = CategoryChartData()
cd.categories = [f"N={n}" for n in (1, 2, 5, 8, 10)]
cd.add_series("Median (ms)", [0.096, 0.093, 0.130, 0.185, 0.218])
cd.add_series("p95 (ms)", [0.150, 0.167, 0.217, 0.321, 0.404])
cd.add_series("Max (ms)", [0.231, 0.228, 0.365, 0.523, 0.522])
gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.55), Inches(1.4), Inches(7.0), Inches(5.4), cd)
ch = gf.chart
ch.has_title = True
ch.chart_title.text_frame.text = "Multithreaded broadcast latency (ms)"
ch.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(16)
ch.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
ch.has_legend = True
ch.legend.position = XL_LEGEND_POSITION.BOTTOM
ch.legend.include_in_layout = False
ch.legend.font.size = Pt(13)
ch.category_axis.tick_labels.font.size = Pt(13)
ch.value_axis.tick_labels.font.size = Pt(12)
ch.value_axis.minimum_scale = 0
ch.value_axis.major_gridlines.format.line.color.rgb = LINE
for ser, col in zip(ch.plots[0].series, (BLUE, AMBER, RED)):
    ser.format.line.color.rgb = col
    ser.format.line.width = Pt(2.5)
    ser.smooth = False
    ser.marker.format.fill.solid()
    ser.marker.format.fill.fore_color.rgb = col
rows = [
    ["Scenario", "Multithreaded", "Single"],
    ["N=1 median", "0.096 ms", "0.077 ms"],
    ["N=5 median", "0.130 ms", "N/A"],
    ["N=10 median", "0.218 ms", "N/A"],
    ["Stalled client, 2nd chats?", "YES, 24 ms", "NO, timed out"],
]
table(s, 7.85, 1.5, 4.95, 2.9, rows, [2.1, 1.5, 1.35], size=13,
      colors={(4, 1): GREEN, (4, 2): RED})
text(s, 7.85, 4.6, 4.95, 2.3,
     ["Latency stays under 0.6 ms at N=10: it grows slowly with fan-out, not with blocking.",
      "Single N>=2 is N/A: the extra clients could not even connect. The 1-client case is equal, so threads add no meaningful overhead."],
     size=14)

# ------------------------------------------------------------------ 15 screenshots
s = new_slide("Screenshot: multithreaded server", "3 clients chatting concurrently")
p1 = os.path.join(ROOT, "docs", "screenshots", "multithreaded_server_3_clients.png")
p2 = os.path.join(ROOT, "docs", "screenshots", "single_threaded_client2_hangs.png")
picture_fit(s, p1, 0.55, 1.35, 12.2, 4.85)
text(s, 0.55, 6.3, 12.2, 0.75, [("Multithreaded: server and 3 clients chatting at once", {"bold": True, "color": GREEN, "size": 18}),
                               ("Each client has its own worker thread. Every message reaches the others instantly. Rendered from the real console output of the running processes.", {"size": 13})],
     size=13)

s = new_slide("Screenshot: single-threaded baseline", "Client 2 is connected but hangs")
picture_fit(s, p2, 0.55, 1.35, 12.2, 4.85)
text(s, 0.55, 6.3, 12.2, 0.75, [("Single-threaded: client 2 gets no prompt while client 1 is connected", {"bold": True, "color": RED, "size": 18}),
                               ("Server log says others are WAITING. Rendered from the real console output of the running processes.", {"size": 13})],
     size=13)

# ------------------------------------------------------------------ 16 testing
s = new_slide("Testing", "tests/benchmark.py and tests/compare_benchmark.py, details in docs/test_log.md")
rows = [
    ["Test", "What we did", "Result"],
    ["Concurrent connect", "8 clients log in simultaneously", "PASS"],
    ["Duplicate nickname", "Second user tries an active nick, retries with another", "PASS"],
    ["Broadcast", "user1 sends, all 8 clients receive", "PASS"],
    ["/nick and /msg", "Duplicate refused, rename OK, PM seen only by target", "PASS"],
    ["Forced crash", "Socket closed without /quit, others notified and still chat", "PASS"],
    ["Scale 1-10 clients", "Connect time and broadcast latency per N", "see benchmark"],
]
table(s, 0.55, 1.45, 7.6, 4.2, rows, [2.1, 4.2, 1.3], size=13,
      colors={(i, 2): GREEN for i in range(1, 6)})
callout(s, 8.45, 1.45, 4.35, 2.2, "Latency, 8 clients",
        "Broadcast per receiver: median 0.264 ms, p95 0.461 ms. Private /msg: median 0.096 ms.", color=BLUE, size=14)
callout(s, 8.45, 3.9, 4.35, 1.75, "Run it yourself",
        "python tests/benchmark.py --auto-server\npython tests/compare_benchmark.py", color=TEAL, size=12)
text(s, 0.55, 5.9, 12, 0.9, "Environment: Windows 11, Python 3.14, localhost TCP. LAN use needs a firewall rule for the server port.",
     size=13, color=MUTED)

# ------------------------------------------------------------------ 17 conclusion
s = new_slide("Conclusion", "What we showed")
bullets(s, 0.55, 1.5, 7.3, 5.3, [
    ("Parallelism achieved:", "an accept loop plus one thread per client gives genuinely simultaneous clients."),
    ("Correct sharing:", "one Lock around the clients dict, copy-under-lock before any send."),
    ("Robust:", "per-thread exception handling means a crash never stops the server."),
    ("Measured, not claimed:", "10/10 clients welcomed in ~2.7 ms median vs 1/10 for the serial baseline."),
    ("GIL is fine here:", "the workload is I/O-bound, recv() releases it."),
], size=18, gap=12)
callout(s, 8.2, 1.5, 4.6, 2.6, "Limits",
        "Thread per client does not scale to thousands of connections. At that point use asyncio or a thread pool.",
        color=AMBER, size=17)
callout(s, 8.2, 4.35, 4.6, 2.4, "Next steps",
        "Rooms, message history, TLS, a bounded worker pool, and CPU-bound features via multiprocessing.",
        color=BLUE, size=17)

# ------------------------------------------------------------------ 18 team
s = new_slide("Team", "PDC Project 7")
members = [("Muhammad Abdullah", "235133"), ("Sarmad Irfan", "235124"),
           ("Zohaib Hassan", "235163"), ("Muhammad Awais", "235167")]
for i, (n, r) in enumerate(members):
    x = 0.55 + i * 3.1
    box(s, x, 2.0, 2.95, 2.6, fill=CARD, line=LINE)
    box(s, x, 2.0, 2.95, 0.1, fill=[BLUE, TEAL, AMBER, GREEN][i], line=None)
    initials = "".join(w[0] for w in n.split())
    c = box(s, x + 0.9, 2.4, 1.15, 1.15, fill=NAVY, line=None, shape=MSO_SHAPE.OVAL)
    tf = c.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    rr = p.add_run()
    rr.text = initials
    rr.font.size = Pt(26)
    rr.font.bold = True
    rr.font.color.rgb = WHITE
    text(s, x + 0.1, 3.65, 2.75, 0.4, n, size=17, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
    text(s, x + 0.1, 4.05, 2.75, 0.4, r, size=15, color=MUTED, font="Consolas", align=PP_ALIGN.CENTER)
text(s, 0.55, 5.1, 12.2, 0.7, "Thank you. Questions?", size=30, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
text(s, 0.55, 6.0, 12.2, 0.4, "Code: server/ \u00B7 client/ \u00B7 tests/   Reports: docs/PARALLELISM_REPORT.md, docs/results/results.md",
     size=13, color=MUTED, font="Consolas", align=PP_ALIGN.CENTER)

prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))
for w in warnings:
    print("WARN", w)




