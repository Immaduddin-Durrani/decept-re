from http.client import IncompleteRead
import unittest
from portable.tier1_windows.guidance80_stream_fix import normalize_reader

class StreamFixTests(unittest.TestCase):
    def test_incomplete_chunk_is_sanitized(self):
        def reader():raise IncompleteRead(b'private partial bytes')
        with self.assertRaisesRegex(ValueError,'^Incomplete SSE response$'):
            normalize_reader(reader)()
    def test_success_unchanged(self):
        value={'complete':True}
        self.assertIs(normalize_reader(lambda:value)(),value)
    def test_other_errors_not_swallowed(self):
        def reader():raise RuntimeError('fixture')
        with self.assertRaises(RuntimeError):normalize_reader(reader)()

if __name__=='__main__':unittest.main()
