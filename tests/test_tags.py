import json
import os
import unittest

import pandas as pd

import support
from sourcerer import config, tags

PATHS = ["Research/ML/Retrieval", "Mobility/Urban", "Engineering/Databases", "Research/ML", ""]


class TagTreeTest(unittest.TestCase):
    def test_build_tree_ignores_empty_parts(self):
        self.assertEqual(tags.build_tag_tree(["/A//B/", "A/C", ""]), {"A": {"B": {}, "C": {}}})

    def test_counts_include_prefixes_and_untagged(self):
        counts = tags.collect_path_counts(pd.DataFrame({"tag_path": PATHS + [None]}))
        self.assertEqual(counts["Research"], 2)
        self.assertEqual(counts["Research/ML"], 2)
        self.assertEqual(counts["Research/ML/Retrieval"], 1)
        self.assertEqual(counts[tags.UNTAGGED], 2)

    def test_list_all_paths_is_sorted_and_complete(self):
        tree = tags.build_tag_tree(PATHS)
        self.assertEqual(tags.list_all_paths(tree), [
            "Engineering", "Engineering/Databases", "Mobility", "Mobility/Urban",
            "Research", "Research/ML", "Research/ML/Retrieval"])

    def test_render_markdown(self):
        tree = tags.build_tag_tree(["Research/ML"])
        md = tags.render_tree_markdown(tree, {"Research": 3, "Research/ML": 2})
        self.assertEqual(md, "- **Research** (3)\n    - **ML** (2)")
        self.assertTrue(tags.render_tree_markdown({}, {}).startswith("*("))


class ActiveTagFileTest(support.TempDataDirTestCase):
    def test_round_trip_strips_slashes(self):
        os.makedirs(config.data_dir())
        tags.save_active_tag("/Research/ML/")
        with open(config.active_tag_file()) as f:
            self.assertEqual(json.load(f), {"active_tag": "/Research/ML/"})
        self.assertEqual(tags.read_active_tag(), "Research/ML")

    def test_missing_file_means_no_tag(self):
        self.assertEqual(tags.read_active_tag(), "")


if __name__ == "__main__":
    unittest.main()
