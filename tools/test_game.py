"""Check the pack's looks in a running game, by the pixels of screenshots.

Start the game first, in a world with cheats, with a control socket, a 1280x720 window and the pack on as
SGO.zip, then:
    py -3.14 tools/test_game.py <horizon-ctl> <socket> [look ...] [--ores ORE ...]

A look is border or glow, with _subtle and _animated added. It is chosen on the pack's own options page.
For every ore block the game has, each look is checked from all six sides, alone and joined to a
neighbour, and its item in the hand. All looks and ores when none is named.
"""
import argparse
import json
import os
import random
import subprocess
import tempfile
import time

from PIL import Image

import build
from build import SO, SIDES

parser = argparse.ArgumentParser()
parser.add_argument('ctl')
parser.add_argument('socket')
parser.add_argument('looks', nargs='*')
parser.add_argument('--joins', action='store_true', help='only how the borders join, among blocks at random')
parser.add_argument('--ores', nargs='+', default=[*SO.ORES, 'ancient_debris'])
args = parser.parse_args()
failed, passed = [], 0
SHOT = os.path.join(tempfile.gettempdir(), 'sgo-test-%d.png' % os.getpid())


def ctl(*words):
    done = subprocess.run([args.ctl, '--socket', args.socket, *map(str, words)], capture_output=True, timeout=60)
    reply = json.loads(done.stdout or done.stderr)
    if 'error' in reply:
        raise SystemExit('%s: %s' % (' '.join(map(str, words)), reply['error']))
    return reply


def run(*lines):
    for line in lines:
        ctl('command', line)


def check(name, good, seen=''):
    global passed
    if good:
        passed += 1
    else:
        failed.append(name)
        print('FAIL', name, seen, flush=True)


# --- the look, chosen as a player does

def buttons():
    return {w['id']: w.get('label') or '' for w in ctl('ui')['widgets']}


def click(name):
    for _ in range(20):
        if name in buttons():
            break
        time.sleep(.2)  # The page may still be opening.
    ctl('click', name)
    time.sleep(.3)


def choose(look):
    """Set the pack's three options, and return how long the game took to show them."""
    words = look.split('_')
    want = {'border': 'On' if words[0] == 'border' else 'Off', 'strength': 'Subtle' if 'subtle' in words else 'Regular',
            'glint': 'On' if 'animated' in words else 'Off'}
    ctl('options')
    for _ in range(5):
        click('resource-packs')
        if 'button-0' in buttons():
            break
        time.sleep(.5)  # A click right after the page opened can be lost.
        if 'button-0' in buttons():
            break
    click('button-0')
    for name, value in want.items():
        for _ in range(3):
            if buttons()[name].lower().endswith(': ' + value.lower()):
                break
            click(name)
        else:
            raise SystemExit('cannot set %s to %s: %s' % (name, value, buttons()))
    began = time.time()
    click('done')
    while ctl('screen')['screen'] == 'options' or ctl('screen')['screen'] == 'paused':
        ctl('key', 'esc', 'tap')
        time.sleep(.3)
    took = time.time() - began
    ctl('wait', 40)
    return took


# --- pictures

# Where the camera stands to see one side of the block at 0, 202, 3 filling the middle of the picture.
VIEWS = {'north': (0.5, 202.5, 1.6, 0, 0), 'south': (0.5, 202.5, 5.4, 180, 0), 'west': (-1.4, 202.5, 3.5, -90, 0),
         'east': (2.4, 202.5, 3.5, 90, 0), 'up': (0.5, 204.4, 3.5, 180, 90), 'down': (0.5, 200.6, 3.5, 180, -90)}
HALF = 360 * .5 / (1.4 * 0.46630766)


def picture():
    ctl('screenshot', SHOT)
    with Image.open(SHOT) as image:
        image = image.convert('RGB')
    return [[image.getpixel((round(640 + HALF * ((x + .5) / 8 - 1)), round(360 + HALF * ((y + .5) / 8 - 1))))
             for x in range(16)] for y in range(16)]


def settled():
    """The side in view once two pictures are alike: a changed block takes a moment to show."""
    before = None
    for _ in range(12):
        ctl('wait', 3)
        now = picture()
        if now == before:
            break
        before = now
    return now


def brightness(shown, pixels):
    return sum(sum(shown[y][x]) for x, y in pixels) / max(1, len(pixels))


def room():
    """A dark room around the block."""
    run('gamerule send_command_feedback false', 'gamemode spectator', 'tp @s 0.5 200 0.5')
    for _ in range(10):
        ctl('wait', 40)  # The chunks may still be loading, and a fill does nothing until they are.
        run('fill -9 199 -9 9 209 9 stone outline', 'fill -8 200 -8 8 208 8 air', 'time set midnight',
            'gamerule advance_time false', 'weather clear', 'kill @e[type=item_display]', 'setblock 0 202 3 stone')
        ctl('camera', 'pose', *VIEWS['north'], '--fov', 50)
        if max(sum(pixel) for row in settled() for pixel in row) < 100:
            break
    else:
        raise SystemExit('the room does not get dark')
    ctl('options-set', 'chatVisibility', 2)


def show(what, view, beside=None):
    """One side of a block, alone or with another beside it; or of an item, floating at a block's size."""
    run('kill @e[type=item_display]', 'fill -1 202 2 1 202 4 air')
    if what.startswith('item '):
        run('summon item_display 0.5 202.5 3.5 {item:{id:"%s"},item_display:"none"}' % what[5:])
    else:
        run('setblock 0 202 3 ' + what)
        if beside:
            run('setblock 1 202 3 ' + beside)
    ctl('camera', 'pose', *VIEWS[view], '--fov', 50)


# --- what each look must show

SHADE = {'up': 1, 'down': .5, 'north': .8, 'south': .8, 'west': .6, 'east': .6}
GAME = json.loads(os.environ.get('SGO_GAME_FILES', 'null')) or os.path.expandvars(
    r'%APPDATA%\horizon-launcher\versions\nightly-2026-12-23-fe2aeab\.local\horizon-client\26.4.1')


def texture(name):
    with Image.open(os.path.join(GAME, 'assets', 'minecraft', 'textures', name.replace('minecraft:', '') + '.png')) as image:
        return image.convert('RGB').crop((0, 0, 16, 16))


def part(shown, drawn, pixels, view):
    """How bright some pixels are against full light: together, the least and the most."""
    each = []
    for x, y in pixels:
        full = sum(drawn[x, y]) * SHADE[view]
        each.append(sum(shown[y][x]) / max(1, full))
    lit = sum(sum(shown[y][x]) for x, y in pixels) / max(1, sum(sum(drawn[p]) * SHADE[view] for p in pixels))
    return round(lit, 2), round(min(each), 2), round(max(each), 2)


def of_look(look):
    words = look.split('_')
    return words[0] == 'border', 'subtle' in words, 'animated' in words


def expect(name, shown, ore, view, look, joined=None):
    """Compare one picture with the look: ore, border and stone."""
    border, subtle, _ = of_look(look)
    ink = {(x, y): c[:3] for x in range(16) for y in range(16) for c in [build.border_art(ore).getpixel((x, y))] if c[3]} if border else {}
    if joined:
        # The edge toward the neighbour is bare. Its corners belong to the other edges too.
        ink = {p: c for p, c in ink.items() if build.edges_of(*p) != {joined}}
    game = texture('block/' + SO.ORES[ore][1][0])
    glow = {p: game.getpixel(p) for p in build.shape(ore) if p not in ink}
    lit, low, _ = part(shown, glow, glow, view)
    check(name + ' ore', (.4 < lit < .8) if subtle else (lit > .9 and low > .7), (lit, low))
    if ink:
        lit, low, _ = part(shown, ink, ink, view)
        check(name + ' border', (.4 < lit < .75) if subtle else (lit > .8 and low > .7), (lit, low))
    rest = [(x, y) for x in range(16) for y in range(16) if (x, y) not in ink and (x, y) not in glow]
    dark = max(sum(shown[y][x]) for x, y in rest) / SHADE[view]
    check(name + ' stone', dark < 130, dark)


def glints(name, ore, view, look):
    """Watch one whole turn of the glint: it must brighten the ore and leave the stone alone."""
    border, _, _ = of_look(look)
    ink = {(x, y) for x in range(16) for y in range(16) if border and build.border_art(ore).getpixel((x, y))[3]}
    glow = set(build.shape(ore)) - ink
    rest = [(x, y) for x in range(16) for y in range(16) if (x, y) not in ink | glow]
    seen, end = [], time.time() + 3.6
    while time.time() < end:
        seen.append(picture())
    spread = lambda pixels: max(brightness(f, pixels) for f in seen) / max(1, min(brightness(f, pixels) for f in seen))
    check(name + ' glint on the ore', spread(glow) > 1.03, (len(seen), spread(glow)))
    # The band fades out on both sides, so its faint parts must show too, not only the middle.
    rise = [max(sum(f[y][x]) for f in seen) - min(sum(f[y][x]) for f in seen) for x, y in glow]
    check(name + ' whole band', sum(r > 12 for r in rise) > .9 * len(rise), sorted(rise)[:6])
    if ink:
        check(name + ' glint on the border', spread(ink) > 1.03, spread(ink))
    check(name + ' glint not on the stone', spread(rest) < 1.05, spread(rest))
    return min(seen, key=lambda f: brightness(f, ink | glow))


def debris(look):
    """Ancient debris glows whole, without a border."""
    _, subtle, animated = of_look(look)
    everywhere = [(x, y) for x in range(16) for y in range(16)]
    for view in ('north',) if animated else SIDES:
        show('minecraft:ancient_debris', view)
        ctl('wait', 20)
        shown = settled() if not animated else None
        if animated:
            seen, end = [], time.time() + 3.6
            while time.time() < end:
                seen.append(picture())
            shown = min(seen, key=lambda f: brightness(f, everywhere))
            spread = max(brightness(f, everywhere) for f in seen) / brightness(shown, everywhere)
            check('%s debris glint' % look, spread > 1.03, spread)
        game = texture('block/ancient_debris_' + ('top' if view in ('up', 'down') else 'side'))
        lit, low, _ = part(shown, {p: game.getpixel(p) for p in everywhere}, everywhere, view)
        check('%s debris %s' % (look, view), (.35 < lit < .8) if subtle else lit > .8, (lit, low))


def test_look(look):
    print(look, 'chosen in %.1f s' % choose(look), flush=True)
    animated = of_look(look)[2]
    for ore in args.ores:
        if args.joins:
            joins(look, ore)
            continue
        if ore == 'ancient_debris':
            debris(look)
            continue
        here = [name for name in build.of_ore(ore) if exists(name)]
        for view in ('north',) if animated else SIDES:
            show(here[0], view)
            ctl('wait', 20)
            shown = glints('%s %s %s' % (look, ore, view), ore, view, look) if animated else settled()
            expect('%s %s %s' % (look, ore, view), shown, ore, view, look)
        if animated:
            continue
        # Every block that holds the ore, the first one beside each: the border joins across stones.
        for name in here[1:] if of_look(look)[0] and not of_look(look)[1] else here[1:2]:
            show(name, 'south', here[0])
            expect('%s %s beside %s' % (look, name, here[0]), settled(), ore, 'south', look, 'right' if of_look(look)[0] else None)
        show('item ' + here[-1], 'south')
        run('data merge entity @e[type=item_display,limit=1] {brightness:{sky:4,block:0}}')
        shown = settled()
        # An item is lit its own way: only what is brighter than the stone counts.
        ink = {(x, y) for x in range(16) for y in range(16) if build.border_art(ore).getpixel((x, y))[3]} if of_look(look)[0] else set()
        glow = set(build.shape(ore)) | ink
        rest = [(x, y) for x in range(16) for y in range(16) if (x, y) not in glow]
        check('%s %s in the hand' % (look, here[-1]), brightness(shown, glow) > 1.6 * brightness(shown, rest), brightness(shown, glow))
        ITEMS.append((look, here[-1], round(brightness(shown, glow)), round(brightness(shown, ink)), round(brightness(shown, rest))))


# Which way is right and up in the picture of each side.
PLANE = {'north': ((-1, 0, 0), (0, 1, 0)), 'south': ((1, 0, 0), (0, 1, 0)), 'west': ((0, 0, 1), (0, 1, 0)),
         'east': ((0, 0, -1), (0, 1, 0)), 'up': ((1, 0, 0), (0, 0, -1)), 'down': ((1, 0, 0), (0, 0, 1))}
AROUND = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]
EDGES = {'top': (0, 1), 'bottom': (0, -1), 'left': (-1, 0), 'right': (1, 0)}


def joins(look, ore, rounds=8):
    """A block among others at random, on every side: each pixel of its border is there or not, as it must be."""
    here = [name for name in build.of_ore(ore) if exists(name)]
    ink = {(x, y): c for x in range(16) for y in range(16) for c in [build.border_art(ore).getpixel((x, y))] if c[3]}
    glow, dice = set(build.shape(ore)), random.Random(1)
    for view in SIDES:
        (rx, ry, rz), (ux, uy, uz) = PLANE[view]
        for turn in range(rounds):
            near = {at for at in AROUND if dice.random() < .6}
            run('fill -1 201 2 1 203 4 air', 'setblock 0 202 3 ' + here[0])
            run(*('setblock %d %d %d %s' % (a * rx + b * ux, 202 + a * ry + b * uy, 3 + a * rz + b * uz, dice.choice(here))
                  for a, b in near))
            ctl('camera', 'pose', *VIEWS[view], '--fov', 50)
            ctl('wait', 8)
            shown, wrong = settled(), []
            for (x, y), colour in ink.items():
                own = build.edges_of(x, y)
                open_ = any(EDGES[e] not in near for e in own)
                corner = len(own) == 2 and tuple(map(sum, zip(*(EDGES[e] for e in own)))) not in near
                want = open_ or corner
                lit = sum(shown[y][x]) / (sum(colour[:3]) * SHADE[view])
                if (x, y) not in glow and (lit > (.33 if of_look(look)[1] else .6)) != want:
                    wrong.append((x, y, want, round(lit, 2)))
            check('%s %s joins %s, %s' % (look, ore, view, sorted(near)), not wrong, wrong[:4])


ITEMS = []
KNOWN = {}


def exists(name):
    """Whether this game has the block (Seamless Ores may not be installed)."""
    if name not in KNOWN:
        run('setblock 0 206 0 air', 'setblock 0 206 0 ' + name)
        ctl('wait', 3)
        KNOWN[name] = name.split(':')[1] in json.dumps(ctl('block', 0, 206, 0))
    return KNOWN[name]


if __name__ == '__main__':
    room()
    for look in args.looks or [(folder or 'border/')[:-1] for folder, *_ in build.looks()]:
        test_look(look)
    want = [name for ore in args.ores if ore != 'ancient_debris' for name in build.of_ore(ore)]
    if args.joins:
        want = []
    check('the game has every ore, or all but those of Seamless Ores',
          all(KNOWN[n] == (KNOWN[want[-1]] or n.startswith('minecraft:')) for n in want), [n for n in want if not KNOWN[n]])
    for line in ITEMS:
        print('item', *line)
    print('%d blocks known, %d checks passed, %d failed' % (sum(KNOWN.values()), passed, len(failed)))
    raise SystemExit(bool(failed))
