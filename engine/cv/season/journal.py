from .util import clone, stable_hash


class StepFailed(Exception):
    pass


def entry(journal, run_id, step):
    return journal.get(run_id, {}).get(step)


def is_done(journal, run_id, step):
    found = entry(journal, run_id, step)
    return bool(found) and found["status"] == "done"


def mark(journal, run_id, step, status, inputs=None, result=None, error=None):
    run = journal.setdefault(run_id, {})
    previous = run.get(step, {})
    run[step] = {
        "status": status,
        "inputs_hash": stable_hash(inputs) if inputs is not None else previous.get("inputs_hash"),
        "result": result if result is not None else previous.get("result"),
        "error": error,
        "attempts": previous.get("attempts", 0) + (1 if status in ("failed", "done") else 0),
    }


def first_unfinished(journal, run_id, steps):
    for step in steps:
        if not is_done(journal, run_id, step):
            return step
    return None


def run_step(holder, run_id, step, inputs, fn, save):
    """holder is the dict that owns the 'journal' key and all mutable state.

    fn(work) mutates a copy of holder; the copy replaces holder and is saved
    in one go, so state change and journal mark can never be split."""
    journal = holder.setdefault("journal", {})
    if is_done(journal, run_id, step):
        return entry(journal, run_id, step)["result"]
    work = clone(holder)
    try:
        result = fn(work)
    except Exception as exc:
        mark(holder["journal"], run_id, step, "failed", inputs, error=f"{type(exc).__name__}: {exc}")
        save(holder)
        raise
    mark(work["journal"], run_id, step, "done", inputs, result=result or {})
    holder.clear()
    holder.update(work)
    save(holder)
    return result or {}


def mirror_rows(journal, run_id):
    return [{"key": f"{run_id}:{name}", "data": dict(rec, run_id=run_id, step=name)}
            for name, rec in journal.get(run_id, {}).items()]
