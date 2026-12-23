"""Build Seamless Glowing Ores for Horizon: the pack in pack/, and its zip in build/.

    py -3.14 tools/build.py                 # every ore
    py -3.14 tools/build.py --ores iron     # only these, for a trial

Needs Pillow, the border art (Assets/Textures/borders/vanilla, or the folder SGO_ART names) and Seamless
Ores for Horizon checked out beside this folder, whose tools/build.py holds the ores and their shapes.

The pack holds no picture of the game's: the models show parts of the ore textures the player has. What it
does hold is the borders, and white shapes for the glint.
"""
import argparse
import importlib.util
import json
import math
import os
import shutil
import sys
import zipfile

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACK = os.path.join(ROOT, 'pack')
BESIDE = os.path.dirname(ROOT)
ART = os.environ.get('SGO_ART') or os.path.join(os.path.dirname(BESIDE), 'Assets', 'Textures', 'borders', 'vanilla')
NAME = 'seamlessglowingores'
OURS = NAME + ':'
SIDES = ('down', 'up', 'north', 'south', 'west', 'east')

# How bright the ore is, 0 to 15, and how much of the border and glint shows.
# 7 lies between half of full light in a dark cave and half of it under the night sky (measured).
STRENGTHS = {'Regular': (15, 1.0), 'Subtle': (7, 0.5)}
# Each side keeps the game's own shading, as in the Java edition.
# How far the border and the glint stand off the block, in pixels. The ore stands off by Seamless Ores' 0.01.
TOP_OFF = 0.02

# The glint, as in the Java edition: a band grows from the middle of each side to its corners.
SWEEP, FRAMETIME, REST, HALF_WIDTH, PEAK = 12, 2, 40, 2.5, 0.65
GLINT = {'frametime': FRAMETIME, 'frames': [{'index': 0, 'time': REST}] + list(range(1, SWEEP + 1))}


def seamless_ores():
    """Seamless Ores' own build tool, for its ores and how it cuts their shapes."""
    path = os.path.join(BESIDE, 'seamlessores-horizon', 'tools', 'build.py')
    spec = importlib.util.spec_from_file_location('seamlessores_build', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SO = seamless_ores()


def write(name, data):
    path = os.path.join(PACK, *name.split('/'))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if isinstance(data, Image.Image):
        data.save(path, optimize=True)
        return
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')


# --- pictures

def lift(x, y, frame):
    """How far the glint takes a pixel toward white in a frame, 0 to 1. Frame 0 is the rest."""
    if not frame:
        return 0
    centre = -HALF_WIDTH + (15 + 2 * HALF_WIDTH) * (frame - .5) / SWEEP
    away = abs(abs(x - 7.5) + abs(y - 7.5) - centre)
    return PEAK * max(0, 1 - away / HALF_WIDTH)


def glint(image, frame):
    """A picture with the glint of that frame on what it shows."""
    out = image.copy()
    for x in range(16):
        for y in range(16):
            *colour, alpha = image.getpixel((x, y))
            if alpha:
                by = lift(x, y, frame)
                out.putpixel((x, y), (*(round(c + (255 - c) * by) for c in colour), alpha))
    return out


def shine(pixels, frame, share):
    """The glint of a frame on some pixels, as white over what lies below: the game's ore is not ours to draw."""
    out = Image.new('RGBA', (16, 16), (255, 255, 255, 0))
    for x, y in pixels:
        out.putpixel((x, y), (255, 255, 255, round(255 * lift(x, y, frame) * share)))
    return out


def faded(image, share):
    image = image.copy()
    image.putalpha(image.getchannel('A').point(lambda a: int(a * share)))
    return image


def beside(images):
    out = Image.new('RGBA', (sum(i.width for i in images), images[0].height))
    for at, image in enumerate(images):
        out.paste(image, (at * image.width, 0))
    return out


def below(images):
    out = Image.new('RGBA', (images[0].width, sum(i.height for i in images)))
    for at, image in enumerate(images):
        out.paste(image, (0, at * image.height))
    return out


def edges_of(x, y):
    """The sides of the picture a pixel of the border belongs to: the nearest, two in a corner."""
    away = {'top': y, 'bottom': 15 - y, 'left': x, 'right': 15 - x}
    return {edge for edge, far in away.items() if far == min(away.values())}


# The five tiles of Fusion's `pieced` layout: the edges that are drawn, and whether the corners are.
PIECES = [({'top', 'bottom', 'left', 'right'}, True), (set(), False), ({'left', 'right'}, False),
          ({'top', 'bottom'}, False), (set(), True)]


def pieces(border, shine_):
    """The border's connected sheet, for one frame, with the glint of the ore inside it.

    One layer for both saves a face on every side.
    """
    out = []
    for edges, corners in PIECES:
        line = Image.new('RGBA', (16, 16))
        for x in range(16):
            for y in range(16):
                own = edges_of(x, y)
                if own & edges or corners and len(own) == 2:
                    line.putpixel((x, y), border.getpixel((x, y)))
        tile = Image.alpha_composite(shine_, line)
        if not tile.getbbox():
            # Horizon draws no border at all where a quarter of the side has an empty tile. Too faint to be drawn.
            tile.putpixel((8, 8), (255, 255, 255, 1))
        out.append(tile)
    return beside(out)


def border_art(ore):
    image = Image.open(os.path.join(ART, SO.ORES[ore][0] + '_border.png')).convert('RGBA')
    if image.size != (16, 16):
        sys.exit('not 16 pixels wide and high: the border of ' + ore)
    return image


# --- models

def cube(texture, off, emission, end=None):
    """A layer over the whole block, `off` pixels from it."""
    faces = {side: {'uv': [0, 0, 16, 16], 'texture': end if end and side in ('down', 'up') else texture, 'cullface': side}
             for side in SIDES}
    return glowing({'from': [-off] * 3, 'to': [16 + off] * 3, 'faces': faces}, emission)


def glowing(element, emission):
    return {**element, 'light_emission': emission}


def block():
    """The block itself, lit as usual."""
    faces = {side: {'texture': '#end' if side in ('down', 'up') else '#side', 'cullface': side} for side in SIDES}
    return {'from': [0, 0, 0], 'to': [16, 16, 16], 'faces': faces}


def shape(ore):
    """The pixels of the ore in its stone."""
    path = os.path.join(SO.JAVA, 'shared', 'textures', 'block', SO.ORES[ore][0] + '_overlay.png')
    drawn = Image.open(path).convert('RGBA')
    if drawn.size != (16, 16):
        sys.exit('not 16 pixels wide and high: ' + ore)
    return [(x, y) for x in range(16) for y in range(16) if drawn.getpixel((x, y))[3]]


# --- the looks

def looks():
    """Every look: its folder in the pack ('' is the one without a choice made), and its three settings."""
    for border in (True, False):
        for strength in STRENGTHS:
            for animated in (False, True):
                words = ['border' if border else 'glow'] + ['subtle'] * (strength == 'Subtle') + ['animated'] * animated
                folder = '_'.join(words)
                yield '' if folder == 'border' else folder + '/', border, strength, animated


def condition(border, strength, animated):
    is_ = lambda name, on: ('' if on else '!') + "config('%s%s')" % (OURS, name)
    return ' && '.join([is_('border', border), "config('%sstrength') == '%s'" % (OURS, strength), is_('animated', animated)])


def of_ore(ore):
    """The blocks that hold an ore: the game's and Seamless Ores'."""
    return (['minecraft:' + form for form in SO.ORES[ore][1]] + [SO.OURS + name for name, _, own, _ in SO.PAIRS if own == ore])


def connects(ore):
    return {'type': 'connecting', 'layout': 'pieced',
            'connections': [{'type': 'match_block', 'blocks': of_ore(ore), 'ignore_missing': True}]}


def ore_look(ore, folder, border, strength, animated):
    """One ore in one look: the model for the world, the one for items, and their pictures."""
    emission, share = STRENGTHS[strength]
    pixels = shape(ore)
    base = [block()]
    for side in SIDES:
        base += [glowing(SO.speck(side, *part), emission) for part in SO.rectangles(pixels)]
    textures = {'ore': 'minecraft:block/' + SO.ORES[ore][1][0]}
    models, art = folder + 'assets/%s/models/block/%s' % (NAME, ore), folder + 'assets/%s/textures/block/%s' % (NAME, ore)
    top = 'border' if border else 'glint' if animated else None
    moves = {'animation': GLINT} if animated else {}
    turns = range(SWEEP + 1 if animated else 1)
    shines = [shine(pixels, frame, share) for frame in turns]
    if border:
        borders = [glint(faded(border_art(ore), share), frame) for frame in turns]
        write(art + '_border.png', below([pieces(*pair) for pair in zip(borders, shines)]))
        # The game must be told the size of a frame that is not square, or it takes the sheet for a missing texture.
        sized = {'animation': {'width': 16 * len(PIECES), 'height': 16, **GLINT}} if animated else {}
        write(art + '_border.png.mcmeta', {'fusion': connects(ore), **sized})
        write(art + '_border_item.png', below([Image.alpha_composite(under, over) for over, under in zip(borders, shines)]))
        if animated:
            write(art + '_border_item.png.mcmeta', moves)
    elif animated:
        write(art + '_glint.png', below(shines))
        write(art + '_glint.png.mcmeta', moves)
    for form in ('', '_item'):
        own, layers = dict(textures), list(base)
        if top:
            own[top] = OURS + 'block/%s_%s%s' % (ore, top, form if border else '')
            layers.append(cube('#' + top, TOP_OFF, 15))
        write(models + form + '.json', {'parent': 'minecraft:block/block', 'textures': own, 'elements': layers})


def ore_blocks(ore):
    """The block models and item files of an ore's blocks. They are the same in every look."""
    for name in of_ore(ore):
        space, path = name.split(':')
        if space == 'minecraft':
            textures = dict.fromkeys(('particle', 'side', 'end'), 'minecraft:block/' + path)
        else:
            textures = SO.load(SO.MOD, 'assets', space, 'models', 'block', path + '.json')['textures']
        # Horizon reads Fusion's loader only from the block's own model, not from a parent.
        write('assets/%s/models/block/%s.json' % (space, path),
              {'loader': 'fusion:model', 'type': 'connecting', 'parent': OURS + 'block/' + ore, 'textures': textures})
        write('assets/%s/models/item/%s.json' % (space, path), {'parent': OURS + 'block/%s_item' % ore, 'textures': textures})
        write('assets/%s/items/%s.json' % (space, path),
              {'model': {'type': 'minecraft:model', 'model': '%s:item/%s' % (space, path)}})


def debris_look(folder, strength, animated):
    """Ancient debris glows as a whole and has no border, as in the Java edition."""
    emission, share = STRENGTHS[strength]
    layers, textures = [cube('#side', 0, emission, '#end')], {}
    if animated:
        textures['glint'] = OURS + 'block/glint'
        layers.append(cube('#glint', TOP_OFF, 15))
        everywhere = [(x, y) for x in range(16) for y in range(16)]
        frames = [shine(everywhere, frame, share) for frame in range(SWEEP + 1)]
        write(folder + 'assets/%s/textures/block/glint.png' % NAME, below(frames))
        write(folder + 'assets/%s/textures/block/glint.png.mcmeta' % NAME, {'animation': GLINT})
    write(folder + 'assets/%s/models/block/ancient_debris.json' % NAME,
          {'parent': 'minecraft:block/block', 'textures': textures, 'elements': layers})


def debris_block():
    side, end = ('minecraft:block/ancient_debris_' + part for part in ('side', 'top'))
    write('assets/minecraft/models/block/ancient_debris.json',
          {'parent': OURS + 'block/ancient_debris', 'textures': {'particle': side, 'side': side, 'end': end}})


# --- the options and the pack itself

OPTIONS = {
    'border': ({'default_value': True}, 'Border', 'A bright outline around each vein, joined across its blocks.'),
    'strength': ({'default_value': 'Regular', 'allowed_values': list(STRENGTHS)}, 'Strength', 'Subtle glows at half strength.'),
    'animated': ({'default_value': False}, 'Glint', 'A shine runs over the ores every few seconds.'),
}


def options():
    text = {}
    for order, (name, (entry, title, about)) in enumerate(OPTIONS.items()):
        write('assets/%s/polytone/config_entries/%s.json' % (NAME, name), {**entry, 'display_order': order})
        text['config.%s.%s' % (NAME, name)] = title
        text['config.%s.%s.tooltip' % (NAME, name)] = about
    write('assets/%s/lang/en_us.json' % NAME, text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--ores', nargs='+', choices=[*SO.ORES, 'ancient_debris'], default=[*SO.ORES, 'ancient_debris'])
    ores = parser.parse_args().ores
    shutil.rmtree(PACK, ignore_errors=True)
    entries = []
    for folder, border, strength, animated in looks():
        for ore in ores:
            if ore == 'ancient_debris':
                debris_look(folder, strength, animated)
            else:
                ore_look(ore, folder, border, strength, animated)
        if folder:
            # No game version has format 0: only the condition turns the folder on.
            entries.append({'formats': [0, 0], 'min_format': 0, 'max_format': 0, 'directory': folder[:-1],
                            'polytone_condition': condition(border, strength, animated)})
    for ore in ores:
        debris_block() if ore == 'ancient_debris' else ore_blocks(ore)
    options()
    write('pack.mcmeta', {'pack': {'description': 'Every ore glows, with a border that joins up.',
                                   'min_format': 88, 'max_format': 999}, 'overlays': {'entries': entries}})
    shutil.copyfile(os.path.join(ROOT, 'icon.png'), os.path.join(PACK, 'pack.png'))
    target = os.path.join(ROOT, 'build', 'SeamlessGlowingOres-Horizon.zip')
    os.makedirs(os.path.dirname(target), exist_ok=True)
    count = 0
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as out:
        for place, _, files in sorted(os.walk(PACK)):
            for file in sorted(files):
                path = os.path.join(place, file)
                info = zipfile.ZipInfo(os.path.relpath(path, PACK).replace(os.sep, '/'), (2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                with open(path, 'rb') as f:
                    out.writestr(info, f.read())
                count += 1
    print('%d files, %d KB: %s' % (count, os.path.getsize(target) / 1024, target))


if __name__ == '__main__':
    main()
