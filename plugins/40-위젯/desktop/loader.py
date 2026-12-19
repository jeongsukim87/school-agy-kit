# school-widget-loader-v1
def _school_widget(host):
    import os, runpy
    from pathlib import Path
    kind = "__KIND__"
    base = Path(os.environ["LOCALAPPDATA"]) / "SchoolWidgetUpdates" / kind
    def create(folder):
        ui = runpy.run_path(str(folder / "ui.py"))["extend"](host)
        return runpy.run_path(str(folder / "client.py"))["attach"](ui, base, kind)

    # An interrupted trial never replaces the last working release.
    pending, trial = base / "pending", base / "trial"
    active, previous = base / "active", base / "previous"
    if not active.exists() and previous.exists():
        previous.rename(active)
    if trial.exists() and active.exists():
        import shutil
        shutil.rmtree(trial, ignore_errors=True)
    if pending.exists() and not trial.exists():
        try:
            pending.rename(trial)
            candidate = create(trial)
            class Trial(candidate):
                def __init__(self):
                    super().__init__()
                    self.root.after(750, self.accept_update)

                def accept_update(self):
                    import shutil
                    if not self.root.winfo_exists() or not trial.exists():
                        return
                    if previous.exists():
                        shutil.rmtree(previous)
                    if active.exists():
                        active.rename(previous)
                    try:
                        trial.rename(active)
                    except OSError:
                        if not active.exists() and previous.exists():
                            previous.rename(active)
            return Trial
        except Exception:
            pass
    try:
        return create(active)
    except Exception:
        if previous.exists():
            return create(previous)
        return host


if __name__ == "__main__":
    def Widget(_original=Widget):
        try:
            current = _school_widget(_original)
        except Exception:
            current = _original
        return current()
# end-school-widget-loader
