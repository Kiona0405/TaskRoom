import json
import unittest
from unittest.mock import patch
import room


class TestJump(unittest.TestCase):
    def setUp(self):
        self.target = json.loads((room.HERE / 'targets.example.json').read_text())['api-01']

    @patch('room.run')
    def test_order(self, run):
        run.side_effect = ['%3 1201-1204 $0', '/dev/ttys007', '%2 157-201 $4',
                           '/dev/pts/1 187', '', '']
        room.jump(self.target)
        self.assertIn('switch-client', run.call_args_list[4].args)
        self.assertEqual(run.call_args_list[4].args[-3:], ('select-pane', '-t', '%2'))
        self.assertEqual(run.call_args.args[-3:], ('--focus', '%3', '1201-1204'))

    @patch('room.run')
    def test_disconnected(self, run):
        run.side_effect = ['%3 1201-1204 $0', '/dev/ttys007', '%2 157-201 $4',
                           '/dev/pts/1 999']
        with self.assertRaises(ValueError):
            room.jump(self.target)
        self.assertEqual(run.call_count, 4)

    @patch('room.run', return_value='%3 777-100 $0')
    def test_restarted(self, run):
        with self.assertRaises(ValueError):
            room.jump(self.target)
        self.assertEqual(run.call_count, 1)


if __name__ == '__main__':
    unittest.main()
