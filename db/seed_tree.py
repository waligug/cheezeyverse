#!/usr/bin/env python3
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TAG = "$cvseed$"


def literal(obj):
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if TAG in text:
        raise SystemExit("data contains the SQL quote tag")
    return f"{TAG}{text}{TAG}::jsonb"


def build_sql(tree, training=None, archetypes=None):
    nodes = [dict(n, kind=n.get("kind", "node")) for n in tree.get("nodes", [])]
    have = {n["id"] for n in nodes}
    for sig in tree.get("signatures", []):
        if sig["id"] in have:
            continue
        nodes.append({
            "id": sig["id"], "kind": "signature", "level": sig.get("level", "pro"),
            "path": sig.get("path"), "specialty": None, "name": sig["name"],
            "text": sig.get("blurb"), "cost": sig.get("cost", 0), "requires": [], "excludes": [],
            "effects": sig.get("effects", {}),
        })
    for i, n in enumerate(nodes):
        n["sort"] = i
    meta = [{"kind": "path", "id": p["id"], "path": None, "name": p["name"],
             "blurb": p.get("blurb"), "icon": p.get("icon")} for p in tree.get("paths", [])]
    meta += [{"kind": "specialty", "id": s["id"], "path": s.get("path"), "name": s["name"],
              "blurb": s.get("blurb"), "icon": s.get("icon")} for s in tree.get("specialties", [])]

    out = ["drop table if exists public.cv2_seed_nodes;"]
    out.append(f"""insert into public.cv2_tree_meta (kind, id, path, name, blurb, icon)
select m.kind, m.id, m.path, m.name, m.blurb, m.icon
from jsonb_to_recordset({literal(meta)}) as m(kind text, id text, path text, name text, blurb text, icon text)
on conflict (kind, id) do update set path = excluded.path, name = excluded.name, blurb = excluded.blurb, icon = excluded.icon;""")
    out.append(f"""create table public.cv2_seed_nodes as
select n.id, n.kind, n.level, n.path, n.specialty, n.name, n.text, n.cost,
  coalesce(array(select jsonb_array_elements_text(n.requires)), '{{}}') as requires,
  coalesce(array(select jsonb_array_elements_text(n.excludes)), '{{}}') as excludes,
  coalesce(n.effects, '{{}}'::jsonb) as effects, n.sort
from jsonb_to_recordset({literal(nodes)}) as n(id text, kind text, level text, path text, specialty text, name text,
  text text, cost int, requires jsonb, excludes jsonb, effects jsonb, sort int);""")
    out.append("""insert into public.cv2_tree_nodes (id, kind, level, path, specialty, name, text, cost, requires, excludes, effects, active, sort)
select id, kind, level, path, specialty, name, text, cost, requires, excludes, effects, true, sort from public.cv2_seed_nodes
on conflict (id) do update set kind = excluded.kind, level = excluded.level, path = excluded.path,
  specialty = excluded.specialty, name = excluded.name, text = excluded.text, cost = excluded.cost,
  requires = excluded.requires, excludes = excluded.excludes, effects = excluded.effects,
  active = true, sort = excluded.sort;
update public.cv2_tree_nodes set active = false where id not in (select id from public.cv2_seed_nodes);
drop table public.cv2_seed_nodes;""")
    settings = {}
    if "respec_cost" in tree:
        settings["respec_cost"] = tree["respec_cost"]
    if "prestige" in tree:
        settings["prestige"] = tree["prestige"]
    if "side_path" in tree:
        settings["side_path"] = tree["side_path"]
    if training:
        settings["focus_ids"] = [f["id"] for f in training.get("focuses", [])]
    if archetypes:
        settings["archetype_ids"] = [a["id"] for a in archetypes.get("archetypes", [])]
    for key, value in settings.items():
        out.append(f"""insert into public.cv2_settings (key, value) values ('{key}', {literal(value)})
on conflict (key) do update set value = excluded.value, updated_at = now();""")
    return "\n".join(out) + "\n"


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "game" / "tree.json"
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "db" / "seed_tree.sql"
    tree = json.loads(src.read_text(encoding="utf-8"))
    training_path = src.parent / "training.json"
    training = json.loads(training_path.read_text(encoding="utf-8")) if training_path.exists() else None
    archetypes_path = ROOT / "game" / "archetypes.json"
    archetypes = json.loads(archetypes_path.read_text(encoding="utf-8")) if archetypes_path.exists() else None
    dest.write_text(build_sql(tree, training, archetypes), encoding="utf-8")
    print(f"wrote {dest} ({len(tree.get('nodes', []))} nodes)")


if __name__ == "__main__":
    main()
