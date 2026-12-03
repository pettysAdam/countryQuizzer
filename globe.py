"""A 1-bit globe that rests on what is left to guess, flies to each guess, drags and zooms."""
import json, math, random, time
import tkinter as tk
from itertools import accumulate
from pathlib import Path

from touch import Fingers

MAP = Path(__file__).with_name("world_map.json")  # outlines from Natural Earth (public domain)
FLY, HOLD = 0.75, 0.7  # seconds
SPIN, BURST = 4.25, 1.0  # the victory spin (after pulling out) and the life of one firework
REST_LIMIT = 5  # closest resting zoom: keeps surroundings about the height of Western Europe
CLOSEST, GLIDE = 40, 0.2  # the most you can zoom in; seconds one key press takes
DETAIL = 0, 0.003, 0.008  # point spacing (radians) of the outline versions
EARTH = 6371  # km
NEXT_DOOR = 30  # km: closer than this counts as touching, since outlines are thinned
COMPASS = "N", "NE", "E", "SE", "S", "SW", "W", "NW"


def vector(lon, lat):
    lon, lat = math.radians(lon), math.radians(lat)
    return math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)


def unit(v):
    length = math.hypot(*v) or 1
    return tuple(a / length for a in v)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def angle(a, b):
    return math.acos(max(-1, min(1, dot(a, b))))


def axes(forward):
    """The screen's right and up directions when looking at a point, north up."""
    east = unit((-forward[1], forward[0], 0))
    north = (-forward[2] * east[1], forward[2] * east[0], forward[0] * east[1] - forward[1] * east[0])
    return east, north


def cap(points):
    """Center and angular radius of a circle on the globe that holds all the points."""
    center = unit([min(axis) + max(axis) for axis in zip(*points)])
    return center, max(angle(center, p) for p in points)


def slerp(a, b, s):
    """The point a fraction s of the way from a to b along the globe."""
    turn = angle(a, b)
    if turn < 1e-6:
        return b
    p, q = math.sin((1 - s) * turn), math.sin(s * turn)
    return unit([p * x + q * y for x, y in zip(a, b)])


def route(start, end, steps=60):
    """Views from start to end: pull back on long trips and scroll the picture at an even pace."""
    (a, near), (b, far) = start, end
    wide = max(1, 1 / max(angle(a, b), 1e-6))  # zoom at which the whole trip is about on screen
    dip = max(0, math.log(min(near, far) / wide))
    zooms = [near * (far / near) ** u * math.exp(-4 * u * (1 - u) * dip)
             for u in (i / steps for i in range(steps + 1))]
    gone = [0, *accumulate(2 / (p + q) for p, q in zip(zooms, zooms[1:]))]  # slower when closer
    return [(slerp(a, b, g / gone[-1]), zoom) for g, zoom in zip(gone, zooms)]


def facing(spot, x, y):
    """Where to look, north up, so that a spot appears at (x, y) on a globe of radius 1."""
    a, b, c = spot
    level = max(math.hypot(a, b), 1e-6)
    turn = math.asin(max(-1, min(1, x / level)))
    lon = math.atan2(b, a) - turn
    run = level * math.cos(turn)
    lat = math.acos(max(-1, min(1, y / max(math.hypot(c, run), 1e-6)))) - math.atan2(run, c)
    return vector(math.degrees(lon), math.degrees(max(-1.5, min(1.5, lat))))


def thin(points, spacing):
    kept = points[:1]
    for p in points[1:]:
        if math.dist(p, kept[-1]) > spacing:
            kept.append(p)
    return kept if len(kept) > 3 else points


class Ring:
    def __init__(self, name, flat):
        self.name = name
        fine = [vector(flat[i], flat[i + 1]) for i in range(0, len(flat), 2)]
        self.center, self.radius = cap(fine)
        self.versions = [thin(fine, spacing) for spacing in DETAIL]


class Globe(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, bg="white", highlightthickness=0)
        data = json.loads(MAP.read_text(encoding="utf-8"))
        rings = [Ring(name, r) for name, group in data["countries"].items() for r in group]
        rings += [Ring(None, r) for r in data["other"]]
        self.rings = sorted(rings, key=lambda r: -r.radius)  # small ones (enclaves) on top
        self.countries = {name: [r for r in self.rings if r.name == name] for name in data["countries"]}
        # each country's main land (ignoring small far-off territories) and the middle of it
        self.land, self.middle = {}, {}
        for name, group in self.countries.items():
            main = group[0]
            self.land[name] = [p for r in group for p in r.versions[1]
                               if r.radius > main.radius / 2 or angle(r.center, main.center) < 0.17]
            self.middle[name] = cap(self.land[name])[0]
        # coarse outlines for measuring how far apart countries are: everything within about
        # 1,900 km of the main land, so Alaska counts for the United States but French Guiana
        # does not make France a neighbor of Brazil
        self.edge = {name: [p for r in group for p in r.versions[2]
                            if angle(r.center, group[0].center) - group[0].radius < 0.3]
                     for name, group in self.countries.items()}
        self.middle["Russia"] = vector(40, 56)  # frame its European side, not the middle of Siberia
        self.groups, self.focus, self.found, self.missed = [], set(), set(), set()
        self.colors, self.hunting = {}, False  # Worldle: the fill of each guessed country
        self.near = None  # Worldle: (name, km) of the guess closest to the mystery country
        self.pending, self.path, self.timer, self.moving = None, [], None, False
        # party: when the celebration begins (None if there is none); finale: the view after winning
        self.party, self.finale, self.bursts = None, None, []
        self.view = vector(10, 20), 1.0  # (center, zoom)
        self.aim = None  # the view a key press is gliding to
        self.bind("<Configure>", self.resize)
        self.bind("<Button-1>", self.grab)
        self.bind("<B1-Motion>", self.drag)
        self.fingers, self.touching = Fingers(self.winfo_id()), {}
        self.feel()

    def fit(self, points, closest, fill):
        """The view that centers the points and zooms until they fill this share of the panel."""
        center = cap(points)[0]
        for _ in range(3):  # move to the middle of what would be seen
            east, north = axes(center)
            x = [dot(p, east) for p in points]
            y = [dot(p, north) for p in points]
            right, up = (min(x) + max(x)) / 2, (min(y) + max(y)) / 2
            center = unit([c + right * e + up * n for c, e, n in zip(center, east, north)])
        east, north = axes(center)
        wide = max(max(abs(dot(p, east)) for p in points), 1e-6)
        tall = max(max(abs(dot(p, north)) for p in points), 1e-6)
        zoom = fill * min(self.winfo_width() / wide, self.winfo_height() / tall) / 2 / self.base()
        if any(dot(p, center) < 0 for p in points):
            zoom = 1
        return center, max(1, min(closest, zoom))

    def gap(self, a, b):
        """Kilometers between the nearest coasts or borders of two countries; 0 if they touch."""
        near, far = self.edge[a], self.edge[b]
        if len(near) > len(far):
            near, far = far, near
        center, radius = cap(far)
        best = -1  # the largest dot product: the closest pair of points
        for p in near:
            if angle(p, center) - radius > math.acos(min(1, best)):
                continue  # too far from the other country to beat the best so far
            best = max(best, max(p[0] * q[0] + p[1] * q[1] + p[2] * q[2] for q in far))
        km = EARTH * math.acos(min(1, best))
        return 0 if km < NEXT_DOOR else round(km)

    def heading(self, a, b):
        """The compass direction from the middle of one country toward the middle of another."""
        east, north = axes(self.middle[a])
        turn = math.atan2(dot(self.middle[b], east), dot(self.middle[b], north))
        return COMPASS[round(turn / (math.tau / 8)) % 8]

    def heart(self, group):
        return unit([sum(axis) for axis in zip(*(self.middle[n] for n in group))])

    def rest(self):
        """The default view: the middles of the countries still to be guessed."""
        if self.finale:
            return self.finale
        if self.hunting:  # Worldle: center the closest guess, and as far around it as the mystery could be
            name, km = (next(iter(self.missed)), 0) if self.missed else self.near or (None, 0)
            if not name:
                return self.view
            reach = min(math.pi / 2, cap(self.land[name])[1] + max(km, 400) / EARTH)
            return self.middle[name], max(1, min(REST_LIMIT, 0.9 / math.sin(reach)))
        if not self.focus - self.found:  # this group is done: go to the nearest unfinished one
            unfinished = [g for g in self.groups if g - self.found]
            if unfinished:
                here = self.heart(self.focus)
                self.focus = min(unfinished, key=lambda g: angle(self.heart(g), here))
        left = self.focus - self.found or set().union(*self.groups)
        return self.fit([self.middle[n] for n in left], REST_LIMIT, 0.92)

    def start(self, groups, found, colors=None):
        """Begin a round. found is shared with the quiz, so the globe sees every guess.
        colors, shared the same way, makes it a Worldle round: guesses filled in these colors."""
        self.halt()
        self.groups, self.found, self.missed = [set(g) for g in groups], found, set()
        self.hunting, self.colors = colors is not None, {} if colors is None else colors
        self.near = None
        self.finale = None
        self.focus = self.groups[0]
        self.view = (vector(10, 20), 1.0) if self.hunting else self.rest()
        self.draw()

    def resize(self, event):
        if self.groups and not self.path:
            self.view = self.rest()
        self.draw()

    def fly(self, name, won=False):
        """Turn straight to this country, even if still on the way to another."""
        self.halt()
        self.focus = next(g for g in self.groups if name in g)
        goal = self.fit(self.land[name], CLOSEST, 0.8)
        if won:  # finish on the whole globe, facing the last continent
            x, y, z = self.middle[name] if self.hunting else self.heart(self.focus)
            lon = math.degrees(math.atan2(y, x))
            lat = max(-35, min(35, math.degrees(math.asin(z))))
            self.finale = vector(lon, lat), 1.0
        self.pending, self.began = name, time.time()
        self.path = [(route(self.view, goal), FLY), ([goal, goal], HOLD), (route(goal, self.rest()), FLY)]
        if won:
            turn = [(vector(lon + 6 * i, lat), 1.0) for i in range(60)] + [self.finale]
            self.path.append((turn, SPIN))
            self.party = self.began + FLY + HOLD
            self.bursts = [(i * 0.25,  # start, then place: left and right of the globe in turn
                            random.uniform(0.08, 0.34) + 0.58 * (i % 2),
                            random.uniform(0.2, 0.75), random.uniform(0.14, 0.28))
                           for i in range(int((FLY + SPIN - BURST) / 0.25) + 1)]
        self.step()

    def skip(self):
        """Cut the celebration short."""
        self.halt()
        self.view = self.rest()
        self.draw()

    def halt(self):
        if self.timer:
            self.after_cancel(self.timer)
        self.pending, self.path, self.timer, self.moving, self.party = None, [], None, False, None
        self.aim = None

    def zoom(self, factor):
        """Glide closer or farther. Quick presses add up."""
        center, zoom = self.aim or self.view
        closer = max(1, min(CLOSEST, zoom * factor))
        if closer == zoom:
            return
        self.halt()
        self.aim, self.began = (center, closer), time.time()
        self.path = [([self.view, self.aim], GLIDE)]
        self.step()

    def step(self):
        views, seconds = self.path[0]
        shown = self.view, self.pending, self.moving
        t = min(1, (time.time() - self.began) / seconds)
        # flights start and stop gently; a key press responds at once and settles gently
        ease = 1 - (1 - t) ** 3 if self.aim else t ** 3 * (t * (6 * t - 15) + 10)
        at = ease * (len(views) - 1)
        i = min(int(at), len(views) - 2)
        (a, near), (b, far) = views[i], views[i + 1]
        self.view = slerp(a, b, at - i), near * (far / near) ** (at - i)
        self.moving = t < 1 and views[0] != views[len(views) // 2]
        if t == 1:
            self.view = views[-1]
            self.path.pop(0)
            self.began = time.time()
            self.pending = None  # arrived: darken it
            if not self.path:
                self.party = self.aim = None
        # nothing to redraw while holding still, unless fireworks are going off
        partying = self.party and time.time() >= self.party
        if partying or (self.view, self.pending, self.moving) != shown:
            self.draw()
            self.update_idletasks()  # paint this frame before timing the next
        # 1 ms: Windows stretches any other short wait to about 16 ms, which stutters
        self.timer = self.after(1, self.step) if self.path else None

    def reveal(self, missed):
        self.halt()
        self.missed = missed
        self.view = self.rest()
        self.draw()

    def grab(self, event):
        self.last = event.x, event.y
        self.stop()

    def stop(self):
        """A click or a touch: end the celebration, or hold the globe where it is."""
        if self.party:
            return self.skip()
        self.halt()
        self.draw()

    def drag(self, event):
        self.slide(event.x - self.last[0], event.y - self.last[1])
        self.last = event.x, event.y
        self.draw()

    def slide(self, right, down):
        """Rotate the globe by a movement across the screen."""
        (x, y, z), zoom = self.view
        reach = self.base() * zoom
        lon = math.atan2(y, x) - right / reach
        lat = math.asin(max(-1, min(1, z))) + down / reach
        lat = max(-1.5, min(1.5, lat))
        self.view = vector(math.degrees(lon), math.degrees(lat)), zoom

    def feel(self):
        """Follow the fingers on a touch screen: one rotates the globe, two also zoom it."""
        landed, self.fingers.landed = self.fingers.landed, {}
        before, now = {**self.touching, **landed}, dict(self.fingers.down)
        self.touching = now
        if landed:
            self.stop()
        kept = sorted(before.keys() & now.keys())[:2]
        moved = any(before[f] != now[f] for f in kept)
        if moved:
            if len(kept) == 2:
                a, b, c, d = *(before[f] for f in kept), *(now[f] for f in kept)
                self.pinch(self.between(a, b), self.between(c, d),
                           math.dist(c, d) / max(math.dist(a, b), 1))
            else:
                (x, y), (u, v) = before[kept[0]], now[kept[0]]
                self.slide(u - x, v - y)
        lifted = self.moving and not (now or self.path)
        if moved or lifted:
            self.moving = moved  # coarser while the fingers move, full detail once they lift
            self.draw()
            self.update_idletasks()
        self.after(1 if now else 15, self.feel)  # keep up with fingers; idle gently otherwise

    def between(self, a, b):
        """The point on this panel halfway between two points on the screen."""
        return (a[0] + b[0]) / 2 - self.winfo_rootx(), (a[1] + b[1]) / 2 - self.winfo_rooty()

    def pinch(self, was, now, factor):
        """Zoom, keeping the spot that was between the fingers between them."""
        center, zoom = self.view
        closer = max(1, min(CLOSEST, zoom * factor))
        (x, y), (u, v) = [((px - self.winfo_width() / 2) / (self.base() * z),
                           (self.winfo_height() / 2 - py) / (self.base() * z))
                          for (px, py), z in ((was, zoom), (now, closer))]
        if max(math.hypot(x, y), math.hypot(u, v)) < 0.9:  # not off the globe or at its edge
            depth = math.sqrt(1 - x * x - y * y)
            spot = [x * e + y * n + depth * c for e, n, c in zip(*axes(center), center)]
            center = facing(spot, u, v)
        self.view = center, closer

    def base(self):
        return max(10, min(self.winfo_width(), self.winfo_height()) / 2 - 8)

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        forward, zoom = self.view
        size, cx, cy = self.base() * zoom, w / 2, h / 2
        (e0, e1, _), (n0, n1, n2) = east, north = axes(forward)
        corner = math.hypot(cx, cy)
        reach = math.asin(corner / size) if size > corner else math.pi / 2  # angle on screen
        if size > corner:
            self.create_rectangle(0, 0, w, h, fill="black", stipple="gray12")
        else:
            self.disc(cx, cy, size, "gray12")

        def project(p):
            x, y = dot(p, east), dot(p, north)
            if dot(p, forward) < 0:  # far side: pin to rim
                length = math.hypot(x, y) or 1
                x, y = x / length, y / length
            return cx + size * x, cy - size * y

        tolerance = (5 if self.moving else 2) / size  # coarser while moving keeps it fluid
        version = sum(spacing <= tolerance for spacing in DETAIL) - 1
        specks = []
        for ring in self.rings:
            front = dot(ring.center, forward)
            if front < math.cos(min(math.pi, reach + ring.radius)):
                continue
            dark = ring.name in self.found and ring.name != self.pending
            missed = ring.name in self.missed
            color = self.colors.get(ring.name) if ring.name != self.pending else None
            # countries too small to see get a dot once found or revealed
            if (dark or missed or color) and self.countries[ring.name][0].radius * size < 4 and front > 0:
                specks.append((project(ring.center), "gray50" if missed else "", color or "black"))
            if ring.radius * size < 0.5:
                continue
            points = ring.versions[version]
            if front > math.sin(ring.radius):  # wholly on the near side: the quick way
                xs = [cx + size * (x * e0 + y * e1) for x, y, z in points]
                ys = [cy - size * (x * n0 + y * n1 + z * n2) for x, y, z in points]
            elif any(dot(p, forward) >= 0 for p in points):
                xs, ys = zip(*map(project, points))
            else:
                continue
            left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
            if right < 0 or left > w or bottom < 0 or top > h:
                continue  # off screen
            if self.moving and not (dark or missed or color) and right - left < 3 and bottom - top < 3:
                continue  # a speck nobody can see in motion
            shape = [0] * (2 * len(xs))
            shape[0::2], shape[1::2] = xs, ys
            self.create_polygon(
                shape, width=1, fill=color or ("black" if dark or missed else "white"),
                stipple="gray50" if missed else "",  # white borders would hide tiny islands
                outline="white" if dark and ring.radius * size > 8 else "black")
        for (x, y), stipple, fill in specks:
            self.disc(x, y, 5, stipple, fill)
        if self.party:
            self.fireworks(w, h)

    def fireworks(self, w, h):
        """Bursts of square pixels, black with a white edge so they show on any background."""
        now = time.time() - self.party
        for start, across, down, reach in self.bursts:
            age = (now - start) / BURST
            if not 0 <= age < 1:
                continue
            spread = reach * h * (1 - (1 - age) ** 3)  # fast at first, then slowing
            half = 2 + round(5 * (1 - age))  # sparks shrink as they fade
            for count, share in (18, 1), (10, 0.55):
                for i in range(count):
                    turn = math.tau * i / count
                    x = 4 * round((across * w + share * spread * math.cos(turn)) / 4)  # pixel grid
                    y = 4 * round((down * h + share * spread * math.sin(turn) + 0.12 * h * age * age) / 4)
                    self.create_rectangle(x - half, y - half, x + half, y + half, fill="black", outline="white")

    def disc(self, x, y, radius, stipple, fill="black"):
        """A circle drawn as a polygon, because Windows ignores stipple patterns on ovals."""
        turns = [math.tau * i / 120 for i in range(120)]
        points = [(x + radius * math.cos(a), y + radius * math.sin(a)) for a in turns]
        self.create_polygon(points, fill=fill, stipple=stipple, outline="black")
