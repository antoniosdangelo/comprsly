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
