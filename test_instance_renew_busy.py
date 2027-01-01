"""instance_lock.renew must not count a skipped write as a renewal.

config.state_update returns False when state.json is busy or unreadable and
nothing was written. renew returned True anyway and restarted its RENEW_S
clock, so the next call was throttled and the lease went unpublished for a
whole extra window.

    python test_instance_renew_busy.py
"""
import os
os.environ["BOT_TEST_MODE"] = "1"
import tempfile
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kelbot_renew_busy_")

import sys  # noqa: E402
import unittest  # noqa: E402

import config  # noqa: E402
import instance_lock  # noqa: E402


class RenewBusy(unittest.TestCase):
    def setUp(self):
        self.real = config.state_update
        instance_lock._last_renew = 0.0
        config.state_set(instance_lock.LEASE_KEY, None)

    def tearDown(self):
        config.state_update = self.real

    def test_busy_write_is_not_a_renewal(self):
        config.state_update = lambda *a, **k: False   # lock busy, skipped
        self.assertFalse(instance_lock.renew(force=True))
        self.assertEqual(instance_lock.read_lease(), {})
        # the lock frees: the very next call writes, no RENEW_S wait
        config.state_update = self.real
        self.assertTrue(instance_lock.renew())
        lease = instance_lock.read_lease()
        self.assertEqual(lease.get("instance_id"), instance_lock._ID)

    def test_successful_write_still_throttles(self):
        self.assertTrue(instance_lock.renew(force=True))
        self.assertFalse(instance_lock.renew())


if __name__ == "__main__":
    r = unittest.main(exit=False).result
    sys.exit(0 if r.wasSuccessful() else 1)
