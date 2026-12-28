import io
import unittest

from stopimport import load


class Load(unittest.TestCase):
    def test_rows_without_coordinates_are_rejected(self):
        stops, rejected = load(io.StringIO('stop_id,name,lat,lon\nA1001,Mill,41.5,-8.4\nA1002,Ford,,\n'))
        self.assertEqual([stop[0] for stop in stops], ['A1001'])
        self.assertEqual(rejected, ['A1002'])


if __name__ == '__main__':
    unittest.main()
