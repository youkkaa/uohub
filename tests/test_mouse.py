# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
import fakes
import mouse as M
from hid import DeviceError
M.time.sleep = lambda s: None


def ram():
    f = M.seal(fakes.FACTORY)
    return {0: M.seal(M.TABLE), **{s: f for s in range(1, 6)}}


class Factory(unittest.TestCase):
    def test_reading_changes_nothing(self):
        with fakes.FakeMouse() as m:
            s = m.state()
            self.assertEqual((s["dpi"], s["clicks"], len(s["profiles"]), s["free"], m.log), (800, [[5, 2, 3]] * 2, 1, 4, []))

    def test_first_change_moves_to_ram(self):
        with fakes.FakeMouse() as m:
            m.apply(dpi=2600)
            s = m.state()
            self.assertEqual((s["dpi"], s["active"], s["clicks"], m.cur), (2600, 1, [[5, 2, 3]] * 2, 1))
            self.assertEqual(m.log[:6], [1, 2, 3, 4, 5, 0])
            self.assertEqual(m.mem[0], M.seal(M.TABLE))

    def test_first_change_of_buttons(self):
        with fakes.FakeMouse() as m:
            m.apply(clicks=[[1, 5, 0], [10, 1, 5]])
            self.assertEqual(m.state()["clicks"], [[1, 5, 0], [10, 1, 5]])

    def test_failed_move_keeps_factory(self):
        for n in range(6):
            with fakes.FakeMouse() as m:
                m.fail_after = n
                self.assertRaises(DeviceError, m.apply, 2600)
                self.assertEqual(m.cur, 0x0101)
                self.assertEqual(m.state()["dpi"], 800)

    def test_create_from_factory(self):
        with fakes.FakeMouse() as m:
            m.create("osu! 🎯")
            s = m.state()
            self.assertEqual((s["active"], [p["name"] for p in s["profiles"]]), (2, ["Profile 1", "osu! 🎯"]))


class Profiles(unittest.TestCase):
    def test_cycle(self):
        with fakes.FakeMouse(ram()) as m:
            for n in "abcd":
                m.create(n)
            self.assertRaises(DeviceError, m.create, "e")
            m.apply(dpi=3000, clicks=[[1, 1, 1], [2, 2, 2]])
            m.select(1)
            self.assertEqual((m.state()["dpi"], m.state()["clicks"]), (800, [[5, 2, 3]] * 2))
            m.select(5)
            self.assertEqual((m.state()["dpi"], m.state()["clicks"]), (3000, [[1, 1, 1], [2, 2, 2]]))
            for s in (5, 4, 3, 2):
                m.delete(s)
            self.assertRaises(DeviceError, m.delete, 1)
            self.assertRaises(DeviceError, m.select, 3)
            self.assertEqual(m.state()["active"], 1)

    def test_host_mode_is_turned_off(self):
        with fakes.FakeMouse(ram(), mode=2) as m:
            m.state()
            self.assertEqual(m.mode, 2)
            m.apply(dpi=1600)
            self.assertEqual((m.mode, m.state()["dpi"]), (1, 1600))

    def test_factory_profile_active_with_ram(self):
        with fakes.FakeMouse(ram()) as m:
            m.cur = 0x0101
            m.reload()
            self.assertEqual((m.state()["active"], m.state()["dpi"]), (0, 800))
            self.assertRaises(DeviceError, m.apply, 1600)
            m.select(1)
            self.assertEqual(m.state()["active"], 1)

    def test_foreign_layout_is_left_alone(self):
        mem = ram()
        t = bytearray(mem[0]); t[1] = 3; t[9] = 1
        mem[0] = M.seal(t)
        with fakes.FakeMouse(mem) as m:
            self.assertRaises(DeviceError, m.apply, 1600)
            self.assertEqual(m.log, [])


class Values(unittest.TestCase):
    def test_dpi(self):
        self.assertEqual([M.snap_dpi(v) for v in (1, 453, 1995, 2611, 5026, 99999)], [100, 452, 2000, 2620, 5050, 10000])

    def test_names(self):
        b = bytearray(255)
        for n, want in (("Игра", "Игра"), ("  a   b ", "a b"), ("", ""), ("x" * 40, "x" * 24), ("🎯" * 20, "🎯" * 12)):
            M.set_name(b, n)
            self.assertEqual((M.get_name(b), len(b)), (want, 255))


if __name__ == "__main__":
    unittest.main()
