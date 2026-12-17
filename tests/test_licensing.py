"""Licence key check and 7-day trial clock. Needs no GUI, DuckDB or network."""
import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from boost_it.licensing import ed25519  # noqa: E402
from boost_it.licensing.keys import KeyError_, make_key, parse_key  # noqa: E402
from boost_it.licensing.manager import (  # noqa: E402
    LICENCE_ENDED, LICENSED, TRIAL, TRIAL_ENDED, LicenceManager)

SECRET = bytes(range(32))
PUBLIC = ed25519.secret_to_public(SECRET)
OTHER_PUBLIC = ed25519.secret_to_public(bytes(32))
D0 = dt.date(2027, 1, 1)


class FakeRegistry:
    def __init__(self, value=None):
        self.value = value

    def read(self):
        return self.value

    def write(self, value):
        self.value = value


class Clock:
    def __init__(self, day):
        self.day = day

    def __call__(self):
        return self.day


class Ed25519Tests(unittest.TestCase):
    def test_rfc8032_vector_1(self):
        sk = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
        pk = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
        sig = bytes.fromhex(
            "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
            "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")
        self.assertEqual(ed25519.secret_to_public(sk), pk)
        self.assertEqual(ed25519.sign(sk, b""), sig)
        self.assertTrue(ed25519.verify(pk, b"", sig))
        self.assertFalse(ed25519.verify(pk, b"x", sig))

    def test_matches_cryptography_library_when_installed(self):
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        except ImportError:
            self.skipTest("cryptography not installed")
        k = Ed25519PrivateKey.from_private_bytes(SECRET)
        self.assertEqual(k.sign(b"hello"), ed25519.sign(SECRET, b"hello"))


class KeyTests(unittest.TestCase):
    def test_round_trip(self):
        key = make_key(SECRET, "Ravi Kumar", "ravi@example.com", "yearly",
                       expires=dt.date(2027, 12, 31), issued=D0)
        info = parse_key(key, PUBLIC)
        self.assertEqual(info.name, "Ravi Kumar")
        self.assertEqual(info.email, "ravi@example.com")
        self.assertEqual(info.plan, "yearly")
        self.assertEqual(info.expires, dt.date(2027, 12, 31))

    def test_pasted_with_spaces_and_line_breaks(self):
        key = make_key(SECRET, "A", issued=D0)
        messy = "  " + key[:20] + "\n" + key[20:40] + " \r\n" + key[40:] + "\n"
        self.assertEqual(parse_key(messy, PUBLIC).name, "A")

    def test_tampered_payload_rejected(self):
        key = make_key(SECRET, "A", expires=dt.date(2027, 1, 31), issued=D0)
        prefix, body, sig = key.split(".")
        forged_body = make_key(SECRET, "A", expires=dt.date(2099, 1, 31)).split(".")[1]
        with self.assertRaises(KeyError_):
            parse_key(f"{prefix}.{forged_body}.{sig}", PUBLIC)

    def test_wrong_public_key_rejected(self):
        with self.assertRaises(KeyError_):
            parse_key(make_key(SECRET, "A"), OTHER_PUBLIC)

    def test_garbage_and_empty_public_key(self):
        for bad in ("", "hello", "BIJ1.abc", "BIJ1.!!!.???", "XYZ1.a.b"):
            with self.assertRaises(KeyError_):
                parse_key(bad, PUBLIC)
        with self.assertRaises(KeyError_):
            parse_key(make_key(SECRET, "A"), b"")

    def test_expiry_is_inclusive(self):
        info = parse_key(make_key(SECRET, "A", expires=dt.date(2027, 1, 31)), PUBLIC)
        self.assertFalse(info.expired_on(dt.date(2027, 1, 31)))
        self.assertTrue(info.expired_on(dt.date(2027, 2, 1)))
        self.assertFalse(parse_key(make_key(SECRET, "A"), PUBLIC).expired_on(dt.date(2999, 1, 1)))


class TrialClockTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "sub", "licence.json")
        self.clock = Clock(D0)
        self.reg = FakeRegistry()

    def tearDown(self):
        self.tmp.cleanup()

    def mgr(self):
        return LicenceManager(self.path, PUBLIC.hex(), registry=self.reg, today=self.clock)

    def at(self, days):
        self.clock.day = D0 + dt.timedelta(days=days)
        return self.mgr().status()

    def test_seven_full_days_then_blocked(self):
        self.assertEqual(self.at(0).days_left, 7)
        self.assertEqual(self.at(1).days_left, 6)
        st = self.at(6)
        self.assertEqual((st.state, st.days_left), (TRIAL, 1))
        self.assertTrue(st.can_use_app)
        st = self.at(7)
        self.assertEqual(st.state, TRIAL_ENDED)
        self.assertFalse(st.can_use_app)

    def test_deleting_state_file_does_not_restart_trial(self):
        self.at(0)
        os.remove(self.path)
        self.assertEqual(self.at(8).state, TRIAL_ENDED)

    def test_clearing_registry_does_not_restart_trial(self):
        self.at(0)
        self.reg.value = None
        self.assertEqual(self.at(8).state, TRIAL_ENDED)

    def test_winding_clock_back_does_not_help(self):
        self.at(0)
        self.assertEqual(self.at(9).state, TRIAL_ENDED)
        self.assertEqual(self.at(1).state, TRIAL_ENDED)

    def test_future_first_run_in_file_is_ignored(self):
        self.at(0)
        with open(self.path, "w") as f:
            f.write('{"first_run": "2099-01-01"}')
        self.reg.value = None
        self.assertEqual(self.at(2).days_left, 7)  # restarts at "today", never in the future

    def test_corrupt_state_file(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("{not json")
        self.assertEqual(self.at(0).state, TRIAL)


class ActivationTests(TrialClockTests):
    def test_activate_valid_key_after_trial_ends(self):
        self.at(0)
        self.at(10)
        ok, msg = self.mgr().activate(make_key(SECRET, "Ravi", plan="lifetime"))
        self.assertTrue(ok, msg)
        st = self.mgr().status()
        self.assertEqual(st.state, LICENSED)
        self.assertIn("Ravi", st.describe())

    def test_reject_bad_key_and_stay_blocked(self):
        self.at(0)
        self.at(10)
        ok, msg = self.mgr().activate("BIJ1.nope.nope")
        self.assertFalse(ok)
        ok, _ = self.mgr().activate(ed25519.sign(SECRET, b"x").hex())
        self.assertFalse(ok)
        ok, _ = LicenceManager(self.path, OTHER_PUBLIC.hex(), registry=self.reg,
                               today=self.clock).activate(make_key(SECRET, "A"))
        self.assertFalse(ok)
        self.assertEqual(self.mgr().status().state, TRIAL_ENDED)

    def test_refuse_already_expired_key(self):
        self.at(40)
        ok, msg = self.mgr().activate(make_key(SECRET, "A", expires=D0 + dt.timedelta(days=30)))
        self.assertFalse(ok)
        self.assertIn("ended", msg)

    def test_monthly_key_ends(self):
        self.at(0)
        self.mgr().activate(make_key(SECRET, "A", plan="monthly", expires=D0 + dt.timedelta(days=30)))
        self.assertEqual(self.at(30).state, LICENSED)
        st = self.at(31)
        self.assertEqual(st.state, LICENCE_ENDED)
        self.assertFalse(st.can_use_app)
        ok, _ = self.mgr().activate(make_key(SECRET, "A", expires=D0 + dt.timedelta(days=61)))
        self.assertTrue(ok)
        self.assertEqual(self.mgr().status().state, LICENSED)

    def test_build_without_public_key_keeps_trial_only(self):
        self.at(0)
        m = LicenceManager(self.path, "", registry=self.reg, today=self.clock)
        ok, msg = m.activate(make_key(SECRET, "A"))
        self.assertFalse(ok)
        self.assertEqual(m.status().state, TRIAL)


class KeyToolTests(unittest.TestCase):
    def test_init_and_make(self):
        import io
        from contextlib import redirect_stdout
        import importlib.util
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        spec = importlib.util.spec_from_file_location("mk", os.path.join(root, "tools", "make_licence_key.py"))
        mk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mk)
        with tempfile.TemporaryDirectory() as tmp:
            keyfile = os.path.join(tmp, "priv.txt")
            pub_py = os.path.join(tmp, "public_key.py")
            with open(pub_py, "w") as f:
                f.write('PUBLIC_KEY_HEX = ""\n')
            mk.PUBLIC_KEY_PY = pub_py
            out = io.StringIO()
            with redirect_stdout(out):
                mk.main(["--key-file", keyfile, "init"])
                mk.main(["--key-file", keyfile, "make", "--name", "Ravi", "--plan", "monthly", "--days", "31"])
            key = out.getvalue().strip().splitlines()[-1]
            pub_hex = open(pub_py).read().split('"')[1]
            info = parse_key(key, bytes.fromhex(pub_hex))
            self.assertEqual((info.name, info.plan), ("Ravi", "monthly"))
            self.assertEqual(info.expires, dt.date.today() + dt.timedelta(days=31))


if __name__ == "__main__":
    unittest.main()
