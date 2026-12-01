"""The Linux layer's logic, on a machine that is not Linux.

Same split as the Mac layer: everything here either is arithmetic, or is the
fail closed behaviour that has to hold when the platform is absent. What AT-SPI
really answers was measured by product/tools/linux_probe.py on a real Ubuntu
runner before any of this was written, and what the badge really looks like is
the smoke run's job.

The one piece of real logic in the layer is the shape mask, because it is the
only place that touches bits rather than calling something. It is also the
place where being wrong looks like a driver bug rather than a mistake: the X
bitmap format puts the leftmost pixel in the LEAST significant bit, so getting
the order backwards mirrors the badge in bands of eight pixels.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import platform_linux
from platform_linux import accessibility, window


def an_image(width, height, opaque):
    """An RGBA image where `opaque` is the set of (x, y) that are solid."""
    from PIL import Image
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pixels = image.load()
    for x, y in opaque:
        pixels[x, y] = (255, 255, 255, 255)
    return image


class TheShapeMask(unittest.TestCase):
    """What X is handed to cut the badge out of its square."""

    def test_the_leftmost_pixel_is_the_lowest_bit(self):
        """X's bit order, not Python's. Backwards here and the badge comes
        out mirrored in bands of eight."""
        data, w, h = window._bitmap_from_alpha(an_image(8, 1, [(0, 0)]))
        self.assertEqual((8, 1), (w, h))
        self.assertEqual(bytes([0b00000001]), data)

        data, _w, _h = window._bitmap_from_alpha(an_image(8, 1, [(7, 0)]))
        self.assertEqual(bytes([0b10000000]), data)

    def test_rows_are_padded_to_whole_bytes(self):
        """A 9 pixel row takes two bytes, and the ninth pixel starts the
        second one. Rows that run on from each other would skew the mask."""
        data, _w, _h = window._bitmap_from_alpha(an_image(9, 2, [(8, 1)]))
        self.assertEqual(4, len(data))              # 2 bytes a row, 2 rows
        self.assertEqual(bytes([0, 0, 0, 1]), data)

    def test_a_transparent_image_masks_nothing(self):
        data, _w, _h = window._bitmap_from_alpha(an_image(16, 4, []))
        self.assertEqual(bytes(8), data)

    def test_a_solid_image_masks_everything(self):
        opaque = [(x, y) for x in range(8) for y in range(2)]
        data, _w, _h = window._bitmap_from_alpha(an_image(8, 2, opaque))
        self.assertEqual(b"\xff\xff", data)

    def test_half_lit_pixels_fall_on_one_side(self):
        """The badge artwork has a soft edge. A mask is one bit, so the edge
        has to land somewhere, and it lands on the threshold rather than on
        whatever the first pixel happened to be."""
        from PIL import Image
        image = Image.new("RGBA", (8, 1), (0, 0, 0, 0))
        pixels = image.load()
        pixels[0, 0] = (255, 255, 255, 127)
        pixels[1, 0] = (255, 255, 255, 128)
        data, _w, _h = window._bitmap_from_alpha(image)
        self.assertEqual(bytes([0b00000010]), data)


class WithNoLinuxUnderneath(unittest.TestCase):
    """Every one of these runs on the machine this was written on, where
    there is no AT-SPI at all. None of them may raise: a desktop that cannot
    be read is a Comprsly that does nothing, not one that crashes."""

    def test_the_layer_knows_it_is_not_available(self):
        self.assertFalse(platform_linux.available())

    def test_nothing_is_found_and_nothing_throws(self):
        self.assertIsNone(accessibility.focused_element())
        self.assertIsNone(accessibility.focused_pid())
        self.assertIsNone(accessibility.frontmost())
        self.assertEqual([], accessibility.interfaces(None))

    def test_an_element_that_cannot_exist_is_handled(self):
        for call in (accessibility.element_rect, accessibility.read_text,
                     accessibility.element_role):
            self.assertIsNone(call("not an element"), call.__name__)
        self.assertIsNone(accessibility.write_text("x", "y"))

    def test_the_window_helpers_fail_closed(self):
        self.assertFalse(window.cut_to_shape(None, None))
        self.assertEqual("opaque",
                         window.make_badge_window_transparent(None, None))

    def test_a_forced_rung_is_honoured_without_asking_x(self):
        """The smoke run forces each rung to measure it. Forcing the lower
        one must not quietly try the higher one first."""
        self.assertEqual("opaque", window.make_badge_window_transparent(
            None, "an image", prefer="opaque"))


class WhichSessionThisIs(unittest.TestCase):
    """The question that decides whether Comprsly can run at all. Wayland
    does not let a client place its own window, so the answer is not a
    detail, it is whether there is a product."""

    def setUp(self):
        self.was = {k: os.environ.get(k) for k in
                    ("WAYLAND_DISPLAY", "DISPLAY", "XDG_SESSION_TYPE")}
        for key in self.was:
            os.environ.pop(key, None)
        self.addCleanup(self.restore)

    def restore(self):
        for key, value in self.was.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_wayland_is_named_even_when_xwayland_is_also_there(self):
        """A Wayland session usually has DISPLAY set too, for XWayland. The
        answer has to be wayland, or the product would believe it is on X11
        and put the badge in the wrong place."""
        os.environ["WAYLAND_DISPLAY"] = "wayland-0"
        os.environ["DISPLAY"] = ":0"
        self.assertEqual("wayland", platform_linux.session_type())

    def test_plain_x11(self):
        os.environ["DISPLAY"] = ":0"
        self.assertEqual("x11", platform_linux.session_type())

    def test_no_graphical_session_at_all(self):
        self.assertIsNone(platform_linux.session_type())

    def test_a_session_type_with_no_display_is_still_reported(self):
        os.environ["XDG_SESSION_TYPE"] = "tty"
        self.assertEqual("tty", platform_linux.session_type())


if __name__ == "__main__":
    unittest.main()


class TheShapeCallWithAFakeXServer(unittest.TestCase):
    """The part that killed the app, exercised where there is no X at all.

    The first Linux run died twice over: the smoke job got BadWindow from
    the SHAPE request and the test job segfaulted. Both were in this one
    function, and every test above passed, because on a machine with no X
    the function returns at its first line and nothing underneath it is
    ever run. So the library gets faked and the logic gets tested.
    """

    class FakeLib(object):
        def __init__(self, parent, name):
            self.parent, self.name = parent, name

        def __getattr__(self, call):
            def record(*args):
                self.parent.calls.append((call, args))
                return self.parent.answers.get(call, 1)
            return record

    def setUp(self):
        self.calls = []
        self.answers = {"XOpenDisplay": 0x7f00, "XSetErrorHandler": 0x1234,
                        "XShapeQueryExtension": 1,
                        "XCreatePixmapFromBitmapData": 0xabc}
        self.was = window._SHAPE
        window._SHAPE = (self.FakeLib(self, "x11"), self.FakeLib(self, "ext"))
        self.addCleanup(setattr, window, "_SHAPE", self.was)
        self.image = an_image(8, 8, [(x, y) for x in range(8) for y in range(8)])

    def a_window(self, window_id=0x555, frame=None):
        """A stand in for a Tk toplevel. `frame` is the wrapper Tk puts
        around it, which is a different X window from winfo_id and is the
        one that actually appears on screen."""
        test = self

        class FakeTk(object):
            def update_idletasks(self):
                test.calls.append(("update_idletasks", ()))

            def winfo_id(self):
                return window_id

            def wm_frame(self):
                return frame
        return FakeTk()

    def made(self, name):
        return [c for c in self.calls if c[0] == name]

    def test_the_happy_path_shapes_the_window_tk_really_has(self):
        self.assertTrue(window.cut_to_shape(self.a_window(0x555), self.image))
        shaped = self.made("XShapeCombineMask")
        self.assertEqual(1, len(shaped))
        self.assertEqual(0x555, shaped[0][1][1])

    def tree(self, parents):
        """Make XQueryTree answer a chain: {child: parent}, root is 0x1."""
        test = self

        def query(_display, window, root_p, parent_p, children_p, count_p):
            root_p._obj.value = 0x1
            parent_p._obj.value = parents.get(window, 0x1)
            count_p._obj.value = 0
            test.calls.append(("XQueryTree", (window,)))
            return 1
        window._SHAPE[0].XQueryTree = query

    def test_it_climbs_to_the_window_that_is_really_on_screen(self):
        """Tk wraps a toplevel and neither winfo_id nor wm_frame admits it.
        Measured on the runner: the inner window was cut correctly and a
        38x38 square of Tk's default grey sat behind it, which is the
        wrapper painting its own background around a shaped child."""
        self.tree({0x555: 0xaaa})          # inner -> wrapper -> root
        self.assertTrue(window.cut_to_shape(self.a_window(0x555), self.image))
        self.assertEqual(0xaaa, self.made("XShapeCombineMask")[0][1][1])

    def test_a_window_already_on_the_root_is_cut_as_it_is(self):
        self.tree({})                      # its parent is the root already
        self.assertTrue(window.cut_to_shape(self.a_window(0x555), self.image))
        self.assertEqual(0x555, self.made("XShapeCombineMask")[0][1][1])

    def test_a_chain_that_never_ends_does_not_hang(self):
        """A broken server, or a loop. Better a square badge than a frozen
        application."""
        self.tree({0x555: 0x556, 0x556: 0x555})
        self.assertTrue(window.cut_to_shape(self.a_window(0x555), self.image))
        self.assertLessEqual(len(self.made("XQueryTree")), 8)

    def test_it_cuts_the_wrapper_and_not_the_window_inside_it(self):
        """Tk wraps every toplevel in a window of its own and winfo_id is
        the inner one. Cutting the inner window is accepted by X, reports
        success, and changes nothing anybody can see, because the wrapper
        around it is still a full square and still paints. Measured on the
        runner 2026-12-01: "shaped", and corners that changed 100%."""
        self.assertTrue(window.cut_to_shape(
            self.a_window(0x555, frame="0xaaa"), self.image))
        self.assertEqual(0xaaa, self.made("XShapeCombineMask")[0][1][1])

    def test_without_a_wrapper_it_cuts_the_window_itself(self):
        """wm_frame can answer nothing, and an answer of nothing is not a
        reason to give up on a badge."""
        self.assertTrue(window.cut_to_shape(
            self.a_window(0x555, frame=""), self.image))
        self.assertEqual(0x555, self.made("XShapeCombineMask")[0][1][1])

    def test_tk_is_flushed_before_another_connection_asks(self):
        """The BadWindow of 2026-12-01: Tk had made the window and not yet
        told the server, so the second connection asked about a window that
        did not exist there."""
        window.cut_to_shape(self.a_window(), self.image)
        order = [c[0] for c in self.calls]
        self.assertLess(order.index("update_idletasks"),
                        order.index("XShapeCombineMask"))

    def test_a_window_tk_has_not_made_is_not_shaped(self):
        self.assertFalse(window.cut_to_shape(self.a_window(0), self.image))
        self.assertEqual([], self.made("XShapeCombineMask"))
        self.assertEqual([], self.made("XOpenDisplay"))

    def test_an_x_server_without_shape_is_not_an_error(self):
        self.answers["XShapeQueryExtension"] = 0
        self.assertFalse(window.cut_to_shape(self.a_window(), self.image))
        self.assertEqual([], self.made("XCreatePixmapFromBitmapData"))
        self.assertEqual(1, len(self.made("XCloseDisplay")))

    def test_an_error_from_x_means_it_did_not_work(self):
        """The handler records rather than exits, so the answer has to be
        read back. Returning True here is how a square badge gets reported
        as a round one."""
        def explode(*_args):
            window._errors.append(1)
            return 1
        window._SHAPE[0].XSync = explode
        self.assertFalse(window.cut_to_shape(self.a_window(), self.image))

    def test_an_error_from_a_previous_call_is_not_counted(self):
        window._errors.append(1)
        self.assertTrue(window.cut_to_shape(self.a_window(), self.image))

    def test_the_pixmap_is_freed_and_the_display_closed(self):
        window.cut_to_shape(self.a_window(), self.image)
        self.assertEqual(1, len(self.made("XFreePixmap")))
        self.assertEqual(1, len(self.made("XCloseDisplay")))

    def test_tk_gets_its_error_handler_back(self):
        """Process wide, and Tk's. Keeping it would mean Comprsly quietly
        swallowing every X error in the application from then on."""
        window.cut_to_shape(self.a_window(), self.image)
        handlers = self.made("XSetErrorHandler")
        self.assertEqual(2, len(handlers), "taken and not given back")
        self.assertEqual(0x1234, handlers[1][1][0])

    def test_the_display_is_closed_even_when_the_pixmap_fails(self):
        self.answers["XCreatePixmapFromBitmapData"] = 0
        self.assertFalse(window.cut_to_shape(self.a_window(), self.image))
        self.assertEqual(1, len(self.made("XCloseDisplay")))
        self.assertEqual([], self.made("XFreePixmap"))

    def test_it_can_say_whether_the_server_offers_shape_at_all(self):
        """Two causes of a square badge, one of them not a bug. The report
        prints this so the next person does not have to guess which."""
        self.assertTrue(window.shape_available())
        self.answers["XShapeQueryExtension"] = 0
        self.assertFalse(window.shape_available())

    def test_asking_about_shape_gives_tk_its_handler_back_too(self):
        window.shape_available()
        self.assertEqual(2, len(self.made("XSetErrorHandler")))
        self.assertEqual(1, len(self.made("XCloseDisplay")))

    def test_a_display_that_will_not_open_is_not_a_crash(self):
        self.answers["XOpenDisplay"] = 0
        self.assertFalse(window.cut_to_shape(self.a_window(), self.image))
        self.assertEqual([], self.made("XSetErrorHandler"))
