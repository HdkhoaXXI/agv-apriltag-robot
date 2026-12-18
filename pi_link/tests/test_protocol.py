import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agvlink import protocol as P  # noqa: E402


class TestProtocol(unittest.TestCase):
    def test_plan_examples(self):
        # Vi du trong docs/PLAN_AGV_NEW.md muc 3.2
        self.assertEqual(P.build("PING", 1), b"$PING,1*0D\n")
        for s in (b"$VEL,12,150,0*74", b"$ACK,12,VEL*15", b"$WP,7,500,-250*33",
                  b"$ODO,123456,512,-37,1571,150,0*5A"):
            self.assertEqual(P.parse(s + b"\r\n")[0], P.OK, s)

    def test_parse(self):
        self.assertEqual(P.parse(b"$ACK,60001,PING*" + b"%02X" % P.checksum(b"ACK,60001,PING")),
                         (P.OK, ["ACK", "60001", "PING"]))
        self.assertEqual(P.parse(b"$PING,1*0E\n")[0], P.BAD_CS)
        self.assertEqual(P.parse(b"$PING,1\n")[0], P.BAD_FMT)
        self.assertEqual(P.parse(b"$PING,1*ZZ\n")[0], P.BAD_FMT)
        self.assertEqual(P.parse(b"$" + b"A" * 130 + b"*00")[0], P.BAD_FMT)
        self.assertEqual(P.parse(b"abcdefghijklmnopqrstuvwxyz\r\n")[0], P.NOT_FRAME)

    def test_raw(self):
        self.assertTrue(P.is_valid_raw(b"abcdefghijklmnopqrstuvwxyz\r\n"))
        self.assertFalse(P.is_valid_raw(b"ab\xffcd\n"))
        self.assertFalse(P.is_valid_raw(b""))


if __name__ == "__main__":
    unittest.main()
