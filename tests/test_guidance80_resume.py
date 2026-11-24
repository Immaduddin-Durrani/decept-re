from pathlib import Path
import unittest
from portable.tier1_windows.guidance80_resume import display_turns

class ResumeDisplayTests(unittest.TestCase):
    def test_paused_turns_visible_before_first_new_checkpoint(self):
        self.assertEqual(display_turns(Path('run/episodes/resumed'),lambda p:0,{'resumed':15}),15)
    def test_new_progress_takes_precedence(self):
        self.assertEqual(display_turns(Path('run/episodes/resumed'),lambda p:17,{'resumed':15}),17)
    def test_fresh_episodes_have_no_offset(self):
        self.assertEqual(display_turns(Path('run/episodes/fresh'),lambda p:0,{'resumed':15}),0)

if __name__=='__main__':unittest.main()
