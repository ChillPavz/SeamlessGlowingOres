"""Pick a jar from a jar library by mod id, Minecraft version and loader, instead of naming a file.

The library is <root>/<mod>/<file> plus <root>/_library.json, which lists for every file the Minecraft version and
loader pairs it serves ("26.2|neoforge"). Mod ids come from each jar's own metadata (fabric.mod.json, quilt.mod.json,
mods.toml, neoforge.mods.toml) and are cached in <root>/.modids.json, refreshed when a file changes.

Choosing a version: the exact one if the library has it; otherwise (unless exact=True) the newest older one, and
failing that the oldest newer one, which stands in until the mod ships a build for that version.
"""
import json
import os
import re
import zipfile

LOADERS = ("neoforge", "fabric", "forge", "quilt")


def mc_key(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3])


def read_modids(path):
    """The mod ids a jar declares, its own first."""
    ids = []
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            for meta in ("fabric.mod.json", "quilt.mod.json"):
                if meta in names:
                    j = json.loads(z.read(meta).decode("utf-8", "replace"), strict=False)
                    i = j.get("id") or (j.get("quilt_loader") or {}).get("id")
                    if i:
                        ids.append(i)
            for meta in ("META-INF/neoforge.mods.toml", "META-INF/mods.toml"):
                if meta in names:
                    raw = z.read(meta).decode("utf-8", "replace")
                    for block in raw.split("[[mods]]")[1:]:
                        m = re.search(r'(?m)^\s*modId\s*=\s*"([^"]+)"', block)
                        if m:
                            ids.append(m.group(1))
    except (OSError, zipfile.BadZipFile, ValueError):
        pass
    seen = []
    for i in ids:
        if i not in seen:
            seen.append(i)
    return seen


class Library:
    def __init__(self, root):
        self.root = root
        with open(os.path.join(root, "_library.json"), encoding="utf-8") as f:
            self.manifest = json.load(f)
        cache_file = os.path.join(root, ".modids.json")
        try:
            with open(cache_file, encoding="utf-8") as f:
                cache = json.load(f)
        except (OSError, ValueError):
            cache = {}
        self.files = []  # (slug, path, pairs, modids)
        changed = False
        for slug, e in self.manifest.get("mods", {}).items():
            for name, f in (e.get("files") or {}).items():
                path = os.path.join(root, slug, name)
                if not os.path.exists(path):
                    continue
                st = os.stat(path)
                key = f"{slug}/{name}"
                stamp = [st.st_size, int(st.st_mtime)]
                hit = cache.get(key)
                if not hit or hit.get("stamp") != stamp:
                    hit = {"stamp": stamp, "ids": read_modids(path)}
                    cache[key] = hit
                    changed = True
                self.files.append((slug, path, f.get("pairs") or [], hit["ids"]))
        if changed:
            try:
                with open(cache_file + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(cache, f)
                os.replace(cache_file + ".tmp", cache_file)
            except OSError:
                pass

    def slug_of(self, mod):
        """The library folder of a mod id (or the folder itself when given one)."""
        for slug, _, _, ids in self.files:
            if mod in ids:
                return slug
        return mod if mod in self.manifest.get("mods", {}) else None

    def candidates(self, mod, loaders=LOADERS):
        out = []
        for slug, path, pairs, ids in self.files:
            if mod not in ids and mod != slug:
                continue
            for pair in pairs:
                v, loader = pair.split("|")
                if loader in loaders:
                    out.append((v, loader, path))
        return out

    def pick(self, mod, mc, loaders=LOADERS, exact=False):
        """The jar for `mod` on Minecraft `mc`, one of `loaders` (in order of preference), or None."""
        cands = self.candidates(mod, loaders)
        if not cands:
            return None
        want = mc_key(mc)
        versions = sorted({v for v, _, _ in cands}, key=mc_key)
        chosen = [v for v in versions if mc_key(v) == want]
        if not chosen and not exact:
            older = [v for v in versions if mc_key(v) < want]
            newer = [v for v in versions if mc_key(v) > want]
            chosen = older[-1:] or newer[:1]
        if not chosen:
            return None
        v = chosen[0]
        for loader in loaders:
            for cv, cl, path in cands:
                if cv == v and cl == loader:
                    return path
        return None
