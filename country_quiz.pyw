"""Country Quiz. Double-click to run, or: python country_quiz.pyw"""
import ctypes, math, random, textwrap, time, unicodedata
import tkinter as tk
from tkinter import font as tkfont

from globe import Globe

DATA = {
    "Europe": "Albania,Andorra,Austria,Belarus,Belgium,Bosnia and Herzegovina,Bulgaria,Croatia,Czech Republic,Denmark,Estonia,Finland,France,Germany,Greece,Hungary,Iceland,Ireland,Italy,Kosovo,Latvia,Liechtenstein,Lithuania,Luxembourg,Malta,Moldova,Monaco,Montenegro,Netherlands,North Macedonia,Norway,Poland,Portugal,Romania,Russia,San Marino,Serbia,Slovakia,Slovenia,Spain,Sweden,Switzerland,Ukraine,United Kingdom,Vatican City",
    "Asia": "Afghanistan,Armenia,Azerbaijan,Bahrain,Bangladesh,Bhutan,Brunei,Cambodia,China,Cyprus,East Timor,Georgia,India,Indonesia,Iran,Iraq,Israel,Japan,Jordan,Kazakhstan,Kuwait,Kyrgyzstan,Laos,Lebanon,Malaysia,Maldives,Mongolia,Myanmar,Nepal,North Korea,Oman,Pakistan,Philippines,Qatar,Saudi Arabia,Singapore,South Korea,Sri Lanka,Syria,Taiwan,Tajikistan,Thailand,Turkey,Turkmenistan,United Arab Emirates,Uzbekistan,Vietnam,Yemen",
    "Africa": "Algeria,Angola,Benin,Botswana,Burkina Faso,Burundi,Cameroon,Cape Verde,Central African Republic,Chad,Comoros,Democratic Republic of the Congo,Djibouti,Egypt,Equatorial Guinea,Eritrea,Eswatini,Ethiopia,Gabon,Gambia,Ghana,Guinea,Guinea-Bissau,Ivory Coast,Kenya,Lesotho,Liberia,Libya,Madagascar,Malawi,Mali,Mauritania,Mauritius,Morocco,Mozambique,Namibia,Niger,Nigeria,Republic of the Congo,Rwanda,São Tomé and Príncipe,Senegal,Seychelles,Sierra Leone,Somalia,South Africa,South Sudan,Sudan,Tanzania,Togo,Tunisia,Uganda,Zambia,Zimbabwe",
    "North America": "Antigua and Barbuda,Bahamas,Barbados,Belize,Canada,Costa Rica,Cuba,Dominica,Dominican Republic,El Salvador,Grenada,Guatemala,Haiti,Honduras,Jamaica,Mexico,Nicaragua,Panama,Saint Kitts and Nevis,Saint Lucia,Saint Vincent and the Grenadines,Trinidad and Tobago,United States",
    "South America": "Argentina,Bolivia,Brazil,Chile,Colombia,Ecuador,Guyana,Paraguay,Peru,Suriname,Uruguay,Venezuela",
    "Oceania": "Australia,Federated States of Micronesia,Fiji,Kiribati,Marshall Islands,Nauru,New Zealand,Palau,Papua New Guinea,Samoa,Solomon Islands,Tonga,Tuvalu,Vanuatu",
}
ALIASES = {
    "Bosnia and Herzegovina": "Bosnia", "Czech Republic": "Czechia", "North Macedonia": "Macedonia",
    "United Kingdom": "UK,Great Britain,Britain", "Vatican City": "Vatican", "East Timor": "Timor-Leste",
    "Myanmar": "Burma", "Turkey": "Turkiye", "United Arab Emirates": "UAE", "Cape Verde": "Cabo Verde",
    "Democratic Republic of the Congo": "DRC,DR Congo", "Republic of the Congo": "Congo,Congo Republic",
    "Eswatini": "Swaziland", "Ivory Coast": "Cote d'Ivoire", "United States": "USA,United States of America",
    "Federated States of Micronesia": "Micronesia",
}
LEVELS = "Easy", "Medium", "Hard"
FONT = "Lucida Console"
SPLIT, WORLD_SPLIT = 0.4, 0.58  # share of the window above the globe; World's list needs more
ZOOM = {"+": 1.5, "=": 1.5, "-": 1 / 1.5, "_": 1 / 1.5}  # keys that zoom the globe
HYPHENATED = "guinea", "timor"  # after typing these, "-" belongs to a name
WORLDLE = "Worldle"
# Worldle's colors, nearest to farthest. Lavender, between red and blue, is HEAT_TURN away. Up to
# there a guess's place grows with the logarithm of its distance, so nearby guesses differ clearly;
# beyond it the blue darkens evenly until HEAT_FAR
HEAT = (0, "#7a0000"), (0.44, "#ff9e9e"), (0.56, "#a6c8ff"), (1, "#001a6e")
HEAT_SCALE, HEAT_TURN, HEAT_FAR = 300, 3500, 10000  # km


def norm(text):
    """Lowercase letters and digits only: no accents, spaces or punctuation."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if c.isalnum())


REGIONS = {region: names.split(",") for region, names in DATA.items()}
MODES = [*REGIONS, "World", WORLDLE]
NAMES = {norm(n): n for names in REGIONS.values() for n in names}
KEYS = NAMES | {norm(a): n for n, aliases in ALIASES.items() for a in aliases.split(",")}
KEYS |= {"st" + k[5:]: n for k, n in NAMES.items() if k.startswith("saint")}


def distances(a, b):
    """Edit distance from a to every prefix of b (the last one is to all of b)."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row = row, [i]
        for j, y in enumerate(b, 1):
            row.append(min(prev[j] + 1, row[-1] + 1, prev[j - 1] + (x != y)))
    return row


class Round:
    def __init__(self, region, level):
        self.region, self.level = region, level
        self.targets = set(REGIONS.get(region, NAMES.values()))
        self.found = set()
        self.message = "Type a country.  Esc goes back."
        self.start, self.end = time.time(), None
        self.clear()

    def clear(self):
        # held: length of a counted name that is still being typed into a longer one
        self.text, self.held, self.alias = "", 0, None

    def backspace(self):
        self.text = self.text[:-1]
        if len(self.text) < self.held:
            self.held, self.alias = 0, None

    def type(self, char):
        self.text += char
        if not char.isalnum():
            return
        typed = norm(self.text)
        if self.held:
            short = norm(self.text[:self.held])
            if not any(k != short and k.startswith(short) and min(distances(typed, k)) <= 1 for k in KEYS):
                self.text, self.held, self.alias = self.text[self.held:].lstrip(" -"), 0, None
                typed = norm(self.text)
        name = KEYS.get(typed) or self.typo(typed)
        if not name:
            return
        if self.alias and self.alias != name:  # "uk" was only the start of "ukraine"
            self.found.discard(self.alias)
        self.alias = None
        if name not in self.targets:
            self.message = f"{name} is not in {self.region}."
        elif name in self.found:
            self.message = f"Already have {name}."
        else:
            self.found.add(name)
            self.message = f"✓ {name}"
            self.alias = None if typed in NAMES else name
        if any(k != typed and k.startswith(typed) for k in KEYS):
            self.held = len(self.text)
        else:
            self.clear()
        if self.found == self.targets:
            self.finish()

    def typo(self, typed):
        """Forgive one wrong, missing or extra letter in names of 6+ letters."""
        parts = [typed, norm(self.text[self.held:])]
        if not typed or any(k.startswith(p) for p in parts for k in KEYS):
            return None  # still on the way to a correctly spelled name
        close = {n for k, n in KEYS.items()
                 if len(k) >= 6 and k[-1] == typed[-1] and distances(typed, k)[-1] <= 1}
        return close.pop() if len(close) == 1 else None

    def finish(self):
        self.end = time.time()
        self.clear()
        score = f"{len(self.found)} of {len(self.targets)} in {self.clock()}"
        self.message = f"All {score}!" if self.found == self.targets else f"Found {score}.  Missed are black above, gray on the globe."

    def clock(self):
        return "%d:%02d" % divmod(int((self.end or time.time()) - self.start), 60)


def heat(km):
    """The color for a guess this far from the mystery country: dark red when touching it."""
    if km <= HEAT_TURN:
        place = 0.5 * math.log1p(km / HEAT_SCALE) / math.log1p(HEAT_TURN / HEAT_SCALE)
    else:
        place = 0.5 + 0.5 * min(1, (km - HEAT_TURN) / (HEAT_FAR - HEAT_TURN))
    (a, near), (b, far) = next((HEAT[i], HEAT[i + 1]) for i in range(len(HEAT) - 1) if place <= HEAT[i + 1][0])
    s = (place - a) / (b - a)
    mix = [round(int(near[i:i + 2], 16) * (1 - s) + int(far[i:i + 2], 16) * s) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(mix)


class Hunt:
    """A Worldle round: guess countries, each colored by how close it is, until the mystery one."""
    region = WORLDLE

    def __init__(self, level):
        self.level = level
        self.target = random.choice(sorted(NAMES.values()))
        self.guesses = []  # (name, km, heading)
        self.found = set()  # every guessed name
        self.colors = {}  # shared with the globe
        self.message = "Guess a country and press Enter.  Esc goes back."
        self.start, self.end, self.won = time.time(), None, False
        self.clear()

    def clear(self):
        self.text = ""

    def backspace(self):
        self.text = self.text[:-1]

    def type(self, char):
        self.text += char

    def lookup(self):
        """The country typed, forgiving one wrong, missing or extra letter in names of 6+ letters."""
        typed = norm(self.text)
        if typed in KEYS:
            return KEYS[typed]
        close = {n for k, n in KEYS.items() if len(k) >= 6 and distances(typed, k)[-1] <= 1}
        return close.pop() if len(close) == 1 else None

    def guess(self, name, km, heading):
        self.clear()
        if name in self.found:
            self.message = f"Already guessed {name}."
            return False
        km = 0 if name == self.target else km
        self.found.add(name)
        self.guesses.append((name, km, heading))
        self.colors[name] = heat(km)
        if name == self.target:
            self.finish(won=True)
        elif self.level == "Hard":
            self.message = name
        else:
            self.message = f"{name}: {self.distance(km)}" + (f" {heading}" if self.level == "Easy" else "")
        return True

    @staticmethod
    def distance(km):
        return "touching" if km == 0 else f"{km:,} km"

    def finish(self, won=False):
        self.end, self.won = time.time(), won
        self.clear()
        tries = f"{len(self.guesses)} guess{'' if len(self.guesses) == 1 else 'es'}"
        if won:
            self.message = f"{self.target} in {tries}, {self.clock()}!"
        else:
            self.message = f"It was {self.target}.  {tries} in {self.clock()}."

    def clock(self):
        return "%d:%02d" % divmod(int((self.end or time.time()) - self.start), 60)


class App:
    def __init__(self, root):
        self.root, self.level, self.round, self.leaving = root, LEVELS[0], None, False
        self.scale = root.winfo_fpixels("1i") / 96
        self.canvas = tk.Canvas(root, bg="white", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.globe = Globe(root)  # shown under the board during a round
        root.bind("<Key>", self.key)
        self.tick()

    def px(self, n):
        return round(n * self.scale)

    def write(self, x, y, text, size=16, **options):
        options.setdefault("fill", "black")
        return self.canvas.create_text(x, y, text=text, font=(FONT, -self.px(size)), **options)

    def box(self, x, y, w, h, fill="white", **options):
        return self.canvas.create_rectangle(x, y, x + w, y + h, fill=fill, width=self.px(2), **options)

    def button(self, x, y, w, label, action, on=False):
        h, tag = self.px(34), f"b{x}_{y}"
        self.box(x + self.px(3), y + self.px(3), w, h, "black")  # drop shadow
        self.box(x, y, w, h, "black" if on else "white", tags=tag)
        self.write(x + w / 2, y + h / 2, label, fill="white" if on else "black", tags=tag)
        self.canvas.tag_bind(tag, "<Button-1>", lambda e: action())

    def title_bar(self, title):
        p, w = self.px, self.canvas.winfo_width()
        for y in range(9, 30, 4):
            self.canvas.create_line(p(6), p(y), w - p(6), p(y))
        half = p(len(title) * 6 + 16)
        self.canvas.create_rectangle(w / 2 - half, 0, w / 2 + half, p(36), fill="white", width=0)
        self.write(w / 2, p(19), title, 18)
        self.canvas.create_line(0, p(38), w, p(38), width=p(2))
        if self.round:  # Mac-style close box
            self.canvas.create_rectangle(p(14), 0, p(46), p(36), fill="white", width=0)
            self.box(p(20), p(9), p(20), p(20), tags="close")
            self.canvas.tag_bind("close", "<Button-1>", lambda e: self.leave())

    def draw(self):
        self.canvas.delete("all")
        self.draw_round() if self.round else self.draw_menu()

    def draw_menu(self):
        p, middle = self.px, self.canvas.winfo_width() // 2
        self.title_bar("Country Quiz")
        for i, level in enumerate(LEVELS):
            self.button(middle + p(i * 120 - 175), p(75), p(110), level,
                        lambda v=level: self.choose(v), level == self.level)
        for i, mode in enumerate(MODES):
            self.button(middle - p(175), p(145 + i * 48), p(350), f"{i + 1}  {mode}", lambda m=mode: self.begin(m))
        self.write(middle, p(145 + len(MODES) * 48 + 20), f"E M H: level    1-{len(MODES)}: start", 13)

    def draw_round(self):
        p, r, w = self.px, self.round, self.canvas.winfo_width()
        self.title_bar(f"{r.region} - {r.level}")
        self.box(p(20), p(55), min(p(460), w - p(460)), p(36))
        self.write(p(32), p(73), r.text + ("" if r.end else "_"), 18, anchor="w", tags="typed")
        hunt = isinstance(r, Hunt)
        if hunt:
            self.write(w - p(250), p(73), f"{len(r.guesses)} guess{'' if len(r.guesses) == 1 else 'es'}", 18, anchor="e")
        elif r.level != "Hard":
            self.write(w - p(250), p(73), f"{len(r.targets - r.found)} left", 18, anchor="e")
        self.write(w - p(160), p(73), r.clock(), 18, anchor="e", tags="time")
        label, action = ("Menu", self.leave) if r.end else ("Give Up", self.give_up)
        self.button(w - p(140), p(56), p(120), label, action)
        self.write(p(20), p(112), r.message, anchor="w")
        split = int(self.canvas.winfo_height() * self.split)
        self.canvas.create_line(0, split - p(2), w, split - p(2), width=p(2))
        (self.draw_guesses if hunt else self.draw_board)(p(130), split - p(6))

    def draw_guesses(self, top, bottom):
        """Worldle's guesses, nearest first, in columns: color, name, then the hints the level gives."""
        p, r = self.px, self.round
        shown = sorted(r.guesses, key=lambda g: (g[1], g[0] != r.target))
        if r.end and not r.won:
            shown.insert(0, (r.target, None, None))
        if not shown:
            return
        hints = {"Easy": 15, "Medium": 12, "Hard": 0}[r.level]  # characters the hints take
        wide = 3 + max(len(name) for name, _, _ in shown) + (2 + hints if hints else 0)  # one column
        for size in range(16, 8, -1):  # the largest font at which every guess fits
            font = tkfont.Font(family=FONT, size=-p(size))
            cw, lh = font.measure("0"), font.metrics("linespace")
            rows = max(1, (bottom - top) // lh)
            columns = -(-len(shown) // rows)
            if columns * cw * (wide + 4) <= self.canvas.winfo_width() - p(40):
                break
        for i, (name, km, heading) in enumerate(shown):
            x, y = p(20) + (i // rows) * cw * (wide + 4), top + (i % rows) * lh
            if km is None:  # given up: the answer, white on black like a missed country
                item = self.write(x + cw * 3, y, name, size, anchor="nw", fill="white")
                self.canvas.tag_raise(item, self.canvas.create_rectangle(self.canvas.bbox(item), fill="black"))
                continue
            self.canvas.create_rectangle(x, y + lh * 0.15, x + cw * 2, y + lh * 0.85,
                                         fill=r.colors[name], width=p(2))
            self.write(x + cw * 3, y, name, size, anchor="nw")
            if hints:
                hint = "✓" if name == r.target else Hunt.distance(km)
                if r.level == "Easy" and km:
                    hint += f" {heading:<2}"
                self.write(x + cw * wide, y, hint, size, anchor="ne")

    def layout(self, width, height):
        """Largest font at which the completed board fits, so text never changes size."""
        world = self.round.region == "World"
        for size, wide in ((s, w) for s in range(20, 6, -1) for w in (22, 17, 13)):  # wide: wrap at
            font = tkfont.Font(family=FONT, size=-self.px(size))
            cw, lh = font.measure("0"), font.metrics("linespace")
            rows, columns, tallest = height // lh, [], 0  # columns: (header, [(letter, names)])
            for region in REGIONS if world else [self.round.region]:
                names, used = REGIONS[region], None
                limit = rows - 2 if world else min(rows, len(names) // 4 + 4)
                for letter in sorted({n[0] for n in names}):
                    group = sorted(n for n in names if n[0] == letter)
                    lines = sum(len(textwrap.wrap(n, wide)) for n in group)
                    if used is None or used + lines > limit:  # start a column
                        header = (region if used is None else "") if world else None
                        columns.append((header, []))
                        used = 0
                    columns[-1][1].append((letter, group))
                    used += lines
                    tallest = max(tallest, used + (2 if world else 0))
            if tallest <= rows and len(columns) * cw * (wide + 5) <= width:
                break
        return columns, width // max(len(columns), 4), size, cw, lh, wide

    def draw_board(self, top, bottom):
        p, r = self.px, self.round
        columns, column, size, cw, lh, wide = self.layout(self.canvas.winfo_width() - p(30), bottom - top)
        for i, (header, groups) in enumerate(columns):
            x, y = p(20) + i * column, top
            if header is not None:
                self.write(x, y, header, size, anchor="nw")
                self.canvas.create_line(x, y + lh * 1.3, x + column - p(12), y + lh * 1.3)
                y += lh * 2
            for letter, names in groups:
                shown = [n for n in names if r.end or n in r.found]
                if not shown and r.level != "Easy":
                    continue
                left = len(set(names) - r.found)
                tag = f"{letter} {left or '✓'}" if r.level == "Easy" else letter
                self.write(x, y, tag, size, anchor="nw")
                for name in shown or [""]:
                    for line in textwrap.wrap(name, wide) or [""]:
                        item = self.write(x + cw * 4, y, line, size, anchor="nw")
                        if name and name not in r.found:  # missed: white on black
                            back = self.canvas.create_rectangle(self.canvas.bbox(item), fill="black")
                            self.canvas.tag_raise(item, back)
                            self.canvas.itemconfig(item, fill="white")
                        y += lh

    def choose(self, level):
        self.level = level
        self.draw()

    def begin(self, mode):
        self.leaving = False
        self.split = WORLD_SPLIT if mode == "World" else SPLIT
        self.globe.place(rely=self.split, relwidth=1, relheight=1 - self.split)
        if mode == WORLDLE:
            self.round = Hunt(self.level)
            self.globe.start([NAMES.values()], set(), self.round.colors)
        else:
            self.round = Round(mode, self.level)
            groups = REGIONS.values() if mode == "World" else [self.round.targets]
            self.globe.start(groups, self.round.found)
        self.draw()

    def give_up(self):
        r = self.round
        r.finish()
        if isinstance(r, Hunt):  # fly to the answer, shaded like a missed country
            self.globe.missed = {r.target}
            self.draw()
            self.canvas.update_idletasks()
            return self.globe.fly(r.target)
        self.globe.reveal(r.targets - r.found)
        self.draw()

    def leave(self):
        r = self.round
        if r.found and not r.end and not self.leaving:
            self.leaving, r.message = True, "Press Esc again to quit this round."
        else:
            self.round = None
            self.globe.halt()
            self.globe.place_forget()
        self.draw()

    def key(self, event):
        r, char = self.round, event.char
        if not r:
            if char and char.isdigit() and 1 <= int(char) <= len(MODES):
                self.begin(MODES[int(char) - 1])
            for level in LEVELS:
                if char.lower() == level[0].lower():
                    self.choose(level)
            return
        if self.globe.party:  # any key skips the celebration, once it has begun
            if time.time() >= self.globe.party:
                self.globe.skip()
            return
        if event.keysym == "Escape" and not r.text:
            return self.leave()
        hyphen = char == "-" and norm(r.text) in HYPHENATED and not r.text.endswith("-")
        if char in ZOOM and not hyphen:
            return self.globe.zoom(ZOOM[char])
        editing = event.keysym in ("Escape", "BackSpace", "Return")
        if r.end or not (editing or char and char.isprintable()):
            return
        self.leaving = False
        if isinstance(r, Hunt):
            return self.hunt_key(event)
        found, message = set(r.found), r.message
        if event.keysym in ("Escape", "Return"):
            r.clear()
        elif event.keysym == "BackSpace":
            r.backspace()
        else:
            r.type(char)
        if (r.found, r.message) == (found, message) and not r.end:
            self.canvas.itemconfig("typed", text=r.text + "_")  # quick, so the globe stays fluid
            return
        self.draw()
        self.canvas.update_idletasks()  # paint the list before the globe starts moving
        for name in r.found - found:
            self.globe.fly(name, won=r.end is not None)

    def hunt_key(self, event):
        r = self.round
        if event.keysym == "Return":
            if not r.text.strip():
                return
            name = r.lookup()
            if not name:
                r.message = f'"{r.text.strip()}" is not a country I know.'
                r.clear()
            elif r.guess(name, self.globe.gap(name, r.target), self.globe.heading(name, r.target)):
                self.globe.near = min(r.guesses, key=lambda g: g[1])[:2]  # where the globe rests
                self.draw()
                self.canvas.update_idletasks()  # paint the list before the globe starts moving
                return self.globe.fly(name, won=r.won)
            return self.draw()
        if event.keysym == "Escape":
            r.clear()
        elif event.keysym == "BackSpace":
            r.backspace()
        else:
            r.type(event.char)
        self.canvas.itemconfig("typed", text=r.text + "_")

    def tick(self):
        if self.round:
            self.canvas.itemconfig("time", text=self.round.clock())
        self.root.after(250, self.tick)


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # crisp text on Windows
    except (AttributeError, OSError):
        pass
    window = tk.Tk()
    window.title("Country Quiz")
    app = App(window)
    window.minsize(app.px(1000), app.px(620))
    window.state("zoomed")
    window.mainloop()
