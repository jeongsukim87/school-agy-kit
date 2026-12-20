import base64, json, os, runpy, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

DESK = Path(__file__).resolve().parent
module = runpy.run_path(str(DESK/"client.py"))
load = runpy.run_path(str(DESK/"loader.py"))["_school_widget"]


class Window:
    def after(self, ms, fn):
        if ms == 750:
            self.commit = fn
    def winfo_exists(self):
        return True


class Host:
    def __init__(self):
        self.root = Window()
        self.menu = self
    def index(self, key):
        return 2
    def insert_command(self, *args, **kwargs):
        self.label = kwargs["label"]


class TestUpdates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)/"SchoolWidgetUpdates"/"__KIND__"
        env = patch.dict(os.environ, LOCALAPPDATA=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        (self.base/"active").mkdir(parents=True)
        (self.base/"active"/"client.py").write_bytes((DESK/"client.py").read_bytes())
        (self.base/"active"/"ui.py").write_text("def extend(host): return host", encoding="utf8")
        self.source = {"client.py": (DESK/"client.py").read_bytes(),
                       "calendar.py": b"def extend(host):\n class Updated(host): version = 2\n return Updated\n"}
        self.files = {module["blob"](v):v for v in self.source.values()}
        self.tree = [{"path":module["PREFIX"]+k, "sha":module["blob"](v), "type":"blob"} for k,v in self.source.items()]

    def get(self, url):
        if "trees/" in url:
            return {"tree":self.tree}
        return {"content":base64.b64encode(self.files[url.split("/")[-1]]), "encoding":"base64"}

    def prepare(self):
        with patch.dict(module["prepare"].__globals__, get=self.get):
            return module["prepare"](self.base, "calendar")

    def test_trial_and_backup(self):
        self.prepare()
        self.assertTrue((self.base/"pending").exists())
        instance = load(Host)()
        self.assertEqual(instance.version, 2)
        self.assertEqual(instance.label, "업데이트 확인")
        instance.root.commit()
        self.assertTrue((self.base/"previous"/"ui.py").exists())
        self.assertEqual(load(Host)().version, 2)
        self.assertIn("최신", self.prepare())

    def test_unfinished_start_recovers(self):
        self.prepare()
        load(Host)()
        self.assertFalse(hasattr(load(Host)(), "version"))
        self.assertFalse((self.base/"trial").exists())

    def test_corrupt_download(self):
        self.files[self.tree[-1]["sha"]] = b"broken"
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse((self.base/"pending").exists())
        self.assertEqual(load(Host)().label, "업데이트 확인")

    def test_folded_transparency(self):
        class Chip(Host):
            def present_chip(self, width, height, pixels):
                self.pixels = pixels
        path = self.base.parent.parent / "SchoolWidgetLauncher" / "transparency.txt"
        path.parent.mkdir()
        source = bytes((12, 80, 120, 200))
        for value, expected in (("50", bytes((6, 40, 60, 100))),
                                ("80", bytes((2, 16, 24, 40))),
                                ("0", source), ("100", source), ("bad", source)):
            path.write_text(value, encoding="ascii")
            widget = module["attach"](Chip, self.base, "calendar")()
            widget.present_chip(1, 1, source)
            self.assertEqual(widget.pixels, expected)

    def test_dock_palette(self):
        class ColorHost(Host):
            def __init__(self):
                super().__init__()
                self.theme = self
                self.palette = {}
                self.m = self
                self.saved = []
            def set(self, name):
                self.name = name
            def change_background(self, persist=True):
                if persist:
                    self.saved.append(self.name)
            def apply_theme(self, name):
                pass
            conf = {}
            def type(self, i):
                return "command"

        folder = self.base.parent.parent/"SchoolWidgetLauncher"
        folder.mkdir()
        path = folder/"theme.txt"
        for kind in ("lesson","shortcut","calendar"):
            base = self.base.parent/kind
            base.mkdir()
            create = module["attach"](ColorHost, base, kind)
            for i,name in enumerate(module["PALETTE"]):
                path.write_text(f"{i:032x}:{name}",encoding="utf8")
                widget = create()
                self.assertEqual(widget.saved,["기본" if kind=="lesson" and name=="검정" else name])
                self.assertEqual(create().saved,[])
            path.write_text("f"*32+":핑크",encoding="utf8")
            widget._color_stamp = None
            widget.sync_color()
            self.assertEqual(widget.saved,["핑크","핑크"])
            path.write_text("e"*32+":unknown",encoding="utf8")
            widget.sync_color()
            self.assertEqual(len(widget.saved),2)

    def test_offline(self):
        self.get = lambda url: (_ for _ in ()).throw(OSError())
        with self.assertRaises(OSError):
            self.prepare()
        self.assertEqual(load(Host)().label, "업데이트 확인")


if __name__ == "__main__":
    unittest.main()
