"""Regresiones de Wild Files: modelos GTK3 reales sin abrir una ventana."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from file_backend import read_directory
from file_dnd import FileDragDrop
from main import FileManagerWindow, Gdk, GLib, Gtk


PRESS = Gdk.EventType.BUTTON_PRESS
RELEASE = Gdk.EventType.BUTTON_RELEASE
DOUBLE = Gdk.EventType.DOUBLE_BUTTON_PRESS


class Navigation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in (".oculta", "fotos2", "fotos10"):
            (self.root / name).mkdir()
        (self.root / "fotos10" / "verano").mkdir()
        (self.root / "a.txt").write_bytes(b"a" * 2048)
        (self.root / "b.txt").write_bytes(b"b" * 23)

        # Sólo se sustituyen los widgets que requieren una pantalla.
        w = self.w = Mock(closed=False, filling=False, loading=False, dialogs=set(),
                          current_path=None, history=[], history_index=-1,
                          pending_selection=set(), pending_navigation=None,
                          populate_generation=0, populate_source=None,
                          sort_key="name", sort_descending=False)
        w.backend.busy = False
        w.hidden_button.get_active.return_value = False
        w.search.get_text.return_value = ""
        w.search.set_text.side_effect = lambda text: setattr(w.search.get_text, "return_value", text)
        w.store = Gtk.ListStore(object, str, str, str, str, str)
        w.filter_model = w.store.filter_new()
        w.filter_model.set_visible_func(lambda *args: FileManagerWindow._visible(w, *args))
        w._row_values = FileManagerWindow._row_values
        for method in ("_can_act", "_restore_selection", "_apply_order", "_open_selected",
                       "selected_entries", "_open_entry", "go_up"):
            setattr(w, method, getattr(FileManagerWindow, method).__get__(w))
        tree = self.tree = w.tree
        tree.get_columns.return_value = [Mock() for _ in range(4)]
        tree.get_model.return_value = w.filter_model
        tree.get_bin_window.return_value = None
        tree.get_path_at_pos.side_effect = lambda x, y: (
            (Gtk.TreePath.new_from_indices([y]), None, 0, 0) if y < len(w.filter_model) else None)
        tree.row_activated.side_effect = lambda *args: FileManagerWindow._row_activated(w, tree, *args)
        self.selected = set()
        selection = tree.get_selection()
        selection.path_is_selected.side_effect = lambda p: str(p) in self.selected
        selection.get_selected_rows.side_effect = lambda: (
            w.filter_model, [Gtk.TreePath.new_from_string(p) for p in sorted(self.selected)])
        selection.unselect_path.side_effect = lambda p: self.selected.discard(str(p))
        selection.select_path.side_effect = lambda p: self.selected.add(str(p))
        tree.set_cursor.side_effect = lambda p: setattr(self, "selected", {str(p)})
        with patch("file_dnd.StoragePlaces"):
            self.dnd = FileDragDrop(w)
        self.load(self.root)

    def load(self, path):
        FileManagerWindow._loaded(self.w, str(path), read_directory(path))
        self.selected.clear()
        while self.w.filling:
            GLib.MainContext.default().iteration(True)

    def event(self, kind, row=0, state=0, button=1):
        event = Gdk.EventButton()
        event.type, event.button = kind, button
        event.x, event.y = 25, row
        event.state = Gdk.ModifierType(state)
        if kind == RELEASE:
            return self.dnd._release_event(self.tree, event)
        return self.dnd._press_event(self.tree, event)

    def test_double_click_filtered_folder(self):
        self.w.search.set_text("10")
        self.w.filter_model.refilter()
        self.assertFalse(self.event(PRESS))
        self.selected.add("0")  # GTK selecciona al recibir la primera pulsación.
        self.event(RELEASE)
        self.w.navigate.assert_not_called()
        self.assertTrue(self.event(PRESS))
        self.assertTrue(self.event(DOUBLE))
        self.event(RELEASE)
        self.w.navigate.assert_called_once_with(str(self.root / "fotos10"))
        self.load(self.root / "fotos10")
        self.assertEqual([r[2] for r in self.w.filter_model], ["verano"])

    def test_selected_file_opens_only_once(self):
        self.selected.add("2")
        with patch("main.Gio.AppInfo.launch_default_for_uri_async") as launch:
            for kind in (PRESS, RELEASE, PRESS, DOUBLE, RELEASE):
                self.event(kind, row=2)
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0], (self.root / "a.txt").as_uri())

    def test_no_activation_on_modifiers_blank_space_or_when_busy(self):
        for row, state, button, busy in ((0, Gdk.ModifierType.CONTROL_MASK, 1, False),
                                         (0, Gdk.ModifierType.SHIFT_MASK, 1, False),
                                         (0, 0, 3, False), (10, 0, 1, False), (0, 0, 1, True)):
            self.w.backend.busy = busy
            self.selected.add("0")
            for kind in (PRESS, RELEASE, PRESS, DOUBLE, RELEASE):
                self.event(kind, row, state, button)
        self.tree.row_activated.assert_not_called()

    def test_multiselect_drag_does_not_open(self):
        self.selected.update(("0", "1"))
        self.assertTrue(self.event(PRESS))
        self.tree.drag_check_threshold.return_value = True
        move = Gdk.EventMotion()
        move.x, move.y, move.state = 120, 0, Gdk.ModifierType.BUTTON1_MASK
        self.assertTrue(self.dnd._source_motion(self.tree, move))
        self.event(RELEASE)
        self.assertEqual(self.dnd._source_paths, [str(self.root / n) for n in ("fotos2", "fotos10")])
        self.tree.row_activated.assert_not_called()

    def test_enter_and_backspace(self):
        self.w.get_focus.return_value = self.tree
        self.selected.add("1")
        key = Gdk.EventKey()
        key.keyval, key.state = Gdk.KEY_Return, Gdk.ModifierType(0)
        self.assertTrue(FileManagerWindow._key_pressed(self.w, self.w, key))
        self.w.navigate.assert_called_once_with(str(self.root / "fotos10"))
        self.load(self.root / "fotos10")
        key.keyval = Gdk.KEY_BackSpace
        self.assertTrue(FileManagerWindow._key_pressed(self.w, self.w, key))
        self.w.navigate.assert_called_with(str(self.root))

    def test_adjacent_rows_are_not_a_double_click(self):
        self.selected.add("0")
        self.event(PRESS)
        self.event(RELEASE)
        self.selected.add("1")
        for kind in (PRESS, DOUBLE, RELEASE):
            self.event(kind, row=1)
        self.tree.row_activated.assert_not_called()

    def test_refresh_and_return_to_parent(self):
        self.w.search.set_text("10")
        self.load(self.root)
        self.assertEqual([r[2] for r in self.w.filter_model], ["fotos10"])
        self.load(self.root / "fotos10")
        self.load(self.root)
        self.assertEqual([r["name"] for r in self.w.selected_entries()], ["fotos10"])
        self.tree.scroll_to_cell.assert_called_once()

    def test_sort_by_size_and_name_keeps_directories_first(self):
        ref = Gtk.TreeRowReference.new(self.w.filter_model, Gtk.TreePath.new_from_string("2"))
        for key, expected in (("size", ["b.txt", "a.txt"]), ("size", ["a.txt", "b.txt"]),
                              ("name", ["a.txt", "b.txt"])):
            column = self.tree.get_columns()[2 if key == "size" else 0]
            FileManagerWindow._sort_clicked(self.w, column, key)
            self.assertEqual([r[2] for r in self.w.filter_model], ["fotos2", "fotos10", *expected])
            self.assertEqual(self.w.filter_model[ref.get_path()][2], "a.txt")
